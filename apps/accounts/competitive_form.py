"""Read-only competitive form derived from verified ranking receipts."""

from collections import deque

from django.db.models import Q

from apps.rankings.models import AppliedMatchEvent


class FormAccumulator:
    def __init__(self):
        self.played = 0
        self.wins = 0
        self.losses = 0
        self.draws = 0
        self.current = 0
        self.best = 0
        self.recent = deque(maxlen=5)

    def consume(self, match):
        result = match["outcome"]

        if result not in ("win", "loss", "draw"):
            raise ValueError("Invalid outcome")

        self.played += 1

        if result == "win":
            self.wins += 1
            self.current += 1
            self.best = max(self.best, self.current)
        else:
            self.current = 0

            if result == "loss":
                self.losses += 1
            else:
                self.draws += 1

        self.recent.append(match)

    def projection(self):
        return {
            "played": self.played,
            "wins": self.wins,
            "losses": self.losses,
            "draws": self.draws,
            "currentWinStreak": self.current,
            "bestWinStreak": self.best,
            "winRate": (
                100 * self.wins // self.played
                if self.played else None
            ),
            "recent": list(reversed(self.recent)),
        }


def competitive_form(user_id):
    accumulators = {
        key: FormAccumulator()
        for key in ("all", "tournament", "challenge")
    }

    events = AppliedMatchEvent.objects.filter(
        Q(user_a_id=user_id) | Q(user_b_id=user_id),
        kind__in=["tournament", "challenge"],
    ).select_related("game").order_by(
        "finalized_at", "applied_at", "source_event_id"
    )

    for event in events.iterator(chunk_size=500):

        side_a = str(event.user_a_id) == str(user_id)

        score, opponent = (
            (event.score_a, event.score_b)
            if side_a else
            (event.score_b, event.score_a)
        )

        outcome = (
            "win" if score > opponent else
            "loss" if score < opponent else
            "draw"
        )

        match = {
            "matchId": str(event.source_match_id),
            "game": event.game.name,
            "competition": event.competition_title,
            "kind": event.kind,
            "outcome": outcome,
            "score": score,
            "opponentScore": opponent,
            "finalizedAt": event.finalized_at.isoformat(),
        }

        accumulators["all"].consume(match)
        accumulators[event.kind].consume(match)

    return {
        "playerId": str(user_id),
        **{
            scope: value.projection()
            for scope, value in accumulators.items()
        },
    }
