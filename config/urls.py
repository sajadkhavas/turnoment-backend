from django.contrib import admin
from django.urls import include, path

from apps.brackets.organizer_api import BracketMatchView, BracketView, BracketAssignmentView
from apps.disputes.api import DisputeView, EvidenceView
from apps.disputes.operator_api import OperatorEvidenceView
from apps.matches.api import MyMatchesView
from apps.matches.lifecycle_api import ChallengeMatchLifecycleView
from apps.rankings.api import PublicCompetitiveProfileView, PublicRankingView
from apps.results.api import ConfirmView, ResultView, VenueResultsView, VenueResultWriteView
from apps.rivalries.api import MyRivalriesView
from apps.system.api.views import LiveView, ReadyView

from apps.rankings.api import PublicPlayerSearchView

from apps.tournaments.overview_api import CenterOverviewView, CenterPerformanceView
from apps.tournaments.credit_api import CenterCreditView

urlpatterns = [
    path("api/v1/center-admin/bracket-matches/<uuid:entry_id>/assignment/", BracketAssignmentView.as_view()),
    path("api/v1/center-admin/centers/<uuid:center_id>/performance/", CenterPerformanceView.as_view()),
    path("api/v1/center-admin/centers/<uuid:center_id>/overview/", CenterOverviewView.as_view()),
    path("api/v1/center-admin/centers/<uuid:center_id>/credits/", CenterCreditView.as_view()),
    path("api/v1/players/search/", PublicPlayerSearchView.as_view(), name="public-player-search"),
    path("api/v1/", include("apps.gaming_resources.photo_urls")),
    path("api/v1/center-admin/tournaments/<uuid:tournament_id>/bracket/", BracketView.as_view()),
    path("api/v1/center-admin/bracket-matches/<uuid:entry_id>/", BracketMatchView.as_view()),
    path("admin/", admin.site.urls),
    path("api/v1/operator/dispute-evidence/<uuid:evidence_id>/image/",
         OperatorEvidenceView.as_view()),
    path("health/live/", LiveView.as_view(), name="live"),
    path("health/ready/", ReadyView.as_view(), name="ready"),
    path("api/v1/system/", include("apps.system.api.urls", namespace="system")),
    path("api/v1/", include("apps.accounts.api.urls", namespace="accounts")),
    path("api/v1/", include("apps.games.api.urls", namespace="games")),
    path("api/v1/", include("apps.rulesets.api.urls", namespace="rulesets")),
    path("api/v1/", include("apps.gaming_centers.api.urls", namespace="gaming_centers")),
    path("api/v1/", include("apps.tournaments.organizer_urls")),
    path("api/v1/", include("apps.tournaments.api.urls", namespace="tournaments")),
    path("api/v1/", include("apps.teams.api.urls", namespace="teams")),
    path("api/v1/", include("apps.achievements.api.urls", namespace="achievements")),
    path("api/v1/", include("apps.challenges.urls", namespace="challenges")),
    path("api/v1/", include("apps.notifications.api.urls", namespace="notifications")),
    path("api/v1/", include("apps.moderation.api.urls", namespace="moderation")),
    path("api/v1/rankings/", PublicRankingView.as_view(), name="public-ranking"),
    path("api/v1/me/rivalries/", MyRivalriesView.as_view(), name="my-rivalries"),
    path(
        "api/v1/players/<str:username>/public-profile/",
        PublicCompetitiveProfileView.as_view(), name="public-competitive-profile",
    ),
    path("api/v1/me/matches/", MyMatchesView.as_view()),
    path("api/v1/matches/<uuid:match_id>/lifecycle/", ChallengeMatchLifecycleView.as_view()),
    path("api/v1/me/venue-results/", VenueResultsView.as_view()),
    path("api/v1/venue-results/<slug:center_key>/<uuid:match_id>/", VenueResultWriteView.as_view()),
    path("api/v1/matches/<uuid:match_id>/result/", ResultView.as_view()),
    path("api/v1/matches/<uuid:match_id>/result/confirm/", ConfirmView.as_view()),
    path("api/v1/matches/<uuid:match_id>/dispute/", DisputeView.as_view()),
    path(
        "api/v1/matches/<uuid:match_id>/dispute/<uuid:dispute_id>/evidence/",
        EvidenceView.as_view(),
    ),
]


from django.urls import path as _elo_path
from apps.rankings.api import PublicEloHistoryView
urlpatterns = [*urlpatterns, _elo_path('api/v1/rankings/elo-history/', PublicEloHistoryView.as_view(), name='public-elo-history')]
