"""Official individual tournament podiums using durable achievement receipts."""

from uuid import UUID

from django.db import connection, transaction

from apps.achievements.models import (
    AchievementCategory,
    AchievementDefinition,
    AchievementProgressEvent,
)
from apps.achievements.services import record_progress
from apps.brackets.models import BracketMatch
from apps.brackets.organizer import standings
from apps.registrations.models import Registration
from apps.results.models import FinalizedResultEvent
from apps.tournaments.models import Tournament


LOCK_KEY = 90620261202

PREFIX = "podium-"

CATALOG = {
    1: (
        "tournament_gold",
        "اولین قهرمانی",
        "کسب مقام اول در یک تورنمنت رسمی انفرادی.",
    ),
    2: (
        "tournament_silver",
        "اولین مدال نقره",
        "کسب مقام دوم در یک تورنمنت رسمی انفرادی.",
    ),
    3: (
        "tournament_bronze",
        "اولین مدال برنز",
        "کسب مقام سوم در یک تورنمنت رسمی انفرادی.",
    ),
}

CODES = [entry[0] for entry in CATALOG.values()]


def tournaments():
    return Tournament.objects.filter(
        published=True,
        lifecycle="completed",
        mode="solo",
        team_size=1,
    ).order_by("pk")


def official_podium(tournament):
    """Return verified registrations, never infer podium from Elo."""

    if (
        tournament.lifecycle != "completed"
        or not tournament.published
        or tournament.mode != "solo"
        or tournament.team_size != 1
    ):
        return []

    if not tournament.bracket_rounds.exists():
        return []

    official = standings(tournament)

    if not official["complete"]:
        return []

    matches = BracketMatch.objects.filter(
        round__tournament=tournament,
        official_match__isnull=False,
    ).select_related("official_match")

    verified = 0

    for entry in matches:

        match = entry.official_match

        if (
            entry.state != "completed"
            or match.state != "completed"
            or match.source_kind != "tournament"
            or match.game_id != tournament.game_key
            or match.opponent_kind == "team"
        ):
            return []

        if not FinalizedResultEvent.objects.filter(
            match_id=match.pk,
            player_a_id=match.participant_a_id,
            player_b_id=match.participant_b_id,
            score_a=entry.score_a,
            score_b=entry.score_b,
        ).exists():
            return []

        verified += 1

    if not verified:
        return []

    result = []
    seen_places = set()
    seen_players = set()

    for item in official["places"]:

        place = item["place"]

        if place not in CATALOG:
            continue

        reg = Registration.objects.select_related("user").filter(
            pk=item["registrationId"],
            tournament=tournament,
            status="confirmed",
            checkin__isnull=False,
        ).first()

        if (
            reg is None
            or reg.team_id
            or str(reg.user_id) != str(item["playerId"])
            or place in seen_places
            or reg.user_id in seen_players
        ):
            return []

        seen_places.add(place)
        seen_players.add(reg.user_id)

        result.append((place, reg))

    if not {1, 2}.issubset(seen_places):
        return []

    return sorted(result, key=lambda x: str(x[1].user_id))


def seed_catalog():
    category, _ = AchievementCategory.objects.get_or_create(
        pk="tournament-honors",
        defaults={"name": "افتخارات مسابقات"},
    )

    definitions = {}

    for place, (code, title, description) in CATALOG.items():

        fields = {
            "category": category,
            "title": title,
            "description": description,
            "target": 1,
            "has_progress": False,
            "is_published": True,
            "position": 100 + place,
        }

        definition, _ = AchievementDefinition.objects.get_or_create(
            code=code,
            defaults=fields,
        )

        for field, expected in fields.items():
            if getattr(definition, field) != expected:
                raise RuntimeError(f"Catalog conflict: {code}/{field}")

        definitions[place] = definition

    return definitions


@transaction.atomic
def project_honors():
    """Award one receipt per official tournament/place/user."""

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(%s)",
            [LOCK_KEY],
        )

    definitions = seed_catalog()
    created = 0

    for tournament in tournaments().select_for_update().iterator(
        chunk_size=100
    ):

        podium = official_podium(tournament)

        if not podium:
            continue

        key = PREFIX + str(tournament.pk)

        expected = {
            (reg.user_id, definitions[place].pk)
            for place, reg in podium
        }

        existing = set(
            AchievementProgressEvent.objects.filter(
                event_key=key,
                definition__code__in=CODES,
            ).values_list("user_id", "definition_id")
        )

        if existing - expected:
            raise RuntimeError(
                f"Podium receipt conflict: {tournament.pk}"
            )

        for place, reg in podium:

            definition = definitions[place]

            if (reg.user_id, definition.pk) in existing:
                continue

            record_progress(
                user=reg.user,
                definition_id=definition.pk,
                event_key=key,
                increment=1,
            )

            created += 1

    return created


def player_honors(user):
    """Use durable award receipts, not capped achievement progress."""

    receipts = AchievementProgressEvent.objects.filter(
        user=user,
        definition__code__in=CODES,
        event_key__startswith=PREFIX,
    ).values_list("definition__code", "event_key")

    code_to_place = {
        values[0]: place
        for place, values in CATALOG.items()
    }

    pairs = {}

    for code, key in receipts:

        tournament_id = UUID(key[len(PREFIX):])
        place = code_to_place[code]

        if tournament_id in pairs and pairs[tournament_id] != place:
            raise RuntimeError("Conflicting podium receipts")

        pairs[tournament_id] = place

    events = Tournament.objects.filter(
        pk__in=pairs,
    ).order_by("-starts_at", "-pk")

    counts = {
        "gold": 0,
        "silver": 0,
        "bronze": 0,
    }

    names = {1: "gold", 2: "silver", 3: "bronze"}

    for place in pairs.values():
        counts[names[place]] += 1

    return {
        "playerId": str(user.pk),
        "counts": counts,
        "total": sum(counts.values()),
        "items": [
            {
                "tournamentId": str(t.pk),
                "title": t.title,
                "game": t.game_name,
                "place": pairs[t.pk],
                "startsAt": t.starts_at.isoformat(),
            }
            for t in events[:12]
        ],
    }
