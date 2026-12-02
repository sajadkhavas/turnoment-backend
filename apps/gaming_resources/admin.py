from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.utils.html import format_html

from apps.moderation.admin_site import is_platform_operator

from .models import Equipment, GalleryImage, OpeningHour, PhotoSubmission, Station
from .photos import (
    OWNER_AVATAR_REVIEW_NOTE,
    image_url,
    is_own_operator_avatar,
    may_review_photo,
    review,
    revoke,
)

admin.site.register(Equipment)
admin.site.register(Station)
admin.site.register(OpeningHour)


@admin.register(GalleryImage)
class LegacyGalleryAdmin(admin.ModelAdmin):
    readonly_fields = ("center", "image_url", "position", "is_public")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class PhotoReviewForm(forms.ModelForm):
    decision = forms.ChoiceField(
        label="تصمیم بررسی",
        required=False,
        choices=[
            ("", "فقط مشاهده"),
            ("approved", "تأیید"),
            ("rejected", "رد"),
            ("withdrawn", "خروج از انتشار"),
        ],
    )
    note = forms.CharField(
        label="توضیح بررسی", required=False, min_length=10, max_length=1000, widget=forms.Textarea
    )

    class Meta:
        model = PhotoSubmission
        fields = []

    def clean(self):
        data = super().clean()
        if data.get("decision"):
            if not data.get("note") and is_own_operator_avatar(self.reviewer, self.instance):
                data["note"] = OWNER_AVATAR_REVIEW_NOTE
            if not data.get("note"):
                raise forms.ValidationError("توضیح تصمیم الزامی است.")
            revoking = data["decision"] == "withdrawn"
            if self.instance.state != ("approved" if revoking else "pending"):
                raise forms.ValidationError("وضعیت تصویر با این تصمیم سازگار نیست.")
            if not revoking and not may_review_photo(self.reviewer, self.instance):
                raise forms.ValidationError("مدیر دیگری باید تصویر ارسالی خودت را بررسی کند.")
        return data


@admin.register(PhotoSubmission)
class PhotoSubmissionAdmin(admin.ModelAdmin):
    form = PhotoReviewForm
    list_display = ("id", "purpose", "center", "state", "created_at")
    list_filter = ("state", "purpose")
    readonly_fields = (
        "id",
        "purpose",
        "center",
        "owner",
        "submitted_by",
        "state",
        "position",
        "width",
        "height",
        "byte_size",
        "created_at",
        "reviewed_by",
        "reviewed_at",
        "review_note",
        "preview",
    )
    fields = readonly_fields + ("decision", "note")
    actions = None

    @admin.display(description="پیش‌نمایش امن")
    def preview(self, obj):
        if obj.state in {"pending", "approved"}:
            return format_html(
                '<a href="{}" target="_blank" rel="noreferrer">مشاهده تصویر</a>', image_url(obj)
            )
        return "فایل این درخواست دیگر نگهداری نمی‌شود."

    def get_queryset(self, request):
        return super().get_queryset(request).defer("image_bytes")

    def has_module_permission(self, request):
        return is_platform_operator(request.user)

    def has_view_permission(self, request, obj=None):
        return is_platform_operator(request.user)

    def has_change_permission(self, request, obj=None):
        return is_platform_operator(request.user)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)
        return type("RequestPhotoReviewForm", (base,), {"reviewer": request.user})

    def save_model(self, request, obj, form, change):
        if form.cleaned_data.get("decision") == "withdrawn":
            revoke(request.user, obj.pk, form.cleaned_data["note"])
        elif form.cleaned_data.get("decision"):
            review(request.user, obj.pk, form.cleaned_data["decision"], form.cleaned_data["note"])

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError:
            self.message_user(
                request,
                "وضعیت تصویر تغییر کرده است؛ صفحه را دوباره بررسی کن.",
                level=messages.ERROR,
            )
            return HttpResponseRedirect(request.path)
