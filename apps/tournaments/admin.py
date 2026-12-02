from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.utils.html import format_html

from .models import FinanceReceipt, OrganizerPaymentSettings, Tournament
from .organizer_services import follow_up_prize, review_receipt


class OperatorReadOnly(admin.ModelAdmin):
    actions = None

    def has_module_permission(self, request):
        return bool(request.user.is_active and request.user.is_staff and request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Tournament)
class TournamentAdmin(OperatorReadOnly):
    list_display = (
        "title",
        "organizer_center",
        "capacity",
        "entry_fee",
        "commission_amount",
        "commission_state",
        "published",
        "lifecycle",
    )
    list_filter = ("commission_state", "published", "lifecycle")
    search_fields = ("title", "slug", "center_name")
    readonly_fields = tuple(f.name for f in Tournament._meta.fields)


class FinanceReviewForm(forms.ModelForm):
    decision = forms.ChoiceField(
        label="تصمیم بررسی رسید",
        required=False,
        choices=[("", "فقط مشاهده"), ("approved", "تأیید"), ("rejected", "رد")],
    )
    note = forms.CharField(
        label="دلیل تصمیم", required=False, min_length=10, max_length=2000, widget=forms.Textarea
    )
    followup = forms.CharField(
        label="پاسخ به اعتراض دریافت‌کننده جایزه",
        required=False,
        min_length=10,
        max_length=2000,
        widget=forms.Textarea,
    )

    class Meta:
        model = FinanceReceipt
        fields = []

    def clean(self):
        data = super().clean()
        if data.get("decision"):
            if self.instance.state != "review" or not data.get("note"):
                raise forms.ValidationError("رسید باید در انتظار بررسی و دارای دلیل تصمیم باشد.")
            if self.instance.submitted_by_id == getattr(self, "reviewer_id", None):
                raise forms.ValidationError("مدیر دیگری باید رسید ارسالی خودت را بررسی کند.")
        if data.get("followup") and self.instance.player_response != "disputed":
            raise forms.ValidationError("این رسید اعتراض ثبت‌شدهٔ دریافت‌کننده ندارد.")
        return data


@admin.register(FinanceReceipt)
class FinanceReceiptAdmin(OperatorReadOnly):
    form = FinanceReviewForm
    list_display = ("id", "tournament", "kind", "amount", "state", "player_response")
    list_filter = ("kind", "state", "player_response")
    search_fields = ("bank_reference", "tournament__title")
    readonly_fields = tuple(f.name for f in FinanceReceipt._meta.fields if f.name != "image_bytes")
    readonly_fields += ("protected_image",)
    fields = readonly_fields + ("decision", "note", "followup")

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)
        return type("RequestFinanceReviewForm", (base,), {"reviewer_id": request.user.pk})

    def get_queryset(self, request):
        return super().get_queryset(request).defer("image_bytes")

    @admin.display(description="مشاهدهٔ امن رسید")
    def protected_image(self, obj):
        return format_html('<a href="/api/v1/finance/receipts/{}/image/">مشاهده رسید</a>', obj.pk)

    def save_model(self, request, obj, form, change):
        if form.cleaned_data.get("decision"):
            review_receipt(
                request.user,
                obj.pk,
                decision=form.cleaned_data["decision"],
                note=form.cleaned_data["note"],
            )
        if form.cleaned_data.get("followup"):
            follow_up_prize(request.user, obj.pk, form.cleaned_data["followup"])

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError:
            self.message_user(
                request, "وضعیت رسید تغییر کرده است؛ صفحه را دوباره بررسی کن.", level=messages.ERROR
            )
            return HttpResponseRedirect(request.path)


@admin.register(OrganizerPaymentSettings)
class OrganizerPaymentSettingsAdmin(admin.ModelAdmin):
    fields = ("instructions", "enabled", "updated_at")
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return request.user.is_superuser and not OrganizerPaymentSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1
        super().save_model(request, obj, form, change)


from .models import PublicationCreditGrant, PublicationCreditUse


@admin.register(PublicationCreditGrant)
class PublicationCreditGrantAdmin(admin.ModelAdmin):
    list_display = ("center", "quantity", "remaining", "expires_at", "revoked")
    list_filter = ("revoked",)
    readonly_fields = ("remaining", "allocated_by", "created_at")

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (("center", "quantity", "starts_at") if obj else ())
    fields = ("center", "quantity", "starts_at", "expires_at", "reason", "remaining", "revoked", "allocated_by", "created_at")

    def has_module_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        from django.db import transaction
        from apps.gaming_centers.models import GamingCenter
        with transaction.atomic():
            GamingCenter.objects.select_for_update().get(pk=obj.center_id)
            if not change:
                obj.allocated_by = request.user
                obj.remaining = obj.quantity
            else:
                current = PublicationCreditGrant.objects.select_for_update().get(pk=obj.pk)
                obj.remaining = current.remaining
            obj.full_clean()
            super().save_model(request, obj, form, change)
