from django.db.models import Sum
from django.utils import timezone
from .models import PublicationCreditGrant
from .organizer_api import PrivateView
from .organizer_services import center_access
from rest_framework.response import Response


class CenterCreditView(PrivateView):
    def get(self, request, center_id):
        center_access(request.user, center_id)
        now = timezone.now()
        grants = PublicationCreditGrant.objects.filter(center_id=center_id).order_by("-created_at")
        available = grants.filter(revoked=False, starts_at__lte=now, expires_at__gt=now).aggregate(total=Sum("remaining"))["total"] or 0
        return Response({"available": available, "serverTime": now.isoformat(), "items": [{
            "id": g.pk, "quantity": g.quantity, "remaining": g.remaining,
            "startsAt": g.starts_at.isoformat(), "expiresAt": g.expires_at.isoformat(),
            "revoked": g.revoked, "reason": g.reason,
        } for g in grants[:100]]})
