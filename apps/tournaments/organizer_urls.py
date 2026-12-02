from django.urls import path

from .organizer_api import (
    CenterGalleryView,
    MyCentersView,
    MyPrizesView,
    OperatorReceiptsView,
    OrganizerActionView,
    OrganizerCheckInView,
    OrganizerDraftView,
    OrganizerParticipantsView,
    OrganizerTournamentDetailView,
    OrganizerTournamentsView,
    PrizeResponseView,
    ReceiptFollowupView,
    ReceiptImageView,
    ReviewReceiptView,
    SubmitReceiptView,
)

urlpatterns = [
    path("center-admin/tournaments/<uuid:tournament_id>/", OrganizerTournamentDetailView.as_view()),
    path("center-admin/tournaments/<uuid:tournament_id>/participants/<uuid:registration_id>/check-in/",
         OrganizerCheckInView.as_view()),
    path("center-admin/tournaments/<uuid:tournament_id>/draft/", OrganizerDraftView.as_view()),
    path("center-admin/centers/<uuid:center_id>/gallery/", CenterGalleryView.as_view()),
    path("me/centers/", MyCentersView.as_view()),
    path("center-admin/centers/<uuid:center_id>/tournaments/", OrganizerTournamentsView.as_view()),
    path("center-admin/tournaments/<uuid:tournament_id>/actions/", OrganizerActionView.as_view()),
    path(
        "center-admin/tournaments/<uuid:tournament_id>/participants/",
        OrganizerParticipantsView.as_view(),
    ),
    path("center-admin/tournaments/<uuid:tournament_id>/receipts/", SubmitReceiptView.as_view()),
    path("finance/receipts/<uuid:receipt_id>/image/", ReceiptImageView.as_view()),
    path("operator/finance/receipts/", OperatorReceiptsView.as_view()),
    path("operator/finance/receipts/<uuid:receipt_id>/review/", ReviewReceiptView.as_view()),
    path("operator/finance/receipts/<uuid:receipt_id>/followup/", ReceiptFollowupView.as_view()),
    path("me/prizes/", MyPrizesView.as_view()),
    path("me/prizes/<uuid:receipt_id>/response/", PrizeResponseView.as_view()),
]
