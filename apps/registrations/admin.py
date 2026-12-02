from django.contrib import admin

from apps.tournaments.admin import OperatorReadOnly

from .models import Registration


@admin.register(Registration)
class RegistrationAdmin(OperatorReadOnly):
    list_display = ("id", "tournament", "user", "status", "team_name", "created_at")
    list_filter = ("status",)
    readonly_fields = tuple(f.name for f in Registration._meta.fields)
