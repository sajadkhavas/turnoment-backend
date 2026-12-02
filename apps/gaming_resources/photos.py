"""Moderated image lifecycle. No original file or metadata is served or retained."""

import hashlib
import io
import uuid
import warnings
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.accounts.models import PlayerProfile, User
from apps.audit.services import record_audit
from apps.gaming_centers.models import GamingCenter
from apps.moderation.admin_site import is_platform_operator
from apps.notifications.events import notify
from apps.tournaments.organizer_services import center_access

from .models import PhotoSubmission

MAX_UPLOAD = 5 * 1024 * 1024


def image_url(photo):
    return f"/api/v1/media/photos/{photo.pk}/image/"


def sanitize(file, purpose):
    if not file or not 0 < file.size <= MAX_UPLOAD:
        raise ValidationError("Image must be at most 5 MB")
    raw = file.read(MAX_UPLOAD + 1)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in {"PNG", "JPEG", "WEBP"}:
                    raise ValidationError("Only PNG, JPEG and WebP images are accepted")
                if (
                    image.width * image.height > 20_000_000
                    or min(image.size) < 32
                    or max(image.size) > 12_000
                    or getattr(image, "n_frames", 1) != 1
                ):
                    raise ValidationError("Image dimensions or animation are not supported")
                image.verify()
            with Image.open(io.BytesIO(raw)) as original:
                oriented = ImageOps.exif_transpose(original)
                oriented.thumbnail((1600, 1600))
                image = oriented.convert("RGBA")
                background = Image.new("RGB", image.size, "white")
                background.paste(image, mask=image.getchannel("A"))
                if purpose == "avatar":
                    background = ImageOps.fit(background, (512, 512))
                else:
                    background.thumbnail((1600, 1600))
                # Build a fresh image to ensure no source EXIF/ICC/XMP metadata survives.
                clean = Image.new("RGB", background.size)
                clean.paste(background)
                output = io.BytesIO()
                clean.save(output, "WEBP", quality=82, method=4)
                data = output.getvalue()
                if len(data) > 1024 * 1024:
                    raise ValidationError("Processed image is too large; use a simpler image")
                return data, clean.width, clean.height
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        EOFError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ValidationError("Invalid or damaged image") from exc


def audit(actor, photo, action):
    record_audit(
        source="media",
        action=action,
        subject_type="photo",
        subject_id=str(photo.pk),
        idempotency_key=uuid.uuid4().hex,
        actor=actor,
        details={"purpose": photo.purpose, "state": photo.state, "note": photo.review_note},
    )


@transaction.atomic
def submit(user, file, *, purpose, position=0, center_id=None):
    # Serialize quotas without blocking foreign-key KEY SHARE locks used by inbox/audit inserts.
    if not User.objects.select_for_update(no_key=True).filter(pk=user.pk, is_active=True).exists():
        raise PermissionDenied("Active account required")
    center = None
    if purpose == "avatar":
        if center_id or position != 0:
            raise ValidationError("Invalid avatar target")
    elif purpose in {"cover", "gallery"} and center_id:
        center = GamingCenter.objects.select_for_update().filter(pk=center_id).first()
        if center is None:
            raise ValidationError("Center not found")
        center_access(user, center.pk, write=True)
        if purpose == "cover" and position != 0:
            raise ValidationError("Cover slot must be zero")
    else:
        raise ValidationError("Invalid image target")
    if not 0 <= position <= 7:
        raise ValidationError("Gallery slot must be between zero and seven")
    if (
        PhotoSubmission.objects.filter(
            submitted_by=user, created_at__gte=timezone.now() - timedelta(days=1)
        ).count()
        >= 20
    ):
        raise ValidationError("Daily image submission limit reached")
    target = {"owner": user} if purpose == "avatar" else {"center": center}
    if PhotoSubmission.objects.filter(
        **target, purpose=purpose, position=position, state="pending"
    ).exists():
        raise ValidationError("An image for this slot is already awaiting review")
    data, width, height = sanitize(file, purpose)
    photo = PhotoSubmission.objects.create(
        **target,
        purpose=purpose,
        position=position,
        submitted_by=user,
        image_bytes=data,
        sha256=hashlib.sha256(data).hexdigest(),
        width=width,
        height=height,
        byte_size=len(data),
    )
    audit(user, photo, "submitted")
    if purpose == "avatar" and is_platform_operator(user):
        return review(user, photo.pk, "approved", OWNER_AVATAR_REVIEW_NOTE)
    operators = User.objects.filter(is_active=True, is_staff=True, is_superuser=True).exclude(
        pk=user.pk
    )
    notify(
        operators.values_list("pk", flat=True),
        f"photo-pending:{photo.pk}",
        "system",
        "تصویر جدید در انتظار بررسی",
        "یک تصویر جدید در بخش بررسی تصاویر مدیریت ثبت شده است.",
    )
    return photo


def locked_photo(photo_id):
    reference = PhotoSubmission.objects.get(pk=photo_id)
    if reference.center_id:
        GamingCenter.objects.select_for_update().get(pk=reference.center_id)
    else:
        User.objects.select_for_update(no_key=True).get(pk=reference.owner_id)
    return PhotoSubmission.objects.select_for_update().get(pk=photo_id)


