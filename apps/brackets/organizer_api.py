from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from apps.tournaments.models import Tournament
from apps.tournaments.organizer_api import PrivateView, StrictSerializer
from apps.tournaments.organizer_services import center_access

from .models import BracketMatch
from .organizer import change_match, next_round, seed, standings


def bracket_data(t):
    rounds = []
    for r in t.bracket_rounds.order_by("number"):
        entries = []
        for e in r.matches.select_related(
            "side_a__user__player_profile", "side_b__user__player_profile", "official_match", "station", "referee__player_profile"
        ):

            def label(reg):
                if reg is None:
                    return None
                from apps.teams.projections import player_label

                return {
                    "registrationId": str(reg.pk),
                    "name": reg.team_name or player_label(reg.user),
                }

            m = e.official_match
            entries.append(
                {
                    "id": str(e.pk),
                    "placement": e.placement,
                    "stationId": str(e.station_id) if e.station_id else None,
                    "stationCode": e.station.code if e.station_id else None,
                    "refereeId": str(e.referee_id) if e.referee_id else None,
                    "refereeName": (getattr(getattr(e.referee,"player_profile",None),"gamer_tag","") or "همکار مرکز") if e.referee_id else None,
                    "paused": e.paused,
                    "sideA": label(e.side_a),
                    "sideB": label(e.side_b),
                    "state": e.state,
                    "scoreA": e.score_a,
                    "scoreB": e.score_b,
                    "winnerRegistrationId": str(e.winner_id) if e.winner_id else None,
                    "matchId": str(m.pk) if m else None,
                    "matchState": m.state if m else None,
                    "revision": str(m.revision) if m else None,
                    "minScore": m.min_score if m else 0,
                    "maxScore": m.max_score if m else 999,
                }
            )
        rounds.append({"number": r.number, "title": r.title, "matches": entries})
    return {"rounds": rounds, "standings": standings(t)}


class BracketView(PrivateView):
    def get(self, request, tournament_id):
        t = get_object_or_404(Tournament, pk=tournament_id)
        center_access(request.user, t.organizer_center_id)
        return Response(bracket_data(t))

    def post(self, request, tournament_id):
        t = get_object_or_404(Tournament, pk=tournament_id)
        center_access(request.user, t.organizer_center_id, write=True)

        class Command(StrictSerializer):
            command = serializers.ChoiceField(choices=["seed", "next"])
            registrationIds = serializers.ListField(
                child=serializers.UUIDField(), required=False, min_length=2, max_length=10000
            )

        s = Command(data=request.data)
        s.is_valid(raise_exception=True)
        if s.validated_data["command"] == "seed":
            seed(
                request.user, t.pk, [str(pk) for pk in s.validated_data.get("registrationIds", [])]
            )
        else:
            next_round(request.user, t.pk)
        return Response(bracket_data(t))


class BracketMatchView(PrivateView):
    def post(self, request, entry_id):
        get_object_or_404(BracketMatch, pk=entry_id)

        class Command(StrictSerializer):
            command = serializers.ChoiceField(choices=["start", "finish", "replay", "pause", "resume"])
            revision = serializers.CharField(max_length=20)

        s = Command(data=request.data)
        s.is_valid(raise_exception=True)
        e = change_match(request.user, entry_id, **s.validated_data)
        return Response({"id": str(e.pk), "state": e.state})


class BracketAssignmentView(PrivateView):
    def post(self, request, entry_id):
        from .organizer import assign_match
        get_object_or_404(BracketMatch, pk=entry_id)
        class Assignment(StrictSerializer):
            revision = serializers.CharField(max_length=20)
            stationId = serializers.UUIDField(allow_null=True)
            refereeId = serializers.UUIDField(allow_null=True)
        serializer = Assignment(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        item = assign_match(request.user, entry_id, values["revision"], values["stationId"], values["refereeId"])
        return Response({"id":str(item.pk)})
