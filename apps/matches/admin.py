from django.contrib import admin

from apps.tournaments.admin import OperatorReadOnly

from .models import Match


@admin.register(Match)
class MatchAdmin(OperatorReadOnly):
    list_display = ("id", "competition_title", "source_kind", "state", "starts_at")
    list_filter = ("source_kind", "state", "opponent_kind")
    search_fields = ("id", "source_id", "competition_title", "tournament_slug")
    readonly_fields = tuple(f.name for f in Match._meta.fields)
