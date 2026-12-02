import calendar
from datetime import datetime
from zoneinfo import ZoneInfo

from django import forms
from django.contrib import admin
from django.contrib.admin.helpers import ActionForm
from django.db import transaction
from django.utils import timezone

from .models import PublicationCreditGrant


def next_month(value):
    year, month = value.year + (value.month == 12), value.month % 12 + 1
    return value.replace(year=year, month=month, day=min(value.day, calendar.monthrange(year, month)[1]))


@admin.action(description="افزودن ۵ اعتبار انتشار با اعتبار یک ماه به مراکز انتخاب‌شده")
def grant_five(modeladmin, request, queryset):
    if not (request.user.is_active and request.user.is_superuser):
        return
    now = timezone.now()
    expiry = next_month(now.astimezone(ZoneInfo("Asia/Tehran")))
    count = 0
    with transaction.atomic():
        for center in queryset.select_for_update().order_by("pk"):
            PublicationCreditGrant.objects.create(
                center=center, quantity=5, remaining=5, starts_at=now, expires_at=expiry,
                allocated_by=request.user, reason="تخصیص گروهی از مدیریت مراکز",
            )
            count += 1
    modeladmin.message_user(request, f"برای {count} مرکز، ۵ اعتبار اضافه شد.")


class CreditActionForm(ActionForm):
    credit_quantity = forms.IntegerField(label="تعداد اعتبار", min_value=1, max_value=10000, initial=5, required=False)
    credit_days = forms.IntegerField(label="مهلت مصرف (روز)", min_value=1, max_value=3660, initial=30, required=False)
    replace_credits = forms.BooleanField(label="جایگزینی اعتبارهای فعال قبلی", required=False)


@admin.action(description="تخصیص اعتبار دلخواه به مراکز انتخاب‌شده")
def grant_custom(modeladmin, request, queryset):
    if not (request.user.is_active and request.user.is_superuser):
        return
    form = CreditActionForm(request.POST)
    form.fields["action"].choices = [("grant_custom", "تخصیص اعتبار")]
    if not form.is_valid():
        modeladmin.message_user(request, "تعداد و مهلت مصرف را درست وارد کنید.", level="error")
        return
    quantity = form.cleaned_data.get("credit_quantity") or 5
    days = form.cleaned_data.get("credit_days") or 30
    from datetime import timedelta
    from apps.audit.services import record_audit
    import uuid
    now = timezone.now()
    count = 0
    with transaction.atomic():
        for center in queryset.select_for_update().order_by("pk"):
            if form.cleaned_data.get("replace_credits"):
                PublicationCreditGrant.objects.filter(center=center, revoked=False).update(revoked=True)
            grant = PublicationCreditGrant.objects.create(
                center=center, quantity=quantity, remaining=quantity,
                starts_at=now, expires_at=now + timedelta(days=days), allocated_by=request.user,
                reason="تخصیص دلخواه از مدیریت مراکز",
            )
            record_audit(source="organizer", action="credits_allocated", subject_type="center",
                         subject_id=str(center.pk), idempotency_key=uuid.uuid4().hex,
                         actor=request.user, details={"grant":str(grant.pk),"quantity":quantity,"days":days})
            count += 1
    modeladmin.message_user(request, f"اعتبار {count} مرکز تخصیص داده شد.")
