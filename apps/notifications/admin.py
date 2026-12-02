from django.contrib import admin

from .models import Notification, NotificationDelivery


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "recipient", "kind", "title", "occurred_at", "read_at")
    search_fields = ("event_key", "title", "recipient__phone")
    list_filter = ("kind", "read_at")
    readonly_fields = tuple(field.name for field in Notification._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(NotificationDelivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ("id", "channel", "state", "attempts", "next_attempt_at", "last_error")
    list_filter = ("state", "channel")
    readonly_fields = tuple(field.name for field in NotificationDelivery._meta.fields)
    actions = ["retry_failed"]

    def has_module_permission(self, request):
        from apps.moderation.admin_site import is_platform_operator

        return is_platform_operator(request.user)

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="تلاش مجدد برای ارسال‌های شکست‌خورده")
    def retry_failed(self, request, queryset):
        import uuid

        from django.core.exceptions import PermissionDenied
        from django.db import transaction
        from django.utils import timezone

        from apps.audit.services import record_audit

        if not self.has_module_permission(request):
            raise PermissionDenied
        count = 0
        with transaction.atomic():
            for item in queryset.select_for_update().filter(state="failed"):
                item.state = "retry"
                item.attempts = 0
                item.last_error = ""
                item.next_attempt_at = timezone.now()
                item.save(update_fields=["state", "attempts", "last_error", "next_attempt_at"])
                record_audit(
                    source="notifications", action="delivery_retry_requested",
                    subject_type="delivery", subject_id=str(item.pk),
                    idempotency_key=uuid.uuid4().hex, actor=request.user,
                    details={"channel": item.channel},
                )
                count += 1
        self.message_user(
            request, f"{count} ارسال در صف قرار گرفت؛ worker باید فعال باشد."
        )
