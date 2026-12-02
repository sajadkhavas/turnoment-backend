"""Organizer money is separate from player entry collection and prize obligations."""

import hashlib
import io
import uuid
import warnings
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from apps.audit.services import record_audit
from apps.gaming_centers.models import CenterMembership, GamingCenter
from apps.registrations.models import Registration

from .models import FinanceReceipt, Tournament


def commission(capacity, entry_fee):
    # Integer toman; round a fractional toman upward, never use binary floating point.
    return (capacity * entry_fee + 9) // 10


def operator_required(user):
    if not (user.is_authenticated and user.is_active and user.is_staff and user.is_superuser):
        raise PermissionDenied("Platform operator required")


def center_access(user, center_id, *, write=False):
    if not user.is_authenticated or not user.is_active:
        raise PermissionDenied("Active account required")
    roles = ["owner", "manager"] if write else ["owner", "manager", "staff"]
    memberships = CenterMembership.objects.filter(
        user=user, center_id=center_id, is_active=True, role__in=roles
    )
    if connection.in_atomic_block:
        memberships = memberships.select_for_update()
    membership = memberships.first()
    if not membership:
        raise PermissionDenied("Active center membership required")
    return membership.center


def audit(actor, item, action, **details):
    record_audit(
        source="organizer",
        action=action,
        subject_type="tournament",
        subject_id=str(item.pk),
        idempotency_key=uuid.uuid4().hex,
        actor=actor,
        details=details,
    )


@transaction.atomic
def create_tournament(user, center_id, values):
    center = GamingCenter.objects.select_for_update().get(pk=center_id)
    center_access(user, center_id, write=True)
    if center.publication_state != "published" or not center.verified:
        raise ValidationError("Only verified published centers can organize tournaments")
    from apps.games.models import Game

    game = Game.objects.get(pk=values.pop("game_id"), publication_state="published")
    selected_platform = values.pop("game_platform", None)
    if selected_platform is not None and selected_platform not in game.platforms:
        raise ValidationError("Select a supported platform for this game")
    prizes = values.pop("prizes")
    total_prizes = sum(p["amount"] for p in prizes)
    values["rules"] = [
        {"id": f"rule-{i}", "title": rule, "description": rule, "mandatory": True}
        for i, rule in enumerate(values["rules"], 1)
    ]
    amount = commission(values["capacity"] * values.get("team_size", 1), values["entry_fee"])
    # Existing public tournament contracts are IRR; organizer invoices/prizes are TOMAN.
    values["entry_fee"] *= 10
    item = Tournament(
        organizer_center=center,
        published=False,
        commission_amount=amount,
        commission_state="unpaid" if amount else "paid",
        prize_plan=prizes,
        fixed_prize=total_prizes * 10,
        slug="event-" + uuid.uuid4().hex,
        game_key=game.pk,
        game_slug=game.slug,
        game_name=game.name,
        game_image=game.cover_image or "",
        game_platform=selected_platform or game.platforms[0],
        center_key=center.public_id,
        center_name=center.name,
        center_city=center.city.name,
        center_district=center.district,
        center_verified=center.verified,
        display_date=values["starts_at"].astimezone(ZoneInfo("Asia/Tehran")).date().isoformat(),
        display_time=values["starts_at"].astimezone(ZoneInfo("Asia/Tehran")).strftime("%H:%M"),
        **values,
    )
    item.full_clean()
    item.save()
    audit(user, item, "created", amount=amount, currency="TOMAN")
    return item


def validate_receipt_image(file):
    if not file or not 0 < file.size <= 5 * 1024 * 1024:
        raise ValidationError("Receipt image must be between 1 byte and 5 MB")
    data = file.read(5 * 1024 * 1024 + 1)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                fmt = image.format
                if fmt not in {"PNG", "JPEG", "WEBP"} or image.width * image.height > 20000000:
                    raise ValidationError("Unsupported image or dimensions")
                image.verify()
            # Decode and re-encode to strip metadata, appended content and private EXIF.
            with Image.open(io.BytesIO(data)) as image:
                output = io.BytesIO()
                image.convert("RGB").save(output, format="PNG")
                sanitized = output.getvalue()
                if len(sanitized) > 5 * 1024 * 1024:
                    raise ValidationError("Decoded receipt exceeds 5 MB")
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ValidationError("Invalid receipt image") from exc
    return sanitized


