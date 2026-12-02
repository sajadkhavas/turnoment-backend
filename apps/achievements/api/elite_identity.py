"""Public-only competitive identity derived from authoritative receipts."""

from collections import defaultdict, deque
from uuid import UUID

from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.progression import (
    MATCH_XP,
    WIN_XP,
    HONOR_XP,
    level_projection,
)

from apps.achievements.models import AchievementProgressEvent
from apps.brackets.models import BracketMatch
from apps.games.models import Game
from apps.rankings.api import USERNAME, public_ratings_for_user
from apps.rankings.models import AppliedMatchEvent, PublicRankingIdentity
from apps.tournaments.models import Tournament


def elite_identity(identity):

    user = identity.user
    now = timezone.now()

    public_games = Game.objects.filter(
        publication_state="published",
    ).values("pk")

    public_tournaments = Tournament.objects.filter(
        published=True,
        lifecycle="completed",
        mode="solo",
        team_size=1,
        game_key__in=public_games,
    )

    public_matches = BracketMatch.objects.filter(
        round__tournament__in=public_tournaments,
        state="completed",
        official_match__isnull=False,
        official_match__state="completed",
    ).values("official_match_id")

    events = AppliedMatchEvent.objects.filter(
        Q(user_a=user) | Q(user_b=user),
        kind="tournament",
        game__publication_state="published",
        season__is_published=True,
        season__starts_at__lte=now,
        source_match_id__in=public_matches,
    ).order_by(
        "finalized_at",
        "applied_at",
        "source_event_id",
    )

    snapshots = list(
        public_ratings_for_user(user).filter(
            kind="tournament",
            season__starts_at__lte=now,
        )[:24]
    )

    scopes = {
        (s.game_id, s.season_id): s
        for s in snapshots
    }

    histories = defaultdict(
        lambda: deque(maxlen=12)
    )

    history_counts = defaultdict(int)

    played = wins = losses = draws = 0
    current = best = 0
    recent = deque(maxlen=5)

    for event in events.iterator(chunk_size=500):

        side_a = event.user_a_id == user.pk

        score, opponent, before, after = (
            (
                event.score_a,
                event.score_b,
                event.rating_a_before,
                event.rating_a_after,
            )
            if side_a else
            (
                event.score_b,
                event.score_a,
                event.rating_b_before,
                event.rating_b_after,
            )
        )

        played += 1

        if score > opponent:
            outcome = "win"
            wins += 1
            current += 1
            best = max(best, current)
        elif score < opponent:
            outcome = "loss"
            losses += 1
            current = 0
        else:
            outcome = "draw"
            draws += 1
            current = 0

        recent.append(outcome)

        scope = (event.game_id, event.season_id)

        if scope in scopes:
            histories[scope].append(
                (before, after)
            )
            history_counts[scope] += 1

    honor_counts = {
        "gold": 0,
        "silver": 0,
        "bronze": 0,
    }

    codes = {
        "tournament_gold": "gold",
        "tournament_silver": "silver",
        "tournament_bronze": "bronze",
    }

    receipts = AchievementProgressEvent.objects.filter(
        user=user,
        definition__code__in=codes,
        event_key__startswith="podium-",
    ).values_list(
        "definition__code",
        "event_key",
    )

    pairs = {}

    for code, key in receipts:
        tournament_id = UUID(
            key[len("podium-"):]
        )

        if tournament_id in pairs and pairs[tournament_id] != code:
            raise RuntimeError("Conflicting award receipts")

        pairs[tournament_id] = code

    public_honor_ids = public_tournaments.filter(
        pk__in=pairs,
    ).values_list("pk", flat=True)

    honor_xp = 0

    for tournament_id in public_honor_ids:
        code = pairs[tournament_id]

        honor_counts[codes[code]] += 1
        honor_xp += HONOR_XP[code]

    xp = (
        played * MATCH_XP +
        wins * WIN_XP +
        honor_xp
    )

    charts = []

    for scope, snapshot in scopes.items():

        pairs_history = list(histories[scope])

        if not pairs_history:
            continue

        # Do not publish a chart containing missing or hidden events.
        if history_counts[scope] != snapshot.played:
            continue

        if any(
            a[1] != b[0]
            for a, b in zip(
                pairs_history,
                pairs_history[1:],
            )
        ):
            continue

        if pairs_history[-1][1] != snapshot.rating:
            continue

        charts.append({
            "snapshotId": str(snapshot.pk),
            "points": [
                pairs_history[0][0],
                *[after for _, after in pairs_history],
            ],
        })

    return {
        "playerId": str(user.pk),
        "username": identity.username,
        **level_projection(xp),
        "honors": honor_counts,
        "form": {
            "played": played,
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "currentWinStreak": current,
            "bestWinStreak": best,
            "winRate": 100 * wins // played if played else None,
            "recent": list(reversed(recent)),
        },
        "histories": charts,
    }


class PublicEliteIdentityView(APIView):

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, username):

        if not USERNAME.fullmatch(username):
            raise Http404

        identity = PublicRankingIdentity.objects.select_related(
            "user__player_profile",
        ).filter(
            username=username,
            is_published=True,
            user__is_active=True,
            user__player_profile__gamer_tag__isnull=False,
        ).exclude(
            user__player_profile__gamer_tag="",
        ).first()

        if identity is None:
            raise Http404

        response = Response(
            elite_identity(identity)
        )

        response["Cache-Control"] = "no-store"

        return response
