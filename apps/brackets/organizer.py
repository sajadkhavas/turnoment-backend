"""Single-elimination rounds backed by real B08 Matches and final result events."""

import uuid

from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.gaming_centers.models import GamingCenter, CenterMembership
from apps.matches.models import Match
from apps.matches.services import advance_match, create_match_for_source
from apps.registrations.models import Registration
from apps.tournaments.models import Tournament
from apps.tournaments.organizer_services import audit, center_access

from .models import BracketMatch, BracketRound


def _create_pair(tournament, round_obj, position, a, b=None, *, placement=False):
    entry = BracketMatch.objects.create(
        round=round_obj,
        position=position,
        side_a=a,
        side_b=b,
        label="Third place" if placement else f"Match {position}",
        placement=placement,
    )
    if b is None:
        entry.state = BracketMatch.State.COMPLETED
        entry.winner = a
        entry.save(update_fields=["state", "winner"])
    else:
        entry.official_match = _new_match(tournament, entry)
        entry.save(update_fields=["official_match"])
    return entry


def _new_match(t, entry, *, replay=False):
    match = create_match_for_source(
        source_kind="tournament",
        source_id=str(entry.pk) + (":" + uuid.uuid4().hex if replay else ""),
        participant_a=entry.side_a.user,
        participant_b=entry.side_b.user,
        game_id=t.game_key,
        game_name=t.game_name,
        competition_title=t.title,
        starts_at=max(t.starts_at, timezone.now()) if replay else t.starts_at,
        tournament_slug=t.slug,
        round_label=entry.round.title,
        venue_id=t.center_key,
        venue_name=t.center_name,
        venue_city=t.center_city,
        format_label=t.format_label,
        allow_draw=False,
    )
    if t.mode == "team":
        match.opponent_kind = "team"
        match.save(update_fields=["opponent_kind"])
    return advance_match(match.pk, Match.State.READY)


def standings(tournament):
    latest = tournament.bracket_rounds.order_by("-number").first()
    if not latest:
        return {"complete": False, "places": []}
    matches = list(latest.matches.select_related("winner", "side_a", "side_b"))
    main = [m for m in matches if not m.placement]
    if len(main) != 1 or any(m.state != "completed" or not m.winner_id for m in matches):
        return {"complete": False, "places": []}
    final = main[0]
    runner_up = final.side_b if final.winner_id == final.side_a_id else final.side_a
    places = [
        {"place": 1, "registrationId": str(final.winner_id), "playerId": str(final.winner.user_id)}
    ]
    if runner_up:
        places.append(
            {"place": 2, "registrationId": str(runner_up.pk), "playerId": str(runner_up.user_id)}
        )
    bronze = next((m for m in matches if m.placement), None)
    if bronze:
        places.append(
            {
                "place": 3,
                "registrationId": str(bronze.winner_id),
                "playerId": str(bronze.winner.user_id),
            }
        )
    return {"complete": True, "places": places}


@transaction.atomic
def seed(user, tournament_id, registration_ids):
    t = Tournament.objects.select_for_update().get(pk=tournament_id)
    center_access(user, t.organizer_center_id, write=True)
    if not t.published or t.commission_state != "paid":
        raise ValidationError("Publish the paid tournament before seeding")
    if t.lifecycle not in {"registration_closed", "check_in"} or t.bracket_rounds.exists():
        raise ValidationError("Close registration and seed only once")
    registrations = list(
        Registration.objects.filter(
            tournament=t,
            status="confirmed",
            checkin__isnull=False,
        ).select_related("user")
    )
    by_id = {str(r.pk): r for r in registrations}
    if len(registration_ids) < 2 or len(set(registration_ids)) != len(registration_ids):
        raise ValidationError("At least two distinct checked-in registrations are required")
    if set(registration_ids) != set(by_id):
        raise ValidationError("Seed exactly all confirmed checked-in participants")
    ordered = [by_id[pk] for pk in registration_ids]
    size = 1 << (len(ordered) - 1).bit_length()
    byes = size - len(ordered)
    round_obj = BracketRound.objects.create(tournament=t, number=1, title="Round 1")
    position = 1
    for reg in ordered[:byes]:
        _create_pair(t, round_obj, position, reg)
        position += 1
    rest = ordered[byes:]
    for a, b in zip(rest[::2], rest[1::2], strict=True):
        _create_pair(t, round_obj, position, a, b)
        position += 1
    audit(user, t, "bracket_seeded", entrants=len(ordered))
    return round_obj


@transaction.atomic
def next_round(user, tournament_id):
    t = Tournament.objects.select_for_update().get(pk=tournament_id)
    center_access(user, t.organizer_center_id, write=True)
    if t.lifecycle != "in_progress":
        raise ValidationError("Tournament must be in progress")
    latest = t.bracket_rounds.order_by("-number").first()
    if not latest:
        raise ValidationError("Seed the bracket first")
    previous = list(
        latest.matches.filter(placement=False).select_related("winner", "side_a", "side_b")
    )
    if len(previous) < 2:
        raise ValidationError("The final round already exists")
    if any(m.state != "completed" or not m.winner_id for m in previous):
        raise ValidationError(
            "All preceding results must be finalized; unresolved disputes block progress"
        )
    winners = [m.winner for m in previous]
    if len(winners) % 2:
        raise ValidationError("Invalid bracket shape")
    number = latest.number + 1
    round_obj = BracketRound.objects.create(tournament=t, number=number, title=f"Round {number}")
    for i, (a, b) in enumerate(zip(winners[::2], winners[1::2], strict=True), 1):
        _create_pair(t, round_obj, i, a, b)
    if len(winners) == 2 and any(p["place"] == 3 for p in t.prize_plan):
        losers = [(m.side_b if m.winner_id == m.side_a_id else m.side_a) for m in previous]
        losers = [r for r in losers if r]
        if losers:
            _create_pair(
                t, round_obj, 2, losers[0], losers[1] if len(losers) > 1 else None, placement=True
            )
    audit(user, t, "bracket_advanced", round_number=number)
    return round_obj