@transaction.atomic
def submit_receipt(user, tournament_id, values, file):
    item = Tournament.objects.select_for_update().get(pk=tournament_id)
    center_access(user, item.organizer_center_id, write=True)
    if values["paid_at"] > timezone.now():
        raise ValidationError("Payment date cannot be in the future")
    kind = values["kind"]
    recipient_id = values.get("recipient_id")
    place = values.get("place")
    if kind == "commission":
        if item.commission_state not in {"unpaid", "rejected"}:
            raise ValidationError("Commission is already paid or under review")
        if recipient_id or place or values["amount"] != item.commission_amount:
            raise ValidationError("Commission amount must match the immutable invoice")
    else:
        if item.lifecycle != Tournament.Lifecycle.COMPLETED:
            raise ValidationError("Prizes can be recorded only after tournament completion")
        if not Registration.objects.filter(
            tournament=item, user_id=recipient_id, status="confirmed"
        ).exists():
            raise ValidationError("Prize recipient must be a confirmed participant")
        if item.bracket_rounds.exists():
            from apps.brackets.organizer import standings

            official = standings(item)
            awarded = next((p for p in official["places"] if p["place"] == place), None)
            if not official["complete"] or not awarded or awarded["playerId"] != str(recipient_id):
                raise ValidationError(
                    "Prize recipient must match the finalized tournament standing"
                )
        expected = next((p["amount"] for p in item.prize_plan if p["place"] == place), None)
        if not expected or values["amount"] != expected:
            raise ValidationError("Prize must match the published place and amount")
        if (
            FinanceReceipt.objects.filter(tournament=item, kind=kind, place=place)
            .exclude(state="rejected")
            .exists()
        ):
            raise ValidationError("Prize already recorded for this place")
    data = validate_receipt_image(file)
    item_receipt = FinanceReceipt.objects.create(
        tournament=item,
        submitted_by=user,
        image_bytes=data,
        file_name="receipt.png",
        content_type="image/png",
        sha256=hashlib.sha256(data).hexdigest(),
        **values,
    )
    if kind == "commission":
        item.commission_state = "review"
        item.save(update_fields=["commission_state"])
    audit(user, item, "receipt_submitted", receipt_id=str(item_receipt.pk), kind=kind)
    finance_notice(item_receipt, "submitted")
    return item_receipt


@transaction.atomic
def review_receipt(user, receipt_id, *, decision, note):
    operator_required(user)
    ref = FinanceReceipt.objects.get(pk=receipt_id)
    item = Tournament.objects.select_for_update().get(pk=ref.tournament_id)
    receipt = FinanceReceipt.objects.select_for_update().get(pk=receipt_id)
    if decision not in {"approved", "rejected"} or len(note.strip()) < 10:
        raise ValidationError("A decision and review note of at least 10 characters are required")
    if receipt.state != "review":
        if receipt.state == decision and receipt.review_note == note.strip():
            return receipt
        raise ValidationError("This receipt has already been reviewed")
    if receipt.submitted_by_id == user.pk:
        raise PermissionDenied("An operator cannot approve or reject their own payment receipt")
    receipt.state = decision
    receipt.review_note = note.strip()
    receipt.reviewed_by = user
    receipt.reviewed_at = timezone.now()
    receipt.save(update_fields=["state", "review_note", "reviewed_by", "reviewed_at"])
    if receipt.kind == "commission":
        item.commission_state = "paid" if decision == "approved" else "rejected"
        item.save(update_fields=["commission_state"])
    audit(user, item, "receipt_reviewed", receipt_id=str(receipt.pk), decision=decision)
    finance_notice(receipt, "reviewed")
    return receipt


