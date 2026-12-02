from django.utils.cache import patch_vary_headers

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.competitive_form import competitive_form


class MyCompetitiveFormView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        response = Response(
            competitive_form(request.user.pk)
        )

        response["Cache-Control"] = "private, no-store"

        patch_vary_headers(
            response, ["Cookie", "Authorization"]
        )

        return response
