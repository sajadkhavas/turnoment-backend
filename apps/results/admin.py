from django.contrib import admin

from apps.tournaments.admin import OperatorReadOnly

from .models import FinalizedResultEvent, MatchResult


@admin.register(MatchResult)
class MatchResultAdmin(OperatorReadOnly):
    list_display = ("id", "match", "score_a", "score_b", "reported_at", "finalized_at")
    readonly_fields = tuple(f.name for f in MatchResult._meta.fields)


@admin.register(FinalizedResultEvent)
class FinalizedResultEventAdmin(OperatorReadOnly):
    list_display = ("id", "match", "score_a", "score_b", "finalized_at")
    readonly_fields = tuple(f.name for f in FinalizedResultEvent._meta.fields)
