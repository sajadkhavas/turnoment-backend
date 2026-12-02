from django.conf import settings
from django.utils.module_loading import import_string


def eligible_teams(user, tournament):
    """B06 integration seam. Fail closed until a real team-membership adapter is installed.

    Adapter signature: (user, tournament) -> iterable of dicts with id, name,
    memberCount and role ('captain' or 'member'). Only captain may register.
    """
    if tournament.organizer_center_id and tournament.mode == "team":
        from apps.registrations.models import Registration
        from apps.teams.models import TeamMembership
        from apps.teams.services import tournament_eligible_teams
        competing = list(Registration.objects.filter(
            tournament=tournament, status="confirmed"
        ).exclude(team_id="").values_list("team_id", flat=True))
        result = []
        for team in tournament_eligible_teams(user, tournament):
            if team["memberCount"] != tournament.team_size:
                continue
            members = TeamMembership.objects.filter(team_id=team["id"]).values_list(
                "user_id", flat=True
            )
            if TeamMembership.objects.filter(user_id__in=members, team_id__in=competing).exclude(
                team_id=team["id"]
            ).exists():
                continue
            result.append(team)
        return result
    dotted_path = getattr(settings, "TOURNAMENT_TEAM_ELIGIBILITY_HOOK", "")
    if not dotted_path:
        return []
    return list(import_string(dotted_path)(user, tournament))
