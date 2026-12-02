"""Platform-only dispute commands; domain services remain the mutation authority."""

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.utils.html import format_html

from apps.moderation.admin_site import is_platform_operator

from .models import Dispute, DisputeEvidence
from .services import resolve_dispute, start_review


class DisputeCommandForm(forms.ModelForm):
    operation = forms.ChoiceField(
        label="اقدام ادمین",
        choices=[
            ("", "انتخاب اقدام"),
            ("review", "شروع بررسی پرونده"),
            ("rejected", "رد اعتراض و نهایی‌کردن امتیاز ثبت‌شده"),
            ("voided", "لغو بازی بدون ثبت رویداد امتیازدهی"),
        ],
        help_text="اصلاح امتیاز از این فرم پشتیبانی نمی‌شود. تصمیم نهایی قابل بازگشت نیست.",
    )
    operator_note = forms.CharField(
        label="شرح تصمیم ادمین", required=False,
        widget=forms.Textarea(attrs={"rows": 4}), max_length=1000,
    )

    class Meta:
        model = Dispute
        fields = []

    def clean(self):
        data = super().clean()
        if self.instance.status == Dispute.Status.RESOLVED:
            raise ValidationError("این پرونده قبلاً تعیین تکلیف شده است.")
        operation = data.get("operation")
        if operation in {"rejected", "voided"}:
            if self.instance.status != Dispute.Status.REVIEW:
                self.add_error("operation", "ابتدا شروع بررسی پرونده را ثبت کن.")
            if len(data.get("operator_note", "").strip()) < 10:
                self.add_error("operator_note", "شرح تصمیم باید حداقل ۱۰ نویسه باشد.")
        return data


class EvidenceInline(admin.TabularInline):
    @admin.display(description="مدرک")
    def protected_image(self, obj):
        return format_html(
            '<a href="/api/v1/operator/dispute-evidence/{}/image/">مشاهده مدرک</a>', obj.pk,
        )

    model = DisputeEvidence
    fields = ("file_name", "content_type", "size_bytes", "uploaded_at", "protected_image")
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return is_platform_operator(request.user)

    def get_queryset(self, request):
        return super().get_queryset(request).defer("quarantined_bytes")


@admin.register(Dispute)
class DisputeAdmin(admin.ModelAdmin):
    form = DisputeCommandForm
    list_display = ("id", "match", "status", "reason", "created_at", "decision")
    list_filter = ("status", "reason", "decision")
    search_fields = ("id", "match__id")
    readonly_fields = tuple(field.name for field in Dispute._meta.fields)
    fields = readonly_fields + ("operation", "operator_note")
    inlines = [EvidenceInline]
    actions = None

    def has_module_permission(self, request):
        return is_platform_operator(request.user)

    def has_view_permission(self, request, obj=None):
        return is_platform_operator(request.user)

    def has_change_permission(self, request, obj=None):
        return is_platform_operator(request.user) and (
            obj is None or obj.status != Dispute.Status.RESOLVED
        )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        operation = form.cleaned_data["operation"]
        if operation == "review":
            start_review(obj.pk, request.user)
        else:
            resolve_dispute(
                obj.pk, request.user, decision=operation,
                summary=form.cleaned_data["operator_note"].strip(),
            )
        # Never call ModelAdmin.save_model: readonly projections must not bypass services.
        obj.refresh_from_db()

    def construct_change_message(self, request, form, formsets, add=False):
        return (
            f"Dispute command={form.cleaned_data['operation']}; "
            f"status={form.instance.status}; "
            f"note={form.cleaned_data.get('operator_note', '').strip()}"
        )

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError:
            # Service rejects concurrent/conflicting decisions; show a controlled error.
            self.message_user(
                request, "وضعیت پرونده تغییر کرده است؛ صفحه را بررسی و دوباره اقدام کن.",
                level=messages.ERROR,
            )
            return redirect(request.path)
