from django.db import transaction
from django.utils import timezone

from .models import Tournament

ALLOWED_TRANSITIONS = {
    Tournament.Lifecycle.UPCOMING: {Tournament.Lifecycle.OPEN, Tournament.Lifecycle.CANCELLED},
    Tournament.Lifecycle.OPEN: {
        Tournament.Lifecycle.FILLING, Tournament.Lifecycle.CLOSED, Tournament.Lifecycle.CANCELLED
    },
    Tournament.Lifecycle.FILLING: {
        Tournament.Lifecycle.CLOSED, Tournament.Lifecycle.CANCELLED
    },
    Tournament.Lifecycle.CLOSED: {
        Tournament.Lifecycle.CHECK_IN, Tournament.Lifecycle.CANCELLED
    },
    Tournament.Lifecycle.CHECK_IN: {
        Tournament.Lifecycle.LIVE, Tournament.Lifecycle.CANCELLED
    },
    Tournament.Lifecycle.LIVE: {Tournament.Lifecycle.COMPLETED},
    Tournament.Lifecycle.COMPLETED: set(),
    Tournament.Lifecycle.CANCELLED: set(),
}


@transaction.atomic
def transition_tournament(tournament_id, target):
    tournament = Tournament.objects.select_for_update().get(pk=tournament_id)
    if tournament.lifecycle == target:
        return tournament
    if tournament.organizer_center_id and target != Tournament.Lifecycle.CANCELLED:
        if not tournament.published or tournament.commission_state != "paid":
            raise ValueError("Paid published tournament required")
        if target == Tournament.Lifecycle.COMPLETED:
            from apps.brackets.organizer import standings
            if not standings(tournament)["complete"]:
                raise ValueError("Finalize the complete tournament bracket before completion")
        if target == Tournament.Lifecycle.LIVE:
            if timezone.now() < tournament.starts_at:
                raise ValueError("Tournament start time has not arrived")
            if not tournament.bracket_rounds.exists():
                raise ValueError("Seed the checked-in bracket before starting the tournament")
    if target not in ALLOWED_TRANSITIONS[tournament.lifecycle]:
        raise ValueError("Invalid tournament lifecycle transition")
    if tournament.organizer_center_id and target == Tournament.Lifecycle.CANCELLED:
        from apps.brackets.models import BracketMatch
        from apps.brackets.organizer import sync_voided
        from apps.matches.models import Match
        from apps.matches.services import advance_match
        matches = Match.objects.select_for_update().filter(
            bracket_entry__round__tournament=tournament
        ).order_by("pk")
        for match in matches:
            if match.state in {"scheduled", "ready", "live"}:
                advance_match(match.pk, "cancelled")
                sync_voided(match)
        BracketMatch.objects.filter(
            round__tournament=tournament, official_match__isnull=True
        ).update(
            state="cancelled", winner=None
        )
        from apps.notifications.events import notify
        notify(
            tournament.registrations.filter(status="confirmed").values_list("user_id", flat=True),
               f"tournament-cancelled:{tournament.pk}", "tournament", "مسابقه لغو شد",
               "شرایط تسویه ورودی را با گیم‌نت برگزارکننده پیگیری کن.",
               "tournament-detail", tournament.slug)
    tournament.lifecycle = target
    tournament.save(update_fields=["lifecycle"])
    return tournament


def availability(tournament):
    if not tournament.published or tournament.finance_pending:
        return "ineligible"
    if tournament.lifecycle == Tournament.Lifecycle.UPCOMING:
        return "upcoming"
    if tournament.lifecycle not in {
        Tournament.Lifecycle.OPEN, Tournament.Lifecycle.FILLING
    }:
        return "closed"
    if (
        tournament.registration_closes_at
        and timezone.now() >= tournament.registration_closes_at
    ):
        return "closed"
    if tournament.registered_count >= tournament.capacity:
        return "full"
    return "available"