@transaction.atomic
def publish_tournament(user, tournament_id):
    item = Tournament.objects.select_for_update().get(pk=tournament_id)
    if not item.organizer_center_id:
        raise PermissionDenied("Hosting center required")
    GamingCenter.objects.select_for_update().get(pk=item.organizer_center_id)
    center_access(user, item.organizer_center_id, write=True)
    if item.published:
        return item
    if item.starts_at <= timezone.now():
        raise ValidationError("A future start date is required")
    if item.commission_state != "paid" or item.commission_amount == 0:
        from .publication_credits import consume_credit
        if FinanceReceipt.objects.filter(tournament=item, kind="commission", state__in=["review", "approved"]).exists():
            raise ValidationError("Resolve the pending commission receipt before using a credit")
        if not consume_credit(item.organizer_center_id, item):
            raise ValidationError("Confirmed commission or a valid publication credit is required")
        item.commission_state = "paid"
        item.commission_amount = 0
    if item.registration_closes_at <= timezone.now():
        raise ValidationError("Registration deadline has elapsed")
    item.published = True
    item.lifecycle = Tournament.Lifecycle.OPEN
    item.save(update_fields=["published", "lifecycle", "commission_state", "commission_amount"])
    audit(user, item, "published")
    return item


@transaction.atomic
def respond_to_prize(user, receipt_id, response, note):
    if not user.is_authenticated or not user.is_active:
        raise PermissionDenied("Active account required")
    receipt = FinanceReceipt.objects.select_for_update().get(pk=receipt_id)
    if receipt.kind != "prize" or receipt.recipient_id != user.pk:
        raise PermissionDenied("Only the prize recipient may respond")
    if response not in {"received", "disputed"}:
        raise ValidationError("Invalid response")
    if response == "disputed" and len(note.strip()) < 10:
        raise ValidationError("Describe the payment problem in at least 10 characters")
    if receipt.player_response:
        if (receipt.player_response, receipt.player_note) == (response, note.strip()):
            return receipt
        raise ValidationError("Response already recorded; contact management for follow-up")
    receipt.player_response = response
    receipt.player_note = note.strip()
    receipt.responded_at = timezone.now()
    receipt.save(update_fields=["player_response", "player_note", "responded_at"])
    audit(user, receipt.tournament, "prize_response", receipt_id=str(receipt.pk), response=response)
    finance_notice(receipt, "responded")
    return receipt


@transaction.atomic
def update_draft(user, tournament_id, values):
    item = Tournament.objects.select_for_update().get(pk=tournament_id)
    center_access(user, item.organizer_center_id, write=True)
    if item.published or item.receipts.exists():
        raise ValidationError("Paid/submitted invoice and published terms are immutable")
    from apps.games.models import Game

    game = Game.objects.get(pk=values.pop("game_id"), publication_state="published")
    selected_platform = values.pop("game_platform", None)
    if selected_platform is not None and selected_platform not in game.platforms:
        raise ValidationError("Select a supported platform for this game")
    prizes = values.pop("prizes")
    amount = commission(values["capacity"] * values.get("team_size", 1), values["entry_fee"])
    values["entry_fee"] *= 10
    values["rules"] = [
        {"id": f"rule-{i}", "title": rule, "description": rule, "mandatory": True}
        for i, rule in enumerate(values["rules"], 1)
    ]
    for key, value in values.items():
        setattr(item, key, value)
    item.game_key, item.game_slug, item.game_name = game.pk, game.slug, game.name
    item.game_platform, item.game_image = selected_platform or game.platforms[0], game.cover_image or ""
    item.prize_plan = prizes
    item.fixed_prize = sum(p["amount"] for p in prizes) * 10
    item.commission_amount = amount
    item.commission_state = "unpaid" if amount else "paid"
    local_start = item.starts_at.astimezone(ZoneInfo("Asia/Tehran"))
    item.display_date, item.display_time = (
        local_start.date().isoformat(),
        local_start.strftime("%H:%M"),
    )
    item.full_clean()
    item.save()
    audit(user, item, "draft_updated", amount=amount, currency="TOMAN")
    return item


