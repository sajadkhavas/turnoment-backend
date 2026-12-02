# ruff: noqa: F811
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from apps.gaming_centers.models import HostApplication
from apps.tournaments.tests.test_organizer import (
    image,
    receipt_values,
    setup,  # noqa: F401
    submit_receipt,
)

pytestmark = pytest.mark.django_db


def test_finance_admin_reviews_real_receipt_and_prevents_self_review(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    receipt = submit_receipt(owner, tournament.pk, receipt_values(), image())
    client = APIClient()
    client.force_login(operator)
    path = f"/admin/tournaments/financereceipt/{receipt.pk}/change/"
    assert client.get(path).status_code == 200
    response = client.post(path, {"decision": "approved", "note": "Bank transfer verified safely"})
    assert response.status_code == 302
    receipt.refresh_from_db()
    tournament.refresh_from_db()
    assert receipt.state == "approved" and receipt.reviewed_by == operator
    assert tournament.commission_state == "paid"


def test_finance_admin_blocks_owner_and_third_party(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    receipt = submit_receipt(owner, tournament.pk, receipt_values(), image())
    owner.is_staff = owner.is_superuser = True
    owner.save()
    client = APIClient()
    path = f"/admin/tournaments/financereceipt/{receipt.pk}/change/"
    client.force_login(owner)
    response = client.post(path, {"decision": "approved", "note": "Own payment cannot be approved"})
    assert response.status_code == 200
    receipt.refresh_from_db()
    assert receipt.state == "review"
    client.force_login(outsider)
    assert client.get(path).status_code == 302


def test_host_tracking_requires_matching_authenticated_phone(setup):
    from django.utils import timezone

    owner, player, outsider, operator, center, game, tournament = setup
    HostApplication.objects.create(
        venue_name="Private venue",
        manager_name="Private owner",
        phone=owner.phone,
        city="Karaj",
        area="Private district",
        station_count=10,
        games="FC",
        client_key="a" * 64,
        fingerprint="b" * 64,
        bucket_start=timezone.now(),
    )
    client = APIClient()
    url = "/api/v1/me/host-applications/"
    assert client.get(url).status_code == 403
    client.force_authenticate(outsider)
    assert client.get(url).data == {"items": []}
    client.force_authenticate(owner)
    response = client.get(url)
    assert len(response.data["items"]) == 1
    assert response.data["items"][0]["venueName"] == "Private venue"
    assert "no-store" in response["Cache-Control"]
    assert "client_key" not in str(response.data) and "Private owner" not in str(response.data)


def test_once_worker_returns_failure_for_drain_failure_without_leaking_exception():
    output = StringIO()
    with (
        patch(
            "apps.notifications.management.commands.process_player_events.drain_b08_events",
            side_effect=RuntimeError("secret-provider-key"),
        ),
        patch(
            "apps.notifications.management.commands.process_player_events.dispatch_one",
            return_value=False,
        ),
        pytest.raises(CommandError),
    ):
        call_command("process_player_events", once=True, stderr=output)
    assert "secret-provider-key" not in output.getvalue()
    assert "events retained" in output.getvalue()


def test_worker_does_not_crash_loop_on_delivery_drain_failure():
    output = StringIO()
    with (
        patch(
            "apps.notifications.management.commands.process_player_events.drain_b08_events",
            return_value=0,
        ),
        patch(
            "apps.notifications.management.commands.process_player_events.dispatch_one",
            side_effect=RuntimeError("private endpoint"),
        ),
        pytest.raises(CommandError),
    ):
        call_command("process_player_events", once=True, stderr=output)
    assert "private endpoint" not in output.getvalue()
    assert "queue retained" in output.getvalue()


def test_finance_admin_follows_up_complaint_and_notifies_recipient(setup):
    from apps.notifications.models import Notification
    from apps.tournaments.models import FinanceReceipt

    owner, player, outsider, operator, center, game, tournament = setup
    receipt = submit_receipt(owner, tournament.pk, receipt_values(), image())
    FinanceReceipt.objects.filter(pk=receipt.pk).update(
        kind="prize", place=1, recipient=player, player_response="disputed"
    )
    client = APIClient()
    client.force_login(operator)
    response = client.post(
        f"/admin/tournaments/financereceipt/{receipt.pk}/change/",
        {
            "followup": "We have reviewed the recipient bank transfer complaint",
        },
    )
    assert response.status_code == 302
    receipt.refresh_from_db()
    assert receipt.followup_by == operator
    assert "reviewed" in receipt.followup_note
    assert Notification.objects.filter(recipient=player, target_kind="my-prizes").exists()


def test_admin_retries_only_failed_deliveries_and_records_audit(setup):
    from django.contrib import admin
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.test import RequestFactory
    from django.utils import timezone

    from apps.audit.models import AuditRecord
    from apps.notifications.admin import DeliveryAdmin
    from apps.notifications.models import Notification, NotificationDelivery

    owner, player, outsider, operator, center, game, tournament = setup
    note = Notification.objects.create(
        recipient=player,
        event_key="release:failed-delivery",
        kind="system",
        title="Status",
        body="A test notification",
        occurred_at=timezone.now(),
    )
    failed = NotificationDelivery.objects.create(
        notification=note,
        channel="sms",
        destination_key="test-failed",
        state="failed",
        attempts=8,
    )
    sent = NotificationDelivery.objects.create(
        notification=note,
        channel="sms",
        destination_key="test-sent",
        state="sent",
        attempts=1,
    )
    request = RequestFactory().post("/admin/")
    request.user = operator
    request.session = {}
    request._messages = FallbackStorage(request)
    DeliveryAdmin(NotificationDelivery, admin.site).retry_failed(
        request, NotificationDelivery.objects.all()
    )
    failed.refresh_from_db()
    sent.refresh_from_db()
    assert failed.state == "retry" and failed.attempts == 0
    assert sent.state == "sent" and sent.attempts == 1
    assert AuditRecord.objects.filter(action="delivery_retry_requested").count() == 1


@pytest.mark.parametrize(
    "sender",
    [
        "apps.accounts.otp.DisabledOtpSender",
        "apps.accounts.otp.ConsoleOtpSender",
        "apps.accounts.otp.MemoryOtpSender",
    ],
)
def test_readiness_never_marks_disabled_or_test_otp_as_production(sender, settings):
    import json

    settings.OTP_SENDER_BACKEND = sender
    output = StringIO()
    with patch("redis.Redis.from_url", side_effect=RuntimeError("unavailable")):
        call_command("release_readiness", stdout=output)
    result = json.loads(output.getvalue())
    assert result["checks"]["configured_production_otp"] is False
    assert "sms_real_delivery" in result["external_acceptance_required"]


def test_qa_snapshot_reads_cover_and_photos_without_database_writes(setup, settings):
    import contextlib
    import runpy

    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    owner, player, outsider, operator, center, game, tournament = setup
    center.public_id = "sajad-qa-gaming-center"
    center.save(update_fields=["public_id"])
    output = StringIO()
    with (
        CaptureQueriesContext(connection) as captured,
        contextlib.redirect_stdout(output),
        patch("redis.Redis.from_url", side_effect=RuntimeError("unavailable")),
    ):
        runpy.run_path(str(settings.BASE_DIR / "scripts" / "inspect_qa_state.py"))
    assert '"qaCenterFound": true' in output.getvalue()
    assert '"coverImage": null' in output.getvalue()
    assert "recentPhotos" in output.getvalue()
    assert not any(
        query["sql"]
        .lstrip()
        .upper()
        .startswith(("INSERT ", "UPDATE ", "DELETE ", "CREATE ", "DROP "))
        for query in captured.captured_queries
    )
