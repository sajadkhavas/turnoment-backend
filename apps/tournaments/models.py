import uuid

from django.db import models
from django.db.models import F, Q


class Tournament(models.Model):
    class Lifecycle(models.TextChoices):
        OPEN = "registration_open", "Registration open"
        FILLING = "filling", "Filling"
        CLOSED = "registration_closed", "Registration closed"
        UPCOMING = "upcoming", "Upcoming"
        CHECK_IN = "check_in", "Check-in"
        LIVE = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Mode(models.TextChoices):
        SOLO = "solo", "Solo"
        TEAM = "team", "Team"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organizer_center = models.ForeignKey(
        "gaming_centers.GamingCenter",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="organized_tournaments",
    )
    published = models.BooleanField(default=True)
    commission_amount = models.PositiveBigIntegerField(default=0)
    commission_state = models.CharField(
        max_length=12,
        default="legacy",
        choices=[
            ("legacy", "Legacy"),
            ("unpaid", "Unpaid"),
            ("review", "Review"),
            ("paid", "Paid"),
            ("rejected", "Rejected"),
        ],
    )
    organizer_archived = models.BooleanField(default=False)
    prize_plan = models.JSONField(default=list, blank=True)
    organizer_terms = models.TextField(blank=True)
    slug = models.SlugField(max_length=128, unique=True)
    title = models.CharField(max_length=240)
    description = models.TextField()
    hero_image = models.URLField(blank=True)
    game_key = models.CharField(max_length=128, db_index=True)
    game_slug = models.SlugField(max_length=128)
    game_name = models.CharField(max_length=240)
    game_platform = models.CharField(max_length=80, default="PC")
    game_image = models.URLField(blank=True)
    center_key = models.CharField(max_length=128, db_index=True)
    center_name = models.CharField(max_length=240)
    center_city = models.CharField(max_length=128)
    center_district = models.CharField(max_length=128)
    center_verified = models.BooleanField(default=False)
    center_meta = models.JSONField(default=dict, blank=True)
    starts_at = models.DateTimeField(db_index=True)
    registration_closes_at = models.DateTimeField(null=True, blank=True)
    check_in_opens_at = models.DateTimeField(null=True, blank=True)
    display_date = models.CharField(max_length=120)
    display_time = models.CharField(max_length=120)
    lifecycle = models.CharField(
        max_length=24, choices=Lifecycle.choices, default=Lifecycle.UPCOMING
    )
    capacity = models.PositiveIntegerField()
    registered_count = models.PositiveIntegerField(default=0)
    mode = models.CharField(max_length=8, choices=Mode.choices, default=Mode.SOLO)
    team_size = models.PositiveSmallIntegerField(default=1)
    format_key = models.CharField(max_length=96, blank=True)
    format_label = models.CharField(max_length=100, default="1v1")
    bracket_format_label = models.CharField(max_length=100, default="Single elimination")
    ruleset_key = models.CharField(max_length=128, default="standard")
    rules_version = models.CharField(max_length=60, default="1")
    rules = models.JSONField(default=list, blank=True)
    detail_version = models.CharField(max_length=100, default="1")
    entry_fee = models.PositiveBigIntegerField(default=0)
    fixed_prize = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(capacity__gt=0), name="b05_capacity_positive"),
            models.CheckConstraint(
                condition=Q(registered_count__lte=F("capacity")), name="b05_capacity_bound"
            ),
        ]
        ordering = ["starts_at", "id"]

    @property
    def finance_pending(self):
        return self.entry_fee > 0 and self.commission_state != "paid"


class FinanceReceipt(models.Model):
    class Kind(models.TextChoices):
        COMMISSION = "commission", "Platform commission"
        PRIZE = "prize", "Player prize"

    class State(models.TextChoices):
        REVIEW = "review", "Awaiting review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tournament = models.ForeignKey(Tournament, on_delete=models.PROTECT, related_name="receipts")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    place = models.PositiveSmallIntegerField(null=True, blank=True)
    recipient = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="prize_receipts",
    )
    amount = models.PositiveBigIntegerField()
    bank_reference = models.CharField(max_length=100, unique=True)
    paid_at = models.DateTimeField()
    file_name = models.CharField(max_length=160)
    content_type = models.CharField(max_length=40)
    image_bytes = models.BinaryField()
    sha256 = models.CharField(max_length=64, unique=True)
    state = models.CharField(max_length=12, choices=State.choices, default=State.REVIEW)
    submitted_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="submitted_finance_receipts",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reviewed_finance_receipts",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    player_response = models.CharField(
        max_length=12,
        blank=True,
        choices=[
            ("", "Awaiting player"),
            ("received", "Received"),
            ("disputed", "Disputed"),
        ],
    )
    player_note = models.CharField(max_length=1000, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    followup_note = models.CharField(max_length=2000, blank=True)
    followup_at = models.DateTimeField(null=True, blank=True)
    followup_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="finance_followups",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="finance_amount_positive"),
            models.CheckConstraint(
                condition=(
                    Q(kind="commission", recipient__isnull=True, place__isnull=True)
                    | Q(kind="prize", recipient__isnull=False, place__gte=1, place__lte=3)
                ),
                name="finance_recipient_shape",
            ),
            models.UniqueConstraint(
                fields=["tournament", "kind"],
                condition=Q(kind="commission") & ~Q(state="rejected"),
                name="finance_one_active_commission",
            ),
            models.UniqueConstraint(
                fields=["tournament", "place"],
                condition=Q(kind="prize") & ~Q(state="rejected"),
                name="finance_one_active_prize_place",
            ),
            models.UniqueConstraint(
                fields=["tournament", "recipient"],
                condition=Q(kind="prize") & ~Q(state="rejected"),
                name="finance_one_active_prize_recipient",
            ),
        ]
        ordering = ["-submitted_at"]


class OrganizerPaymentSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    instructions = models.TextField(max_length=4000)
    enabled = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Organizer payment destination"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="organizer_payment_singleton"),
        ]


class PublicationCreditGrant(models.Model):
    center = models.ForeignKey("gaming_centers.GamingCenter", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=5)
    remaining = models.PositiveIntegerField(default=5)
    starts_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    revoked = models.BooleanField(default=False)
    reason = models.CharField(max_length=500)
    allocated_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(remaining__lte=F("quantity")), name="credit_remaining_bound"),
            models.CheckConstraint(condition=Q(expires_at__gt=F("starts_at")), name="credit_valid_period"),
        ]


class PublicationCreditUse(models.Model):
    grant = models.ForeignKey(PublicationCreditGrant, on_delete=models.PROTECT)
    tournament = models.OneToOneField(Tournament, on_delete=models.PROTECT)
    used_at = models.DateTimeField(auto_now_add=True)
