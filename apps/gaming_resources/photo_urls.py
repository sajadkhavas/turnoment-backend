from django.urls import path

from .photo_api import (
    CenterPhotosView,
    MyAvatarView,
    OperatorPhotosView,
    PhotoImageView,
    ReviewPhotoView,
    RevokePhotoView,
    WithdrawPhotoView,
)

urlpatterns = [
    path("operator/photos/<uuid:photo_id>/revoke/", RevokePhotoView.as_view()),
    path("center-admin/centers/<uuid:center_id>/photos/", CenterPhotosView.as_view()),
    path("me/avatar/", MyAvatarView.as_view()),
    path("media/photos/<uuid:photo_id>/", WithdrawPhotoView.as_view()),
    path("media/photos/<uuid:photo_id>/image/", PhotoImageView.as_view()),
    path("operator/photos/", OperatorPhotosView.as_view()),
    path("operator/photos/<uuid:photo_id>/review/", ReviewPhotoView.as_view()),
]
