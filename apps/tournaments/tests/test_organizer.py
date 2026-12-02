import io
from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.games.models import Game
from apps.gaming_centers.models import CenterMembership, City, GamingCenter
from apps.registrations.models import Registration
from apps.tournaments.models import FinanceReceipt
from apps.tournaments.organizer_api import TournamentInput
from apps.tournaments.organizer_services import (
    commission,
    create_tournament,
    publish_tournament,
    respond_to_prize,
    review_receipt,
    submit_receipt,
    validate_receipt_image,
)


def image(color="red"):
    stream = io.BytesIO()
    Image.new("RGB", (10, 10), color).save(stream, format="PNG")
    return SimpleUploadedFile("bank.png", stream.getvalue(), content_type="image/png")


def test_commission_integer_toman_and_rounding():
    assert commission(10, 100000) == 100000
    assert commission(3, 101) == 31
    assert commission(10, 0) == 0


def test_receipt_rejects_fake_content_and_removes_trailer():
    with pytest.raises(ValidationError):
        validate_receipt_image(SimpleUploadedFile("bank.png", b"not an image"))
    original = image().read()
    clean = validate_receipt_image(SimpleUploadedFile("bank.png", original + b"PRIVATE-TRAILER"))
    assert b"PRIVATE-TRAILER" not in clean
    with Image.open(io.BytesIO(clean)) as decoded:
        assert decoded.size == (10, 10)


def values(game):
    now = timezone.now()
    return dict(
        title="Test tournament",
        description="A detailed public tournament description",
        game_id=game.pk,
        capacity=10,
        entry_fee=100000,
        starts_at=now + timedelta(days=4),
        registration_closes_at=now + timedelta(days=2),
        check_in_opens_at=now + timedelta(days=3),
        mode="solo",
        format_label="1v1",
        rules=["Respect fair play"],
        organizer_terms="Prize paid within three business days",
        prizes=[{"place": 1, "amount": 500000}, {"place": 2, "amount": 300000}],
    )


@pytest.fixture
def setup(db):
    owner = User.objects.create_user(phone="09123456781")
    player = User.objects.create_user(phone="09123456782")
    outsider = User.objects.create_user(phone="09123456783")
    operator = User.objects.create_superuser(phone="09123456784", password="test")
    city = City.objects.create(slug="karaj", name="Karaj")
    center = GamingCenter.objects.create(
        public_id="organizer-arena",
        name="Arena",
        city=city,
        district="Center",
        summary="A center for fair gaming",
        description=(
            "A detailed description of the verified gaming center and its tournament facilities."
        ),
        verified=True,
        publication_state="published",
    )
    CenterMembership.objects.create(center=center, user=owner, role="owner")
    game = Game.objects.create(
        slug="arena-game",
        name="Arena game",
        short_name="Arena",
        description="A published test game for tournaments",
        platforms=["PC"],
        publication_state="published",
    )
    t = create_tournament(owner, center.pk, values(game))
    return owner, player, outsider, operator, center, game, t


def receipt_values(**extra):
    return dict(
        kind="commission",
        amount=100000,
        bank_reference="BANK-123456",
        paid_at=timezone.now() - timedelta(minutes=1),
        **extra,
    )


def test_new_tournament_serializer_validates_dates_and_places():
    now = timezone.now()
    raw = values(type("Game", (), {"pk": "game"})())
    raw["registration_closes_at"] = now - timedelta(days=1)
    s = TournamentInput(data=raw)
    assert not s.is_valid()
    raw["registration_closes_at"] = now + timedelta(days=1)
    raw["prizes"] = [{"place": 1, "amount": 1}, {"place": 1, "amount": 2}]
    assert not TournamentInput(data=raw).is_valid()


def test_invoice_and_draft_hidden_until_paid(setup):
    owner, _, _, operator, _, _, t = setup
    assert t.commission_amount == 100000 and not t.published
    api = APIClient()
    assert api.get(f"/api/v1/tournaments/{t.pk}/").status_code == 404
    assert api.get("/api/v1/tournaments/").data["pagination"]["totalItems"] == 0
    with pytest.raises(ValidationError):
        publish_tournament(owner, t.pk)
    r = submit_receipt(owner, t.pk, receipt_values(), image())
    with pytest.raises(ValidationError):
        publish_tournament(owner, t.pk)
    review_receipt(operator, r.pk, decision="approved", note="Bank statement matched")
    publish_tournament(owner, t.pk)
    t.refresh_from_db()
    assert t.published and t.commission_state == "paid" and not t.finance_pending
    assert api.get(f"/api/v1/tournaments/{t.pk}/").status_code == 200


