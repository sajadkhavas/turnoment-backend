"""Versioned lifetime XP derived from authoritative unique event receipts."""

from math import isqrt

from django.db.models import Count, F, Q

from apps.achievements.models import AchievementProgressEvent
from apps.rankings.models import AppliedMatchEvent


POLICY_VERSION = 1

MATCH_XP = 20
WIN_XP = 30
CHALLENGE_XP = 15

HONOR_XP = {
    "tournament_gold": 200,
    "tournament_silver": 100,
    "tournament_bronze": 50,
}


def level_projection(xp):
    if type(xp) is not int or xp < 0:
        raise ValueError("Invalid XP")

    level = (1 + isqrt(1 + 8 * (xp // 100))) // 2

    start = 50 * level * (level - 1)
    target = 50 * level * (level + 1)

    return {
        "xp": xp,
        "level": level,
        "levelStartXp": start,
        "nextLevelXp": target,
        "progressPercent": (
            100 * (xp - start) // (target - start)
        ),
        "remainingXp": target - xp,
    }


def progression_for_players(user_ids):
    """Three grouped database queries; no query per leaderboard player."""

    ids = list(dict.fromkeys(user_ids))

    buckets = {
        str(pk): {
            "matches": 0,
            "wins": 0,
            "challenges": 0,
            "honors": 0,
        }
        for pk in ids
    }

    if not ids:
        return {}

    for side, other in (("a", "b"), ("b", "a")):

        user_field = f"user_{side}_id"
        score_field = f"score_{side}"

        rows = AppliedMatchEvent.objects.filter(
            **{f"{user_field}__in": ids}
        ).filter(
            kind__in=["tournament", "challenge"]
        ).order_by().values(user_field).annotate(
            played=Count("pk"),
            victories=Count(
                "pk",
                filter=Q(
                    **{
                        f"{score_field}__gt": F(f"score_{other}")
                    }
                ),
            ),
            challenges=Count(
                "pk", filter=Q(kind="challenge")
            ),
        )

        for row in rows:
            bucket = buckets[str(row[user_field])]

            bucket["matches"] += row["played"] * MATCH_XP
            bucket["wins"] += row["victories"] * WIN_XP
            bucket["challenges"] += (
                row["challenges"] * CHALLENGE_XP
            )

    podiums = AchievementProgressEvent.objects.filter(
        user_id__in=ids,
        definition__code__in=HONOR_XP,
        event_key__startswith="podium-",
    ).order_by().values(
        "user_id", "definition__code"
    ).annotate(total=Count("pk"))

    for row in podiums:

        buckets[str(row["user_id"])]["honors"] += (
            row["total"] * HONOR_XP[row["definition__code"]]
        )

    return {
        user_id: {
            "playerId": user_id,
            "policyVersion": POLICY_VERSION,
            **level_projection(sum(bucket.values())),
            "breakdown": bucket,
        }
        for user_id, bucket in buckets.items()
    }


def player_progression(user_id):
    return progression_for_players([user_id])[str(user_id)]
