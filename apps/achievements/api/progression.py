from django.utils.cache import patch_vary_headers

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.progression import player_progression


class MyProgressionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        response = Response(
            player_progression(request.user.pk)
        )

        response["Cache-Control"] = "private, no-store"

        patch_vary_headers(
            response, ["Cookie", "Authorization"]
        )

        return response
