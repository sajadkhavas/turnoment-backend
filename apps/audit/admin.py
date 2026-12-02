from django.contrib import admin

from apps.tournaments.admin import OperatorReadOnly

from .models import AuditRecord, DomainEvent


@admin.register(AuditRecord)
class AuditRecordAdmin(OperatorReadOnly):
    list_display = ("id", "source", "action", "subject_type", "subject_id", "created_at")
    search_fields = ("subject_id", "action", "source")
    readonly_fields = tuple(f.name for f in AuditRecord._meta.fields)


@admin.register(DomainEvent)
class DomainEventAdmin(OperatorReadOnly):
    list_display = ("id", "source", "event_type", "subject_id", "occurred_at")
    readonly_fields = tuple(f.name for f in DomainEvent._meta.fields)