def finance_notice(receipt, event):
    from apps.accounts.models import User
    from apps.notifications.events import notify

    operators = list(
        User.objects.filter(is_active=True, is_staff=True, is_superuser=True).values_list(
            "pk", flat=True
        )
    )
    managers = list(
        CenterMembership.objects.filter(
            center_id=receipt.tournament.organizer_center_id,
            is_active=True,
            role__in=["owner", "manager"],
        ).values_list("user_id", flat=True)
    )
    key = f"finance:{receipt.pk}:{event}"
    if event == "submitted":
        notify(
            operators,
            key,
            "system",
            "رسید مالی جدید",
            "یک رسید برای تطبیق و بررسی ثبت شده است.",
            "platform-finance",
        )
        if receipt.kind == "prize":
            notify(
                [receipt.recipient_id],
                key,
                "tournament",
                "رسید جایزه ثبت شد",
                "گیم‌نت رسید واریز جایزه را ثبت کرده است؛ دریافت وجه یا مغایرت را اعلام کن.",
                "my-prizes",
            )
    elif event == "reviewed":
        notify(
            managers,
            key,
            "tournament",
            "نتیجه بررسی رسید",
            "نتیجه بررسی مدیریت و توضیحات آن در پنل گیم‌نت قابل مشاهده است.",
            "my-center",
        )
        if receipt.kind == "prize":
            notify(
                [receipt.recipient_id],
                key,
                "tournament",
                "رسید جایزه بررسی شد",
                "نتیجه بررسی مدیریت در بخش جوایز و رسیدها ثبت شده است.",
                "my-prizes",
            )
    elif event == "responded":
        notify(
            managers,
            key,
            "tournament",
            "پاسخ بازیکن به واریز جایزه",
            "وضعیت دریافت وجه توسط بازیکن اعلام شده است.",
            "my-center",
        )
        if receipt.player_response == "disputed":
            notify(
                operators,
                key,
                "system",
                "اعتراض به واریز جایزه",
                "بازیکن برای رسید جایزه مغایرت ثبت کرده است؛ پیگیری لازم است.",
                "platform-finance",
            )


@transaction.atomic
def follow_up_prize(user, receipt_id, note):
    operator_required(user)
    if not isinstance(note, str) or not 10 <= len(note.strip()) <= 2000:
        raise ValidationError("A follow-up note of 10 to 2000 characters is required")
    receipt = FinanceReceipt.objects.select_for_update().get(pk=receipt_id)
    if receipt.player_response != "disputed":
        raise ValidationError("This receipt has no player complaint")
    receipt.followup_note = note.strip()
    receipt.followup_at = timezone.now()
    receipt.followup_by = user
    receipt.save(update_fields=["followup_note", "followup_at", "followup_by"])
    audit(user, receipt.tournament, "prize_complaint_followup", receipt_id=str(receipt.pk))
    from apps.notifications.events import notify

    notify(
        [receipt.recipient_id], f"finance-followup:{uuid.uuid4()}", "tournament",
        "پاسخ مدیریت به پیگیری جایزه",
        "پاسخ مدیریت در بخش جوایز و رسیدها قابل مشاهده است.", "my-prizes",
    )
    return receipt


@transaction.atomic
def duplicate_tournament(user, tournament_id):
    from datetime import timedelta
    original = Tournament.objects.select_for_update().get(pk=tournament_id)
    if not original.organizer_center_id:
        raise PermissionDenied("Hosting center required")
    GamingCenter.objects.select_for_update().get(pk=original.organizer_center_id)
    center_access(user, original.organizer_center_id, write=True)
    start = timezone.now() + timedelta(days=1)
    return create_tournament(user, original.organizer_center_id, {
        "title": ("کپی " + original.title)[:240], "description": original.description,
        "game_id": original.game_key, "game_platform": original.game_platform,
        "capacity": original.capacity, "entry_fee": original.entry_fee // 10,
        "starts_at": start, "registration_closes_at": start-timedelta(hours=1),
        "check_in_opens_at": start-timedelta(minutes=30), "mode": original.mode,
        "team_size": original.team_size, "format_key": original.format_key,
        "format_label": original.format_label,
        "rules": [r["title"] for r in original.rules],
        "organizer_terms": original.organizer_terms,
        "prizes": [dict(prize) for prize in original.prize_plan],
    })
