from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from apps.brackets.models import BracketMatch
from apps.matches.models import Match
from apps.registrations.models import Registration
from .models import FinanceReceipt, Tournament
from .organizer_api import PrivateView
from .organizer_services import center_access


class CenterOverviewView(PrivateView):
    def get(self, request, center_id):
        center_access(request.user, center_id)
        now = timezone.now()
        since = serializers.DateTimeField().run_validation(request.query_params.get("since", (now-timedelta(days=30)).isoformat()))
        if not now-timedelta(days=32) <= since <= now:
            raise serializers.ValidationError({"since": "Select a current monthly reporting period."})
        events = Tournament.objects.filter(organizer_center_id=center_id)
        active = events.filter(published=True).exclude(lifecycle__in=["completed", "cancelled"])
        registrations = Registration.objects.filter(tournament__organizer_center_id=center_id, status="confirmed")
        awaiting = BracketMatch.objects.filter(
            round__tournament__organizer_center_id=center_id,
            official_match__state__in=[Match.State.AWAITING_RESULT, Match.State.AWAITING_CONFIRMATION],
        ).exclude(round__tournament__lifecycle__in=["completed", "cancelled"])
        missing = registrations.filter(
            tournament__published=True,
            tournament__lifecycle__in=["check_in", "in_progress"], checkin__isnull=True,
        ).count()
        return Response({
            "activeEvents": active.count(),
            "liveEvents": active.filter(lifecycle="in_progress").count(),
            "monthlyRegistrations": registrations.filter(created_at__gte=since).count(),
            "pendingResults": awaiting.count(),
            "missingCheckIns": missing,
            "pendingReceipts": FinanceReceipt.objects.filter(tournament__organizer_center_id=center_id, state="review").count(),
            "since": since.isoformat(), "asOf": now.isoformat(),
        })


class CenterPerformanceView(PrivateView):
    def get(self, request, center_id):
        from zoneinfo import ZoneInfo
        from django.db.models import Count
        from django.db.models.functions import TruncDate
        center_access(request.user, center_id)
        now = timezone.now()
        since = serializers.DateTimeField().run_validation(request.query_params.get("since", (now-timedelta(days=30)).isoformat()))
        if not now-timedelta(days=32) <= since <= now:
            raise serializers.ValidationError({"since":"Select a current reporting period."})
        base = Registration.objects.filter(tournament__organizer_center_id=center_id, status="confirmed").exclude(tournament__lifecycle="cancelled")
        current = base.filter(created_at__gte=since, created_at__lte=now)
        solo = current.filter(tournament__mode="solo")
        users = solo.values("user_id").distinct().count()
        previous = base.filter(created_at__lt=since, tournament__mode="solo").values("user_id")
        returning = solo.filter(user_id__in=previous).values("user_id").distinct().count()
        registrations = current.count()
        checked = current.filter(checkin__isnull=False).count()
        zone = ZoneInfo("Asia/Tehran")
        daily = {str(item["day"]):item["count"] for item in current.annotate(day=TruncDate("created_at",tzinfo=zone)).values("day").annotate(count=Count("pk"))}
        day = since.astimezone(zone).date()
        values=[]
        while day <= now.astimezone(zone).date():
            values.append({"date":str(day),"count":daily.get(str(day),0)})
            day += timedelta(days=1)
        return Response({
            "completedEvents":Tournament.objects.filter(organizer_center_id=center_id,lifecycle="completed",starts_at__gte=since,starts_at__lte=now).count(),
            "uniqueSoloPlayers":users,
            "attendanceRate":round(checked/registrations*100) if registrations else None,
            "returningSoloRate":round(returning/users*100) if users else None,
            "registrations":registrations,"daily":values,
        })
