from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.moderation.admin_site import is_platform_operator
from apps.tournaments.organizer_services import validate_receipt_image

from .models import DisputeEvidence


class OperatorEvidenceView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, evidence_id):
        if not is_platform_operator(request.user):
            raise PermissionDenied("Platform operator required")
        record = get_object_or_404(DisputeEvidence, pk=evidence_id)
        from django.core.exceptions import ValidationError
        try:
            data = validate_receipt_image(SimpleUploadedFile(
                "evidence", bytes(record.quarantined_bytes), content_type=record.content_type,
            ))
        except ValidationError:
            return HttpResponse("Invalid evidence image", status=422, content_type="text/plain")
        response = HttpResponse(data, content_type="image/png")
        response["Cache-Control"] = "private, no-store"
        response["Content-Disposition"] = 'inline; filename="evidence.png"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response
