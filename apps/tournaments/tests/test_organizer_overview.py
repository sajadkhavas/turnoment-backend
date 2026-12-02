from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.registrations.models import Registration
from apps.tournaments.models import Tournament, PublicationCreditUse
from apps.tournaments.tests.test_organizer import setup, prepare_bracket


def client(user):
    api = APIClient(); api.force_authenticate(user); return api


def test_overview_counts_real_center_records_and_denies_other_users(setup):
    owner, player, outsider, _, center, _, event = setup
    event.published = True; event.save(update_fields=["published"])
    Registration.objects.create(tournament=event, user=player)
    path = f"/api/v1/center-admin/centers/{center.pk}/overview/"
    result = client(owner).get(path)
    assert result.status_code == 200
    assert result.data["activeEvents"] == 1
    assert result.data["monthlyRegistrations"] == 1
    assert result.data["pendingResults"] == 0
    assert client(outsider).get(path).status_code == 403
    assert client(owner).get(path, {"since": (timezone.now()-timedelta(days=33)).isoformat()}).status_code == 400


def test_overview_uses_actual_pending_match_state(setup):
    from apps.brackets.organizer import change_match
    t, _ = prepare_bracket(setup, 2)
    match = t.bracket_rounds.first().matches.get()
    m = match.official_match
    change_match(setup[0], match.pk, "start", str(m.revision)); m.refresh_from_db()
    change_match(setup[0], match.pk, "finish", str(m.revision))
    response = client(setup[0]).get(f"/api/v1/center-admin/centers/{setup[4].pk}/overview/")
    assert response.data["pendingResults"] == 1
    assert response.data["missingCheckIns"] == 0


def test_duplicate_creates_only_a_future_draft_without_financial_or_player_records(setup):
    owner, player, _, _, _, _, event = setup
    Registration.objects.create(tournament=event, user=player)
    path = f"/api/v1/center-admin/tournaments/{event.pk}/actions/"
    response = client(owner).post(path, {"command":"duplicate"}, format="json")
    assert response.status_code == 201
    clone = Tournament.objects.get(pk=response.data["id"])
    assert not clone.published and clone.starts_at > timezone.now()
    assert clone.game_platform == event.game_platform
    assert clone.prize_plan == event.prize_plan
    assert clone.registrations.count() == 0 and clone.receipts.count() == 0
    assert not PublicationCreditUse.objects.filter(tournament=clone).exists()


def test_archiving_is_persistent_and_cannot_hide_an_active_published_event(setup):
    owner, _, outsider, _, _, _, event = setup
    path = f"/api/v1/center-admin/tournaments/{event.pk}/actions/"
    assert client(outsider).post(path,{"command":"archive"},format="json").status_code == 403
    assert client(owner).post(path,{"command":"archive"},format="json").data["organizerArchived"] is True
    assert client(owner).post(path,{"command":"unarchive"},format="json").data["organizerArchived"] is False
    event.published=True;event.save(update_fields=["published"])
    assert client(owner).post(path,{"command":"archive"},format="json").status_code == 400
    event.refresh_from_db();assert event.organizer_archived is False


def test_performance_reports_real_unique_players_attendance_and_missing_denominators(setup):
    from apps.checkins.models import CheckIn
    owner, player, outsider, _, center, _, event = setup
    event.published=True;event.save(update_fields=["published"])
    path=f"/api/v1/center-admin/centers/{center.pk}/performance/"
    empty=client(owner).get(path)
    assert empty.data["attendanceRate"] is None
    assert empty.data["returningSoloRate"] is None
    reg=Registration.objects.create(tournament=event,user=player)
    CheckIn.objects.create(registration=reg)
    response=client(owner).get(path)
    assert response.status_code==200
    assert response.data["uniqueSoloPlayers"]==1
    assert response.data["registrations"]==1
    assert response.data["attendanceRate"]==100
    assert response.data["returningSoloRate"]==0
    assert sum(day["count"] for day in response.data["daily"])==1
    assert client(outsider).get(path).status_code==403


def test_staff_phone_lookup_requires_owner_and_returns_registered_account(setup):
    from apps.gaming_centers.models import CenterMembership
    owner, _, outsider, _, center, _, _ = setup
    path=f"/api/v1/center-admin/centers/{center.pk}/staff/"
    assert client(outsider).post(path,{"userPhone":outsider.phone,"role":"manager"},format="json").status_code==403
    result=client(owner).post(path,{"userPhone":outsider.phone,"role":"staff"},format="json")
    assert result.status_code==201
    assert CenterMembership.objects.get(center=center,user=outsider).role=="staff"
    assert client(owner).post(path,{"userPhone":outsider.phone,"role":"staff"},format="json").status_code==409
    assert client(owner).post(path,{"userPhone":"not-a-phone","role":"manager"},format="json").status_code==400
