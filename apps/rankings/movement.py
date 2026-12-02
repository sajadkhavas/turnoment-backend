"""Read-only rank movement projection from authoritative match receipts."""

import logging

from .models import AppliedMatchEvent

logger = logging.getLogger(__name__)


def neutral():
    return {"direction": "flat", "positions": 0}


def latest_rank_event(game, season, kind):

    return AppliedMatchEvent.objects.filter(
        game=game,
        season=season,
        kind=kind,
    ).order_by(
        "-finalized_at",
        "-applied_at",
        "-source_event_id",
    ).values(
        "source_event_id",
        "user_a_id",
        "user_b_id",
        "score_a",
        "score_b",
        "rating_a_before",
        "rating_b_before",
        "rating_a_after",
        "rating_b_after",
    ).first()


def rank_key(row):

    user, rating, wins, played = row

    return (-rating, -wins, -played, str(user))


def project_movements(current, event):

    if not event:
        return {}

    current = list(current)

    if len({row[0] for row in current}) != len(current):
        return {}

    affected = {
        event["user_a_id"]: (
            event["rating_a_before"],
            event["rating_a_after"],
            int(event["score_a"] > event["score_b"]),
        ),
        event["user_b_id"]: (
            event["rating_b_before"],
            event["rating_b_after"],
            int(event["score_b"] > event["score_a"]),
        ),
    }

    previous = []

    for user, rating, wins, played in current:

        if user not in affected:
            previous.append(
                (user, rating, wins, played)
            )
            continue

        before, after, won = affected[user]

        if (
            rating != after
            or played < 1
            or wins < won
            or wins > played
        ):
            logger.warning(
                "Rank movement suppressed: inconsistent receipt"
            )

            return {}

        if played == 1:
            continue

        previous.append(
            (user, before, wins - won, played - 1)
        )

    previous.sort(key=rank_key)
    current.sort(key=rank_key)

    old_positions = {
        row[0]: position
        for position, row in enumerate(previous, 1)
    }

    result = {}

    for position, row in enumerate(current, 1):

        user = row[0]

        if user not in old_positions:
            result[user] = neutral()
            continue

        difference = old_positions[user] - position

        result[user] = {
            "direction": (
                "up" if difference > 0 else
                "down" if difference < 0 else
                "flat"
            ),
            "positions": min(abs(difference), 999),
        }

    return result


def page_movements(
    rows,
    game,
    season,
    kind,
    anchor,
    page_rows,
    start,
    count,
):

    if not anchor or not page_rows:
        return {}

    current = list(
        rows.values_list(
            "user_id",
            "rating",
            "wins",
            "played",
        )
    )

    if latest_rank_event(game, season, kind) != anchor:
        return {}

    if len(current) != count:
        return {}

    expected = [
        (
            row.user_id,
            row.rating,
            row.wins,
            row.played,
        )
        for row in page_rows
    ]

    if current[start:start + len(expected)] != expected:
        return {}

    return project_movements(current, anchor)
