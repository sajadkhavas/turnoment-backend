from django.contrib import admin

from apps.tournaments.admin import OperatorReadOnly

from .models import BracketMatch, BracketRound


@admin.register(BracketRound)
class BracketRoundAdmin(OperatorReadOnly):
    list_display = ("id", "tournament", "number", "title")
    readonly_fields = tuple(f.name for f in BracketRound._meta.fields)


@admin.register(BracketMatch)
class BracketMatchAdmin(OperatorReadOnly):
    list_display = ("id", "round", "position", "placement", "state", "official_match", "winner")
    list_filter = ("state", "placement")
    readonly_fields = tuple(f.name for f in BracketMatch._meta.fields)