def test_financial_access_and_review_replay(setup):
    owner, _, outsider, operator, _, _, t = setup
    with pytest.raises(PermissionDenied):
        submit_receipt(outsider, t.pk, receipt_values(), image())
    r = submit_receipt(owner, t.pk, receipt_values(), image())
    with pytest.raises(PermissionDenied):
        review_receipt(owner, r.pk, decision="approved", note="Bank statement matched")
    review_receipt(operator, r.pk, decision="rejected", note="Bank amount does not match")
    review_receipt(operator, r.pk, decision="rejected", note="Bank amount does not match")
    with pytest.raises(ValidationError):
        review_receipt(operator, r.pk, decision="approved", note="Changed review afterwards")
    t.refresh_from_db()
    assert t.commission_state == "rejected"


def test_wrong_amount_no_receipt_created(setup):
    owner, _, _, _, _, _, t = setup
    data = receipt_values()
    data["amount"] = 99999
    with pytest.raises(ValidationError):
        submit_receipt(owner, t.pk, data, image())
    assert not FinanceReceipt.objects.exists()


def test_prize_recipient_privacy_and_dispute(setup):
    owner, player, outsider, _, _, _, t = setup
    Registration.objects.create(tournament=t, user=player)
    t.lifecycle = "completed"
    t.save(update_fields=["lifecycle"])
    data = dict(
        kind="prize",
        amount=500000,
        bank_reference="PRIZE-12345",
        paid_at=timezone.now(),
        recipient_id=player.pk,
        place=1,
    )
    r = submit_receipt(owner, t.pk, data, image("green"))
    api = APIClient()
    api.force_authenticate(outsider)
    assert api.get(f"/api/v1/finance/receipts/{r.pk}/image/").status_code == 403
    assert api.get("/api/v1/me/prizes/").data["items"] == []
    api.force_authenticate(player)
    response = api.get(f"/api/v1/finance/receipts/{r.pk}/image/")
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert api.get("/api/v1/me/prizes/").data["items"][0]["id"] == str(r.pk)
    respond_to_prize(player, r.pk, "disputed", "The transfer never arrived")
    r.refresh_from_db()
    assert r.player_response == "disputed" and r.state == "review"
    with pytest.raises(PermissionDenied):
        respond_to_prize(outsider, r.pk, "received", "")


def test_prize_requires_completed_event_and_registered_player(setup):
    owner, player, _, _, _, _, t = setup
    data = dict(
        kind="prize",
        amount=500000,
        bank_reference="PRIZE-12345",
        paid_at=timezone.now(),
        recipient_id=player.pk,
        place=1,
    )
    with pytest.raises(ValidationError):
        submit_receipt(owner, t.pk, data, image())
    t.lifecycle = "completed"
    t.save(update_fields=["lifecycle"])
    with pytest.raises(ValidationError):
        submit_receipt(owner, t.pk, data, image())


def test_owner_api_scope_and_unknown_fields(setup):
    owner, _, outsider, _, center, game, _ = setup
    api = APIClient()
    api.force_authenticate(outsider)
    path = f"/api/v1/center-admin/centers/{center.pk}/tournaments/"
    assert api.get(path).status_code == 403
    api.force_authenticate(owner)
    assert api.get(path).status_code == 200
    raw = values(game)
    for key in ["starts_at", "registration_closes_at", "check_in_opens_at"]:
        raw[key] = raw[key].isoformat()
    raw["commission_state"] = "paid"
    assert api.post(path, raw, format="json").status_code == 400


def test_draft_repricing_stops_after_receipt_submission(setup):
    from apps.tournaments.organizer_services import update_draft

    owner, _, _, _, _, game, t = setup
    data = values(game)
    data["capacity"] = 20
    t = update_draft(owner, t.pk, data)
    assert t.commission_amount == 200000
    assert t.entry_fee == 1000000  # Existing public contract uses rial.
    rdata = receipt_values()
    rdata["amount"] = 200000
    submit_receipt(owner, t.pk, rdata, image())
    with pytest.raises(ValidationError):
        update_draft(owner, t.pk, values(game))


