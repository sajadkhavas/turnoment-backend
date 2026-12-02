from django.urls import path

from .views import MyAchievementsView

app_name = "achievements"
urlpatterns = [path("me/achievements/", MyAchievementsView.as_view(), name="me-achievements")]


from .honors import MyHonorsView

urlpatterns += [
    path("me/honors/", MyHonorsView.as_view(), name="me-honors"),
]


from .progression import MyProgressionView

urlpatterns += [
    path(
        "me/progression/",
        MyProgressionView.as_view(),
        name="me-progression",
    ),
]


from .competitive_form import MyCompetitiveFormView

urlpatterns += [
    path(
        "me/competitive-form/",
        MyCompetitiveFormView.as_view(),
        name="me-competitive-form",
    ),
]


from .seasons import PublicSeasonsView

urlpatterns += [
    path(
        "competitive-seasons/",
        PublicSeasonsView.as_view(),
        name="competitive-seasons",
    ),
]


from .elite_identity import PublicEliteIdentityView

urlpatterns += [
    path(
        "players/<str:username>/elite/",
        PublicEliteIdentityView.as_view(),
        name="public-elite-identity",
    ),
]
