import io

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import PlayerProfile, User
from apps.gaming_centers.models import CenterMembership
from apps.gaming_resources.models import PhotoSubmission
from apps.gaming_resources.photos import image_url, review, sanitize, submit, withdraw
from apps.notifications.models import Notification
from apps.tournaments.tests.test_organizer import setup as setup


def image(color="red", fmt="PNG", tail=b""):
    stream = io.BytesIO()
    photo = Image.new("RGB", (320, 240), color)
    photo.save(stream, format=fmt)
    return SimpleUploadedFile("../../fake.jpg", stream.getvalue() + tail, content_type="image/jpeg")


def test_decoder_rejects_fake_files_and_rebuilds_metadata_free_webp():
    with pytest.raises(ValidationError):
        sanitize(SimpleUploadedFile("fake.jpg", b"<svg onload=alert(1)>"), "cover")
    with pytest.raises(ValidationError):
        sanitize(image(fmt="GIF"), "cover")
    with pytest.raises(ValidationError):
        sanitize(SimpleUploadedFile("huge.jpg", b"x" * (5 * 1024 * 1024 + 1)), "cover")
    data, width, height = sanitize(image(tail=b"SECRET_APPENDED_DATA"), "avatar")
    assert (width, height) == (512, 512)
    assert b"SECRET_APPENDED_DATA" not in data
    with Image.open(io.BytesIO(data)) as decoded:
        assert decoded.format == "WEBP"
        assert not decoded.getexif()