def test_complaint_followup_and_non_operator_denial(setup):
    owner, player, outsider, operator, _, _, t = setup
    Registration.objects.create(tournament=t, user=player)
    t.lifecycle = "completed"
    t.save(update_fields=["lifecycle"])
    r = submit_receipt(
        owner,
        t.pk,
        dict(
            kind="prize",
            place=1,
            recipient_id=player.pk,
            amount=500000,
            bank_reference="PRIZE-FOLLOWUP-1",
            paid_at=timezone.now(),
        ),
        image(),
    )
    respond_to_prize(player, r.pk, "disputed", "The transfer has not arrived")
    api = APIClient()
    path = f"/api/v1/operator/finance/receipts/{r.pk}/followup/"
    api.force_authenticate(outsider)
    assert api.post(path, {"note": "A sufficiently long note"}, format="json").status_code == 403
    api.force_authenticate(operator)
    assert (
        api.post(
            path, {"note": "Contacted center and requested a bank trace"}, format="json"
        ).status_code
        == 200
    )
    api.force_authenticate(player)
    assert "bank trace" in api.get("/api/v1/me/prizes/").data["items"][0]["followupNote"]


def test_commission_cannot_be_self_approved(setup):
    owner, _, _, _, _, _, t = setup
    r = submit_receipt(owner, t.pk, receipt_values(), image())
    owner.is_staff = owner.is_superuser = True
    owner.save(update_fields=["is_staff", "is_superuser"])
    with pytest.raises(PermissionDenied):
        review_receipt(owner, r.pk, decision="approved", note="Bank statement checked")


def test_gallery_urls_are_read_only_without_moderation_bypass(setup):
    owner, _, outsider, _, center, _, _ = setup
    api = APIClient()
    path = f"/api/v1/center-admin/centers/{center.pk}/gallery/"
    api.force_authenticate(outsider)
    assert api.put(path, [], format="json").status_code == 403
    api.force_authenticate(owner)
    images = [{"url": "https://example.com/arena.png", "public": True}]
    from apps.gaming_resources.models import GalleryImage

    GalleryImage.objects.create(center=center, image_url=images[0]["url"], position=0)
    assert api.put(path, images, format="json").status_code == 400
    assert api.put(path, images + images, format="json").status_code == 400
    assert api.get(path).data["items"] == images


def test_csrf_session_financial_mutation_is_rejected(setup):
    owner, _, _, _, center, game, _ = setup
    api = APIClient(enforce_csrf_checks=True)
    api.force_login(owner)
    raw = values(game)
    for key in ["starts_at", "registration_closes_at", "check_in_opens_at"]:
        raw[key] = raw[key].isoformat()
    assert (
        api.post(
            f"/api/v1/center-admin/centers/{center.pk}/tournaments/", raw, format="json"
        ).status_code
        == 403
    )


def test_host_approval_requires_matching_owner_and_provisions_membership(setup):
    from django.contrib import admin
    from django.test import RequestFactory

    from apps.gaming_centers.admin import HostApplicationAdmin, HostReviewForm
    from apps.gaming_centers.models import HostApplication

    owner, _, outsider, operator, center, _, _ = setup
    application = HostApplication.objects.create(
        venue_name="Arena",
        manager_name="Manager",
        phone=owner.phone,
        city="Karaj",
        area="Center",
        station_count=10,
        games="Arena",
        client_key="x" * 64,
        fingerprint="y" * 64,
        bucket_start=timezone.now(),
    )
    invalid = HostReviewForm(
        data={
            "state": "approved",
            "target_center": str(center.pk),
            "owner_account": str(outsider.pk),
        },
        instance=application,
    )
    assert not invalid.is_valid()
    valid = HostReviewForm(
        data={"state": "approved", "target_center": str(center.pk), "owner_account": str(owner.pk)},
        instance=application,
    )
    assert valid.is_valid(), valid.errors
    request = RequestFactory().post("/admin/")
    request.user = operator
    HostApplicationAdmin(HostApplication, admin.site).save_model(
        request, valid.save(commit=False), valid, True
    )
    application.refresh_from_db()
    assert application.provisioned_center == center
    assert CenterMembership.objects.get(center=center, user=owner).is_active