OWNER_AVATAR_REVIEW_NOTE = "انتشار عکس پروفایل مدیر اصلی"


def is_own_operator_avatar(user, photo):
    return (
        is_platform_operator(user)
        and photo.purpose == "avatar"
        and photo.owner_id == photo.submitted_by_id == user.pk
    )


def may_review_photo(user, photo):
    return photo.submitted_by_id != user.pk or is_own_operator_avatar(user, photo)


@transaction.atomic
def review(user, photo_id, decision, note):
    if not is_platform_operator(user):
        raise PermissionDenied("Platform operator required")
    photo = locked_photo(photo_id)
    if not may_review_photo(user, photo):
        raise PermissionDenied("An operator cannot review their own image")
    if (
        decision not in {"approved", "rejected"}
        or not isinstance(note, str)
        or not 10 <= len(note.strip()) <= 1000
    ):
        raise ValidationError("Decision and a review note of 10 to 1000 characters are required")
    if photo.state != "pending":
        if (
            photo.state == decision
            and photo.reviewed_by_id == user.pk
            and photo.review_note == note.strip()
        ):
            return photo
        raise ValidationError("Image has already been reviewed or withdrawn")
    if decision == "approved":
        if photo.center_id:
            center_access(photo.submitted_by, photo.center_id, write=True)
            target = {"center_id": photo.center_id}
        else:
            if not photo.owner.is_active:
                raise ValidationError("Inactive player")
            target = {"owner_id": photo.owner_id}
        PhotoSubmission.objects.filter(
            **target, purpose=photo.purpose, position=photo.position, state="approved"
        ).update(state="superseded", image_bytes=b"")
        if photo.purpose == "avatar":
            PlayerProfile.objects.update_or_create(
                user_id=photo.owner_id, defaults={"avatar_key": image_url(photo)}
            )
        elif photo.purpose == "cover":
            GamingCenter.objects.filter(pk=photo.center_id).update(cover_image="")
    photo.state = decision
    photo.reviewed_by = user
    photo.reviewed_at = timezone.now()
    photo.review_note = note.strip()
    if decision == "rejected":
        photo.image_bytes = b""
    photo.save()
    audit(user, photo, "reviewed")
    notify(
        [photo.submitted_by_id],
        f"photo-reviewed:{photo.pk}",
        "account",
        "نتیجه بررسی تصویر",
        "تصویر تأیید شد." if decision == "approved" else f"تصویر رد شد: {note.strip()[:350]}",
        "player-profile" if photo.purpose == "avatar" else "my-center",
    )
    return photo


@transaction.atomic
def withdraw(user, photo_id):
    photo = locked_photo(photo_id)
    if photo.center_id:
        center_access(user, photo.center_id, write=True)
    elif photo.owner_id != user.pk:
        raise PermissionDenied("Image belongs to another player")
    if photo.state in {"withdrawn", "superseded", "rejected"}:
        return photo
    if photo.purpose == "avatar":
        PlayerProfile.objects.filter(user_id=user.pk, avatar_key=image_url(photo)).update(
            avatar_key=""
        )
    photo.state = "withdrawn"
    photo.image_bytes = b""
    photo.save(update_fields=["state", "image_bytes"])
    audit(user, photo, "withdrawn")
    return photo


def center_cover(center):
    photo = center.photo_submissions.filter(purpose="cover", state="approved").first()
    return image_url(photo) if photo else center.cover_image or None


def center_gallery(center):
    approved = [
        image_url(p)
        for p in center.photo_submissions.filter(purpose="gallery", state="approved").order_by(
            "position"
        )
    ]
    legacy = list(
        center.gallery.filter(is_public=True)
        .order_by("position")
        .values_list("image_url", flat=True)
    )
    return (approved + [url for url in legacy if url not in approved])[:8]


@transaction.atomic
def revoke(user, photo_id, note):
    if not is_platform_operator(user):
        raise PermissionDenied("Platform operator required")
    if not isinstance(note, str) or not 10 <= len(note.strip()) <= 1000:
        raise ValidationError("A review note of 10 to 1000 characters is required")
    photo = locked_photo(photo_id)
    if (
        photo.state == "withdrawn"
        and photo.reviewed_by_id == user.pk
        and photo.review_note == note.strip()
    ):
        return photo
    if photo.state != "approved":
        raise ValidationError("Only an approved image can be unpublished")
    if photo.purpose == "avatar":
        PlayerProfile.objects.filter(user_id=photo.owner_id, avatar_key=image_url(photo)).update(
            avatar_key=""
        )
    photo.state = "withdrawn"
    photo.image_bytes = b""
    photo.reviewed_by = user
    photo.reviewed_at = timezone.now()
    photo.review_note = note.strip()
    photo.save()
    audit(user, photo, "revoked")
    notify(
        [photo.submitted_by_id],
        f"photo-revoked:{photo.pk}",
        "account",
        "تصویر از انتشار خارج شد",
        note.strip()[:450],
        "player-profile" if photo.purpose == "avatar" else "my-center",
    )
    return photo
