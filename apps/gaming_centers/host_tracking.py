"""Private host application status, bound to the verified account phone."""

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import HostApplication


class MyHostApplicationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Anonymous submission never grants a read capability. Only a signed-in account
        # with the same verified phone may read its applications; never trust an ID alone.
        records = HostApplication.objects.filter(phone=request.user.phone).order_by(
            "-submitted_at", "-id"
        )[:50]
        response = Response(
            {
                "items": [
                    {
                        "id": str(item.pk),
                        "venueName": item.venue_name,
                        "state": item.state,
                        "submittedAt": item.submitted_at.isoformat(),
                        "centerReady": item.provisioned_center_id is not None,
                    }
                    for item in records
                ]
            }
        )
        response["Cache-Control"] = "private, no-store"
        response["Vary"] = "Cookie"
        return response