def prepare_bracket(setup, count):
    from apps.accounts.models import PlayerProfile
    from apps.brackets.organizer import seed
    from apps.checkins.models import CheckIn

    owner, _, _, _, _, _, t = setup
    t.published = True
    t.commission_state = "paid"
    t.lifecycle = "check_in"
    t.starts_at = timezone.now() - timedelta(minutes=1)
    t.capacity = max(t.capacity, count)
    t.prize_plan = [{"place": i, "amount": 100000 // i} for i in range(1, min(3, count) + 1)]
    t.save()
    regs = []
    for index in range(count):
        user = User.objects.create_user(phone=f"09129000{index:03d}")
        PlayerProfile.objects.create(user=user, gamer_tag=f"BracketPlayer{index}")
        reg = Registration.objects.create(tournament=t, user=user)
        CheckIn.objects.create(registration=reg)
        regs.append(reg)
    seed(owner, t.pk, [str(r.pk) for r in regs])
    from apps.tournaments.services import transition_tournament

    transition_tournament(t.pk, "in_progress")
    t.refresh_from_db()
    return t, regs


def finalize_bracket_entry(owner, entry):
    from apps.brackets.organizer import change_match
    from apps.results.services import submit_venue_score

    m = entry.official_match
    change_match(owner, entry.pk, "start", str(m.revision))
    m.refresh_from_db()
    change_match(owner, entry.pk, "finish", str(m.revision))
    m.refresh_from_db()
    center = entry.round.tournament.organizer_center
    assert submit_venue_score(center, m.pk, owner, str(m.revision), 3, 1,
                              f"bracket-score-{m.pk}")["outcome"] == "finalized"


@pytest.mark.parametrize("count", [2, 3, 5, 10])
def test_bracket_real_match_progression_byes_and_podium(setup, count):
    from apps.brackets.organizer import next_round, standings
    from apps.matches.models import Match
    from apps.tournaments.services import transition_tournament

    owner = setup[0]
    t, regs = prepare_bracket(setup, count)
    with pytest.raises(ValueError):
        transition_tournament(t.pk, "completed")
    for _ in range(10):
        latest = t.bracket_rounds.order_by("-number").first()
        for entry in latest.matches.select_related("official_match"):
            if entry.official_match_id and entry.state != "completed":
                finalize_bracket_entry(owner, entry)
        if standings(t)["complete"]:
            break
        next_round(owner, t.pk)
    result = standings(t)
    assert result["complete"]
    assert [p["place"] for p in result["places"]] == list(range(1, min(3, count) + 1))
    assert len({p["playerId"] for p in result["places"]}) == min(3, count)
    assert result["places"][0]["playerId"] == str(regs[0].user_id)
    expected_matches = count - 1 + (1 if count >= 4 else 0)
    assert Match.objects.filter(source_kind="tournament").count() == expected_matches
    transition_tournament(t.pk, "completed")
    with pytest.raises(ValidationError):
        submit_receipt(
            owner,
            t.pk,
            dict(
                kind="prize",
                place=1,
                recipient_id=regs[-1].user_id,
                amount=100000,
                bank_reference="WRONG-WINNER-123",
                paid_at=timezone.now(),
            ),
            image(),
        )


def test_center_result_cannot_be_overridden_by_player_self_reporting(setup):
    from apps.brackets.organizer import change_match, standings
    from apps.results.services import submit_score
    owner, _, outsider, _, _, _, _ = setup
    t, _ = prepare_bracket(setup, 2)
    entry = t.bracket_rounds.first().matches.get()
    match = entry.official_match
    with pytest.raises(PermissionDenied):
        change_match(outsider, entry.pk, "start", str(match.revision))
    with pytest.raises(PermissionDenied):
        submit_score(match.pk, match.participant_a, str(match.revision), 4, 1, "player-result")
    finalize_bracket_entry(owner, entry)
    assert standings(t)["complete"]


def test_team_fee_uses_people_and_active_registration_locks_roster(setup):
    from apps.games.models import CompetitiveFormat
    from apps.registrations.services import register
    from apps.teams.models import TeamMembership
    from apps.teams.services import TeamConflict, create_center_team, leave, transfer_captain

    owner, player, outsider, operator, center, game, _ = setup
    CompetitiveFormat.objects.create(
        game=game,
        key="three-v-three",
        label="3v3",
        description="Three players in each team",
        team_size=3,
    )
    data = values(game)
    data.update(mode="team", team_size=3, format_key="three-v-three", format_label="3v3")
    s = TournamentInput(data=data)
    assert s.is_valid(), s.errors
    t = create_tournament(owner, center.pk, dict(s.validated_data))
    assert t.commission_amount == 300000  # 10 teams x 3 people x 100000 x 10%.
    proof = receipt_values()
    proof.update(amount=300000)
    r = submit_receipt(owner, t.pk, proof, image())
    review_receipt(operator, r.pk, decision="approved", note="Matched with the bank statement")
    publish_tournament(owner, t.pk)
    team = create_center_team(actor=owner, center_id=center.pk, name="Three players")
    TeamMembership.objects.create(team=team, user=player, role="member")
    TeamMembership.objects.create(team=team, user=outsider, role="member")
    member = User.objects.create_user(phone="09122220001")
    TeamMembership.objects.create(team=team, user=member, role="member")
    result = register(
        identifier=str(t.pk),
        user=owner,
        payload={
            "detailVersion": "1",
            "rulesVersion": "1",
            "acceptedRules": True,
            "teamId": str(team.pk),
        },
    )
    assert result["outcome"] == "confirmed"
    with pytest.raises(TeamConflict):
        leave(actor=outsider, team_id=team.pk)
    from rest_framework.exceptions import PermissionDenied as ApiPermissionDenied
    with pytest.raises(ApiPermissionDenied):
        transfer_captain(actor=player, team_id=team.pk, new_captain_id=outsider.pk)


def test_team_match_finalization_is_not_personal_elo(setup):
    from apps.rankings.services import apply_b08_event, drain_b08_events
    from apps.results.models import FinalizedResultEvent

    t = setup[-1]
    t.mode = "team"
    t.save(update_fields=["mode"])
    t, _ = prepare_bracket(setup, 2)
    entry = t.bracket_rounds.first().matches.get()
    finalize_bracket_entry(setup[0], entry)
    event = FinalizedResultEvent.objects.get(match=entry.official_match)
    with pytest.raises(ValidationError, match="individual player ratings"):
        apply_b08_event(event.pk)
    assert drain_b08_events() == 0


def test_cancel_seeded_tournament_cancels_official_games_and_byes(setup):
    from apps.matches.models import Match
    from apps.tournaments.services import transition_tournament

    t, _ = prepare_bracket(setup, 3)
    t.lifecycle = "check_in"
    t.save(update_fields=["lifecycle"])
    transition_tournament(t.pk, "cancelled")
    assert set(Match.objects.filter(source_kind="tournament").values_list("state", flat=True)) == {
        "cancelled"
    }
    for round_obj in t.bracket_rounds.all():
        assert not round_obj.matches.exclude(state="cancelled").exists()
        assert not round_obj.matches.filter(winner__isnull=False).exists()


def test_private_tournament_workspace_requires_active_membership(setup):
    owner, player, outsider, operator, center, game, t = setup
    client = APIClient()
    path = f"/api/v1/center-admin/tournaments/{t.pk}/"
    assert client.get(path).status_code in (401, 403)
    for user in [player, outsider, operator]:
        client.force_authenticate(user)
        assert client.get(path).status_code == 403
    client.force_authenticate(owner)
    response = client.get(path)
    assert response.status_code == 200
    assert response.data["tournament"]["id"] == str(t.pk)
    assert response.data["role"] == "owner"
    assert response["Cache-Control"] == "private, no-store"
    membership = CenterMembership.objects.get(center=center, user=owner)
    membership.role = "staff"
    membership.save()
    assert client.get(path).data["role"] == "staff"
    membership.is_active = False
    membership.save()
    assert client.get(path).status_code == 403


def test_organizer_checkin_scoped_timed_idempotent_and_readonly_staff(setup):
    from apps.checkins.models import CheckIn
    from apps.tournaments.models import Tournament

    owner, player, outsider, operator, center, game, t = setup
    registration = Registration.objects.create(tournament=t, user=player)
    client = APIClient()
    path = f"/api/v1/center-admin/tournaments/{t.pk}/participants/{registration.pk}/check-in/"
    client.force_authenticate(outsider)
    assert client.post(path, {}, format="json").status_code == 403
    membership = CenterMembership.objects.get(center=center, user=owner)
    membership.role = "staff"
    membership.save()
    client.force_authenticate(owner)
    assert client.post(path, {}, format="json").status_code == 403
    membership.role = "manager"
    membership.save()
    t.lifecycle = Tournament.Lifecycle.CHECK_IN
    t.save()
    assert client.post(path, {}, format="json").data["outcome"] == "unavailable"
    assert not CheckIn.objects.filter(registration=registration).exists()
    t.check_in_opens_at = timezone.now() - timedelta(minutes=1)
    t.save()
    first = client.post(path, {}, format="json")
    assert first.status_code == 200
    assert first.data["outcome"] == "completed"
    second = client.post(path, {}, format="json")
    assert second.data == first.data
    assert CheckIn.objects.filter(registration=registration).count() == 1
    t2 = create_tournament(owner, center.pk, values(game))
    foreign = f"/api/v1/center-admin/tournaments/{t2.pk}/participants/{registration.pk}/check-in/"
    assert client.post(foreign, {}, format="json").status_code == 404
