from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from apps.tournaments.tests.test_organizer import setup, values, prepare_bracket
from apps.tournaments.models import PublicationCreditGrant, PublicationCreditUse
from apps.tournaments.organizer_services import create_tournament, publish_tournament


def grant(fixture, **kwargs):
    now = timezone.now()
    fields = dict(center=fixture[4], allocated_by=fixture[3], quantity=5, remaining=5,
                  starts_at=now, expires_at=now+timedelta(days=30), reason="Initial allowance")
    fields.update(kwargs)
    return PublicationCreditGrant.objects.create(**fields)


def test_paid_publication_consumes_exactly_once(setup):
    g = grant(setup)
    event = publish_tournament(setup[0], setup[6].pk)
    assert event.published and event.commission_amount == 0
    publish_tournament(setup[0], event.pk)
    g.refresh_from_db()
    assert g.remaining == 4
    assert PublicationCreditUse.objects.filter(tournament=event).count() == 1


def test_free_no_prize_still_needs_a_publication_credit(setup):
    data = values(setup[5]); data.update(entry_fee=0, prizes=[])
    event = create_tournament(setup[0], setup[4].pk, data)
    with pytest.raises(ValidationError):
        publish_tournament(setup[0], event.pk)
    g = grant(setup)
    event = publish_tournament(setup[0], event.pk)
    g.refresh_from_db()
    assert event.published and event.prize_plan == [] and g.remaining == 4


def test_expired_revoked_and_future_credits_do_not_apply(setup):
    now = timezone.now()
    grant(setup, starts_at=now-timedelta(days=31), expires_at=now-timedelta(days=1))
    grant(setup, revoked=True)
    grant(setup, starts_at=now+timedelta(days=1))
    with pytest.raises(ValidationError):
        publish_tournament(setup[0], setup[6].pk)
    assert PublicationCreditUse.objects.count() == 0


def test_failed_publication_rolls_back_credit_and_unauthorized_access(setup):
    g = grant(setup)
    with pytest.raises(PermissionDenied):
        publish_tournament(setup[2], setup[6].pk)
    event = setup[6]
    event.registration_closes_at = timezone.now()-timedelta(minutes=1)
    event.save(update_fields=["registration_closes_at"])
    with pytest.raises(ValidationError):
        publish_tournament(setup[0], event.pk)
    g.refresh_from_db()
    assert g.remaining == 5
    api = APIClient(); api.force_authenticate(setup[2])
    assert api.get(f"/api/v1/center-admin/centers/{setup[4].pk}/credits/").status_code == 403
    api.force_authenticate(setup[0])
    assert api.get(f"/api/v1/center-admin/centers/{setup[4].pk}/credits/").data["available"] == 5


@pytest.mark.parametrize("count", [2, 3, 5, 12])
def test_center_runs_real_bracket_to_completion(setup, count):
    from apps.brackets.organizer import change_match, next_round, standings
    from apps.results.services import submit_venue_score, submit_score
    from apps.tournaments.services import transition_tournament
    owner, _, outsider, _, center, _, _ = setup
    event, regs = prepare_bracket(setup, count)
    for _ in range(10):
        latest = event.bracket_rounds.order_by("-number").first()
        for entry in latest.matches.select_related("official_match"):
            if not entry.official_match_id or entry.state == "completed":
                continue
            match = entry.official_match
            change_match(owner, entry.pk, "start", str(match.revision)); match.refresh_from_db()
            change_match(owner, entry.pk, "finish", str(match.revision)); match.refresh_from_db()
            with pytest.raises(PermissionDenied):
                submit_score(match.pk, match.participant_a, str(match.revision), 3, 1, "player")
            with pytest.raises(PermissionDenied):
                submit_venue_score(center, match.pk, outsider, str(match.revision), 3, 1, "outsider")
            result = submit_venue_score(center, match.pk, owner, str(match.revision), 3, 1, f"venue-{match.pk}")
            assert result["outcome"] == "finalized"
        if standings(event)["complete"]:
            break
        next_round(owner, event.pk)
    assert standings(event)["complete"]
    assert len(standings(event)["places"]) == min(3, count)
    transition_tournament(event.pk, "completed")


def test_initial_allocation_is_not_renewed_by_repeated_install(setup):
    from django.core.management import call_command
    call_command("initialize_center_credits")
    call_command("initialize_center_credits")
    grants = PublicationCreditGrant.objects.filter(center=setup[4])
    assert grants.count() == 1
    assert grants.get().remaining == 5


def test_selected_platform_is_retained_on_update(setup):
    from apps.tournaments.organizer_services import update_draft
    game = setup[5]; game.platforms = ["PC", "PS5"]; game.save()
    data = values(game); data["game_platform"] = "PS5"
    event = update_draft(setup[0], setup[6].pk, data)
    assert event.game_platform == "PS5"


@pytest.mark.django_db(transaction=True)
def test_last_credit_cannot_be_spent_twice_concurrently(setup):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import connections
    g = grant(setup, quantity=1, remaining=1)
    second = create_tournament(setup[0], setup[4].pk, values(setup[5]))
    def publish(identifier):
        try:
            publish_tournament(setup[0], identifier)
            return True
        except ValidationError:
            return False
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(publish, [setup[6].pk, second.pk]))
    assert sorted(results) == [False, True]
    g.refresh_from_db()
    assert g.remaining == 0
    assert PublicationCreditUse.objects.count() == 1