@transaction.atomic
def change_match(user, entry_id, command, revision):
    ref = BracketMatch.objects.select_related("round").get(pk=entry_id)
    t = Tournament.objects.select_for_update().get(pk=ref.round.tournament_id)
    if not t.organizer_center_id:
        raise PermissionDenied("Hosting center required")
    GamingCenter.objects.select_for_update().get(pk=t.organizer_center_id)
    center_access(user, t.organizer_center_id, write=True)
    if t.lifecycle != "in_progress" or not ref.official_match_id:
        raise ValidationError("A live tournament and an official match are required")
    match = Match.objects.select_for_update().get(pk=ref.official_match_id)
    entry = BracketMatch.objects.select_for_update().get(pk=entry_id)
    if entry.official_match_id != match.pk:
        raise ValidationError("Official match changed; refresh before retrying")
    if str(match.revision) != revision:
        raise ValidationError("Match revision changed; refresh the bracket")
    if command in {"pause", "resume"}:
        expected = command == "resume"
        if match.state != "live" or entry.paused != expected:
            raise ValidationError("Invalid pause transition")
        entry.paused = command == "pause"
        entry.save(update_fields=["paused"])
        match.revision += 1
        match.save(update_fields=["revision"])
        audit(user, t, "bracket_match_changed", entry_id=str(entry.pk), command=command)
        return entry
    if command == "start" and entry.station_id:
        from apps.gaming_resources.models import Station
        station = Station.objects.select_for_update().get(pk=entry.station_id)
        if station.center_id != t.organizer_center_id or station.state != "active":
            raise ValidationError("Station is not active in this center")
        if BracketMatch.objects.filter(station_id=entry.station_id, official_match__state="live").exclude(pk=entry.pk).exists():
            raise ValidationError("Station is busy in another match")
    if command == "finish" and entry.paused:
        raise ValidationError("Resume the match before finishing")
    if command == "replay":
        if match.state != "cancelled" or entry.winner_id:
            raise ValidationError("Only voided unresolved games may be replayed")
        entry.official_match = _new_match(t, entry, replay=True)
        entry.state = "scheduled"
        entry.score_a = entry.score_b = None
        entry.save(update_fields=["official_match", "state", "score_a", "score_b"])
    else:
        targets = {"start": ("ready", "live"), "finish": ("live", "awaiting-result")}
        if command not in targets or match.state != targets[command][0]:
            raise ValidationError("Invalid match transition")
        advance_match(match.pk, targets[command][1])
        entry.state = "live"
        entry.save(update_fields=["state"])
    audit(user, t, "bracket_match_changed", entry_id=str(entry.pk), command=command)
    return entry


def sync_finalized(match, event):
    """Called inside the existing B08 finalization transaction; lock Match before entry."""
    entry = BracketMatch.objects.select_for_update().filter(official_match=match).first()
    if entry is None:
        return
    if event.score_a == event.score_b:
        raise ValidationError("An elimination match requires a winner")
    entry.score_a, entry.score_b = event.score_a, event.score_b
    entry.winner_id = entry.side_a_id if event.score_a > event.score_b else entry.side_b_id
    entry.state = "completed"
    entry.save(update_fields=["score_a", "score_b", "winner", "state"])


def sync_voided(match):
    BracketMatch.objects.filter(official_match=match).update(state="cancelled", winner=None)


@transaction.atomic
def assign_match(user, entry_id, revision, station_id, referee_id):
    from apps.gaming_resources.models import Station
    ref = BracketMatch.objects.select_related("round").get(pk=entry_id)
    t = Tournament.objects.select_for_update().get(pk=ref.round.tournament_id)
    if not t.organizer_center_id:
        raise PermissionDenied("Hosting center required")
    GamingCenter.objects.select_for_update().get(pk=t.organizer_center_id)
    center_access(user, t.organizer_center_id, write=True)
    entry = BracketMatch.objects.select_for_update().get(pk=entry_id)
    if not entry.official_match_id:
        raise ValidationError("A match is required")
    match = Match.objects.select_for_update().get(pk=entry.official_match_id)
    if str(match.revision) != revision:
        raise ValidationError("Match revision changed; refresh the bracket")
    if match.state not in {"scheduled", "ready"}:
        raise ValidationError("Assignments are fixed once a match starts")
    if station_id and not Station.objects.select_for_update().filter(pk=station_id, center_id=t.organizer_center_id, state="active").first():
        raise ValidationError("Station is not active in this center")
    if referee_id and not CenterMembership.objects.filter(center_id=t.organizer_center_id, user_id=referee_id, is_active=True).exists():
        raise ValidationError("Referee must be an active center member")
    entry.station_id, entry.referee_id = station_id, referee_id
    entry.save(update_fields=["station", "referee"])
    match.revision += 1
    match.save(update_fields=["revision"])
    audit(user, t, "bracket_assignment_changed", entry_id=str(entry.pk), station=str(station_id or ""), referee=str(referee_id or ""))
    return entry
