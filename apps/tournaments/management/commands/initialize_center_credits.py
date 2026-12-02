from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.gaming_centers.models import GamingCenter
from apps.tournaments.credit_admin_actions import next_month
from apps.tournaments.models import PublicationCreditGrant


class Command(BaseCommand):
    help = "Allocate the initial five monthly publication credits once per verified center."

    @transaction.atomic
    def handle(self, **options):
        operator = User.objects.filter(is_superuser=True, is_active=True).order_by("pk").first()
        if not operator:
            raise CommandError("An active website owner account is required")
        now = timezone.now()
        reason = "initial-center-publication-allowance-v1"
        created = 0
        for center in GamingCenter.objects.select_for_update().filter(verified=True, publication_state="published").order_by("pk"):
            if PublicationCreditGrant.objects.filter(center=center, reason=reason).exists():
                continue
            PublicationCreditGrant.objects.create(
                center=center, quantity=5, remaining=5, starts_at=now,
                expires_at=next_month(now.astimezone(ZoneInfo("Asia/Tehran"))),
                allocated_by=operator, reason=reason,
            )
            created += 1
        self.stdout.write(f"initial_credit_centers={created}")
