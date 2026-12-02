from django.contrib import admin

from apps.tournaments.admin import OperatorReadOnly

from .models import CheckIn


@admin.register(CheckIn)
class CheckInAdmin(OperatorReadOnly):
    list_display = ("registration", "checked_at")
    readonly_fields = tuple(f.name for f in CheckIn._meta.fields)