def test_center_image_private_until_independent_review_and_public_projection(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    photo = submit(owner, image(), purpose="cover", center_id=center.pk)
    client = APIClient()
    assert client.get(image_url(photo)).status_code == 404
    assert client.get(f"/api/v1/centers/{center.public_id}/").data["coverImage"] is None
    assert Notification.objects.filter(
        recipient=operator, event_key=f"photo-pending:{photo.pk}"
    ).exists()
    client.force_authenticate(outsider)
    assert client.get(image_url(photo)).status_code == 404
    client.force_authenticate(owner)
    preview = client.get(image_url(photo))
    assert preview.status_code == 200
    assert preview["Content-Type"] == "image/webp"
    assert preview["Cache-Control"] == "private, no-store"
    with pytest.raises(PermissionDenied):
        review(owner, photo.pk, "approved", "Valid photo reviewed")
    owner.is_staff = owner.is_superuser = True
    owner.save()
    with pytest.raises(PermissionDenied):
        review(owner, photo.pk, "approved", "Valid photo reviewed")
    review(operator, photo.pk, "approved", "Valid photo independently reviewed")
    client.force_authenticate(None)
    assert client.get(image_url(photo)).status_code == 200
    detail = client.get(f"/api/v1/centers/{center.public_id}/").data
    assert detail["coverImage"] == image_url(photo)
    directory = client.get("/api/v1/centers/").data["items"]
    assert next(item for item in directory if item["publicId"] == center.public_id)[
        "coverImage"
    ] == image_url(photo)
    assert client.get("/api/v1/discovery/home/").data["featuredGamingCenters"][0][
        "imageUrl"
    ] == image_url(photo)
    center.publication_state = "hidden"
    center.save()
    assert client.get(image_url(photo)).status_code == 404


def test_avatar_approval_replacement_withdrawal_and_cross_account_protection(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    old = submit(player, image(), purpose="avatar")
    review(operator, old.pk, "approved", "First profile photo approved")
    pending = submit(player, image("blue"), purpose="avatar")
    assert PlayerProfile.objects.get(user=player).avatar_key == image_url(old)
    with pytest.raises(PermissionDenied):
        withdraw(outsider, pending.pk)
    review(operator, pending.pk, "rejected", "Photo does not meet the requirements")
    old.refresh_from_db()
    pending.refresh_from_db()
    assert old.state == "approved"
    assert not pending.image_bytes
    assert PlayerProfile.objects.get(user=player).avatar_key == image_url(old)
    replacement = submit(player, image("green"), purpose="avatar")
    review(operator, replacement.pk, "approved", "Replacement independently reviewed")
    old.refresh_from_db()
    assert old.state == "superseded" and not old.image_bytes
    assert PlayerProfile.objects.get(user=player).avatar_key == image_url(replacement)
    withdraw(player, replacement.pk)
    assert PlayerProfile.objects.get(user=player).avatar_key == ""
    assert APIClient().get(image_url(replacement)).status_code == 404


def test_slots_pending_limits_gallery_and_removed_membership(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    photo = submit(owner, image(), purpose="gallery", center_id=center.pk, position=3)
    with pytest.raises(ValidationError):
        submit(owner, image("green"), purpose="gallery", center_id=center.pk, position=3)
    review(operator, photo.pk, "approved", "Gallery photo reviewed")
    data = APIClient().get(f"/api/v1/centers/{center.public_id}/").data
    assert data["galleryImages"] == [image_url(photo)]
    replacement = submit(owner, image("blue"), purpose="gallery", center_id=center.pk, position=3)
    CenterMembership.objects.filter(center=center, user=owner).update(is_active=False)
    with pytest.raises(PermissionDenied):
        review(operator, replacement.pk, "approved", "Removed organizer cannot publish")
    assert APIClient().get(image_url(replacement)).status_code == 404
    with pytest.raises(PermissionDenied):
        submit(outsider, image(), purpose="cover", center_id=center.pk)


def test_api_permissions_review_receipts_and_no_url_bypass(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    client = APIClient()
    path = f"/api/v1/center-admin/centers/{center.pk}/photos/"
    assert client.post(path, {"file": image(), "purpose": "cover"}).status_code in {401, 403}
    client.force_authenticate(outsider)
    assert client.get(path).status_code == 403
    assert client.get("/api/v1/operator/photos/").status_code == 403
    client.force_authenticate(owner)
    photo = client.post(path, {"file": image(), "purpose": "cover"}, format="multipart")
    assert photo.status_code == 201
    assert photo.data["state"] == "pending"
    assert "image_bytes" not in str(photo.data)
    client.force_authenticate(operator)
    result = client.post(
        f"/api/v1/operator/photos/{photo.data['id']}/review/",
        {"decision": "approved", "note": "Approved after actual inspection"},
        format="json",
    )
    assert result.status_code == 200
    client.force_authenticate(owner)
    assert (
        client.patch(
            f"/api/v1/center-admin/centers/{center.pk}/",
            {"cover_image": "https://example.org/unreviewed.jpg"},
            format="json",
        ).status_code
        == 400
    )
    assert (
        client.put(
            f"/api/v1/center-admin/centers/{center.pk}/gallery/",
            [{"url": "https://example.org/unreviewed.jpg", "public": True}],
            format="json",
        ).status_code
        == 400
    )
    CenterMembership.objects.filter(center=center, user=owner).update(role="staff")
    assert (
        client.post(path, {"file": image(), "purpose": "cover"}, format="multipart").status_code
        == 403
    )


def test_daily_quota_is_durable_even_after_rejections(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    for i in range(20):
        PhotoSubmission.objects.create(
            owner=player,
            submitted_by=player,
            purpose="avatar",
            state="rejected",
            image_bytes=b"",
            sha256=str(i),
            width=32,
            height=32,
            byte_size=0,
        )
    with pytest.raises(ValidationError):
        submit(player, image(), purpose="avatar")


@override_settings(SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
def test_upload_and_delete_require_csrf_for_real_session(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(player)
    path = "/api/v1/me/avatar/"
    assert (
        client.post(path, {"file": image(), "purpose": "avatar"}, format="multipart").status_code
        == 403
    )
    token = client.get("/api/v1/auth/csrf/").data["csrf_token"]
    photo = client.post(
        path, {"file": image(), "purpose": "avatar"}, format="multipart", HTTP_X_CSRFTOKEN=token
    )
    assert photo.status_code == 201
    endpoint = f"/api/v1/media/photos/{photo.data['id']}/"
    assert client.delete(endpoint).status_code == 403
    assert client.delete(endpoint, HTTP_X_CSRFTOKEN=token).status_code == 204


@pytest.mark.django_db(transaction=True)
def test_parallel_avatar_submissions_reserve_one_pending_slot(setup):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections

    _, player, _, _, _, _, _ = setup
    user_id = player.pk
    barrier = Barrier(2)

    def worker(color):
        close_old_connections()
        try:
            user = User.objects.get(pk=user_id)
            barrier.wait(timeout=10)
            try:
                submit(user, image(color), purpose="avatar")
                return "created"
            except ValidationError:
                return "pending"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(worker, ["red", "blue"]))
    assert sorted(outcomes) == ["created", "pending"]
    assert PhotoSubmission.objects.filter(owner=player, state="pending").count() == 1


def test_operator_can_revoke_approved_image_and_remove_avatar_publication(setup):
    from apps.gaming_resources.photos import revoke

    owner, player, outsider, operator, center, game, tournament = setup
    photo = submit(player, image(), purpose="avatar")
    review(operator, photo.pk, "approved", "An appropriate avatar approved")
    with pytest.raises(PermissionDenied):
        revoke(outsider, photo.pk, "A regular user cannot remove other users photos")
    revoke(operator, photo.pk, "Image removed after additional inspection")
    assert APIClient().get(image_url(photo)).status_code == 404
    assert PlayerProfile.objects.get(user=player).avatar_key == ""
    photo.refresh_from_db()
    assert not photo.image_bytes
    assert photo.state == "withdrawn"


def test_exif_orientation_is_applied_and_source_metadata_is_removed():
    stream = io.BytesIO()
    original = Image.new("RGB", (320, 240), "red")
    exif = original.getexif()
    exif[271] = "PRIVATE_CAMERA_IDENTIFIER"
    exif[274] = 6
    original.save(stream, "JPEG", exif=exif)
    clean, width, height = sanitize(SimpleUploadedFile("photo.jpg", stream.getvalue()), "cover")
    assert (width, height) == (240, 320)
    assert b"PRIVATE_CAMERA_IDENTIFIER" not in clean
    with Image.open(io.BytesIO(clean)) as decoded:
        assert not decoded.getexif()


def test_real_animated_small_and_damaged_images_are_rejected():
    stream = io.BytesIO()
    first = Image.new("RGB", (64, 64), "red")
    first.save(
        stream,
        "WEBP",
        save_all=True,
        append_images=[Image.new("RGB", (64, 64), "blue")],
        duration=100,
        loop=0,
    )
    with pytest.raises(ValidationError):
        sanitize(SimpleUploadedFile("animated.webp", stream.getvalue()), "cover")
    tiny = io.BytesIO()
    Image.new("RGB", (16, 16)).save(tiny, "PNG")
    with pytest.raises(ValidationError):
        sanitize(SimpleUploadedFile("tiny.png", tiny.getvalue()), "cover")
    broken = image().read()[:45]
    with pytest.raises(ValidationError):
        sanitize(SimpleUploadedFile("broken.png", broken), "cover")


def test_owner_avatar_autoapproval_is_not_repeated_by_review_form(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    photo = submit(operator, image(), purpose="avatar")
    client = APIClient()
    client.force_login(operator)
    path = f"/admin/gaming_resources/photosubmission/{photo.pk}/change/"
    assert client.get(path).status_code == 200
    response = client.post(
        path, {"decision": "approved", "note": "Self approval is not allowed", "_save": "Save"}
    )
    assert response.status_code == 200
    photo.refresh_from_db()
    assert photo.state == "approved"
