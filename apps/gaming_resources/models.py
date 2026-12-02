import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from apps.gaming_centers.models import GamingCenter


class Equipment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    center = models.ForeignKey(GamingCenter, on_delete=models.CASCADE, related_name="equipment")
    label = models.CharField(max_length=240)
    is_public = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("label"), "center", name="equip_center_label_ci")
        ]
        ordering = ["label", "id"]


class Station(models.Model):
    class State(models.TextChoices):
        ACTIVE = "active", "Active"
        MAINTENANCE = "maintenance", "Maintenance"
        DISABLED = "disabled", "Disabled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    center = models.ForeignKey(GamingCenter, on_delete=models.CASCADE, related_name="stations")
    equipment = models.ForeignKey(
        Equipment, on_delete=models.PROTECT, related_name="stations"
    )
    code = models.CharField(max_length=40)
    state = models.CharField(max_length=12, choices=State.choices, default=State.ACTIVE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["center", "code"], name="station_center_code_unique")
        ]

    def clean(self):
        if self.equipment_id and self.center_id and self.equipment.center_id != self.center_id:
            raise ValidationError("Station equipment belongs to a different center.")


class OpeningHour(models.Model):
    center = models.ForeignKey(GamingCenter, on_delete=models.CASCADE, related_name="hours")
    weekday = models.PositiveSmallIntegerField()
    opens = models.TimeField()
    closes = models.TimeField()
    is_public = models.BooleanField(default=True)

    class Meta:
        ordering = ["weekday"]
        constraints = [
            models.UniqueConstraint(fields=["center", "weekday"], name="center_unique_weekday"),
            models.CheckConstraint(
                condition=Q(weekday__lte=6), name="center_weekday_range"
            ),
            models.CheckConstraint(
                condition=Q(closes__gt=F("opens")), name="center_hours_order"
            ),
        ]


class GalleryImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    center = models.ForeignKey(GamingCenter, on_delete=models.CASCADE, related_name="gallery")
    image_url = models.URLField(max_length=2048)
    position = models.PositiveSmallIntegerField()
    is_public = models.BooleanField(default=True)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["center", "image_url"],
                name="center_gallery_url_unique"),
            models.UniqueConstraint(fields=["center", "position"],
                name="center_gallery_pos_unique"),
            models.CheckConstraint(condition=Q(position__lte=7), name="center_gallery_pos_range"),
        ]


class PhotoSubmission(models.Model):
    """Sanitized images, private until explicit platform review."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purpose = models.CharField(
        max_length=12,
        choices=[
            ("cover", "تصویر اصلی مرکز"),
            ("gallery", "گالری مرکز"),
            ("avatar", "عکس بازیکن"),
        ],
    )
    center = models.ForeignKey(
        GamingCenter,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="photo_submissions",
    )
    owner = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="avatar_submissions",
    )
    submitted_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="photo_submissions"
    )
    state = models.CharField(
        max_length=12,
        default="pending",
        choices=[
            ("pending", "در انتظار بررسی"),
            ("approved", "تأییدشده"),
            ("rejected", "ردشده"),
            ("withdrawn", "حذف‌شده"),
            ("superseded", "جایگزین‌شده"),
        ],
    )
    position = models.PositiveSmallIntegerField(default=0)
    image_bytes = models.BinaryField()
    sha256 = models.CharField(max_length=64)
    width = models.PositiveSmallIntegerField()
    height = models.PositiveSmallIntegerField()
    byte_size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reviewed_photos",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=1000, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "تصویر ارسالی"
        verbose_name_plural = "بررسی تصاویر"
        indexes = [models.Index(fields=["state", "-created_at"], name="photo_review_queue_idx")]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(purpose="avatar", center__isnull=True, owner__isnull=False)
                    | Q(purpose__in=["cover", "gallery"], center__isnull=False, owner__isnull=True)
                ),
                name="photo_target_shape",
            ),
            models.CheckConstraint(condition=Q(position__lte=7), name="photo_slot_range"),
            models.CheckConstraint(
                condition=Q(
                    state__in=["pending", "approved", "rejected", "withdrawn", "superseded"]
                ),
                name="photo_state_allowed",
            ),
            models.UniqueConstraint(
                fields=["center", "purpose", "position"],
                condition=Q(state="pending"),
                name="photo_pending_center_slot",
            ),
            models.UniqueConstraint(
                fields=["center", "purpose", "position"],
                condition=Q(state="approved"),
                name="photo_approved_center_slot",
            ),
            models.UniqueConstraint(
                fields=["owner"],
                condition=Q(state="pending", purpose="avatar"),
                name="photo_pending_avatar",
            ),
            models.UniqueConstraint(
                fields=["owner"],
                condition=Q(state="approved", purpose="avatar"),
                name="photo_approved_avatar",
            ),
        ]
