from django.db import transaction
from django.utils import timezone

from apps.gaming_centers.models import GamingCenter
from .models import PublicationCreditGrant, PublicationCreditUse


@transaction.atomic
def consume_credit(center_id, tournament):
    # All grant allocation, revocation and consumption serialize on the center.
    GamingCenter.objects.select_for_update().get(pk=center_id)
    previous = PublicationCreditUse.objects.filter(tournament=tournament).exists()
    if previous:
        return True
    now = timezone.now()
    grant = PublicationCreditGrant.objects.select_for_update().filter(
        center_id=center_id, revoked=False, remaining__gt=0,
        starts_at__lte=now, expires_at__gt=now,
    ).order_by("expires_at", "pk").first()
    if grant is None:
        return False
    grant.remaining -= 1
    grant.save(update_fields=["remaining"])
    PublicationCreditUse.objects.create(grant=grant, tournament=tournament)
    return True
