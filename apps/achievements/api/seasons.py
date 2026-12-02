from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.rankings.season_engine import season_overview


class PublicSeasonsView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):

        response = Response(season_overview())
        response["Cache-Control"] = "no-store"

        return response
