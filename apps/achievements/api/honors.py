from django.utils.cache import patch_vary_headers

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.achievements.honors import player_honors


class MyHonorsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        response = Response(player_honors(request.user))

        response["Cache-Control"] = "private, no-store"
        patch_vary_headers(response, ["Cookie", "Authorization"])

        return response
