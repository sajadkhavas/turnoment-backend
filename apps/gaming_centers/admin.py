from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import transaction

from apps.audit.services import record_audit

from .models import CenterMembership, City, GamingCenter, HostApplication, HostRateBucket


@admin.register(GamingCenter)
class GamingCenterAdmin(admin.ModelAdmin):
    from apps.tournaments.credit_admin_actions import grant_five, grant_custom, CreditActionForm
    actions = [grant_five, grant_custom]
    action_form = CreditActionForm
    readonly_fields = ("cover_image",)
    list_display = ("name", "city", "publication_state", "verified")
    list_filter = ("publication_state", "verified")
    search_fields = ("name", "public_id")


class HostReviewForm(forms.ModelForm):
    target_center = forms.ModelChoiceField(
        label="مرکز تأییدشده",
        queryset=GamingCenter.objects.filter(verified=True, publication_state="published"),
        required=False,
    )
    owner_account = forms.ModelChoiceField(
        label="حساب مالک مطابق شماره درخواست",
        queryset=get_user_model().objects.none(),
        required=False,
    )

    class Meta:
        model = HostApplication
        fields = ["state"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["owner_account"].queryset = get_user_model().objects.filter(
                phone=self.instance.phone, is_active=True
            )

    def clean(self):
        data = super().clean()
        if self.instance.provisioned_center_id:
            if data.get("state") != HostApplication.State.APPROVED:
                raise forms.ValidationError(
                    "درخواست متصل‌شده را با تغییر وضعیت لغو نکن؛ دسترسی مرکز را جدا بررسی کن."
                )
            return data
        if data.get("state") == HostApplication.State.APPROVED:
            if not data.get("target_center") or not data.get("owner_account"):
                raise forms.ValidationError(
                    "مرکز تأییدشده و حساب مالک مطابق شماره درخواست را انتخاب کن."
                )
            center = data["target_center"]
            if (
                center.memberships.filter(role="owner", is_active=True)
                .exclude(user=data["owner_account"])
                .exists()
            ):
                raise forms.ValidationError(
                    "این مرکز مالک فعال دیگری دارد؛ ابتدا مالکیت را بررسی کن."
                )
        return data


@admin.register(HostApplication)
class HostApplicationAdmin(admin.ModelAdmin):
    form = HostReviewForm

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        current = HostApplication.objects.select_for_update().get(pk=obj.pk)
        if current.provisioned_center_id:
            from django.core.exceptions import ValidationError
            if obj.state != HostApplication.State.APPROVED:
                raise ValidationError("Provisioned application cannot be reverted")
            obj.provisioned_center_id = current.provisioned_center_id
        if obj.state == HostApplication.State.APPROVED and not current.provisioned_center_id:
            center = GamingCenter.objects.select_for_update().get(
                pk=form.cleaned_data["target_center"].pk
            )
            owner = form.cleaned_data["owner_account"]
            if center.memberships.filter(role="owner", is_active=True).exclude(user=owner).exists():
                from django.core.exceptions import ValidationError

                raise ValidationError("Center ownership changed; review again")
            CenterMembership.objects.update_or_create(
                center=center, user=owner, defaults={"role": "owner", "is_active": True}
            )
            from apps.tournaments.models import PublicationCreditGrant
            from apps.tournaments.credit_admin_actions import next_month
            from django.utils import timezone
            from zoneinfo import ZoneInfo
            reason = "initial-center-publication-allowance-v1"
            if not PublicationCreditGrant.objects.filter(center=center, reason=reason).exists():
                now = timezone.now()
                PublicationCreditGrant.objects.create(
                    center=center, quantity=5, remaining=5, starts_at=now,
                    expires_at=next_month(now.astimezone(ZoneInfo("Asia/Tehran"))),
                    allocated_by=request.user, reason=reason,
                )
            obj.provisioned_center = center
            record_audit(
                source="organizer",
                action="host_provisioned",
                subject_type="center",
                subject_id=str(center.pk),
                idempotency_key=str(obj.pk),
                actor=request.user,
                details={"application_id": str(obj.pk)},
            )
        super().save_model(request, obj, form, change)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    list_display = ("id", "venue_name", "city", "state", "submitted_at")
    readonly_fields = (
        "venue_name",
        "manager_name",
        "phone",
        "city",
        "area",
        "station_count",
        "provisioned_center",
        "games",
        "description",
        "submitted_at",
        "client_key",
        "fingerprint",
        "bucket_start",
    )
    list_filter = ("state",)


admin.site.register(City)
admin.site.register(CenterMembership)
admin.site.register(HostRateBucket)
