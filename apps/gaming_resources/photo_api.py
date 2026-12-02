from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from apps.moderation.admin_site import is_platform_operator
from apps.tournaments.organizer_api import PrivateView, StrictSerializer
from apps.tournaments.organizer_services import center_access

from .models import PhotoSubmission
from .photos import image_url, may_review_photo, review, revoke, submit, withdraw


class BoundedImageUpload(FileUploadHandler):
    def __init__(self, request=None):
        super().__init__(request)
        self.total = 0

    def receive_data_chunk(self, raw_data, start):
        self.total += len(raw_data)
        if self.total > 5 * 1024 * 1024:
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        return None


class ImageUploadThrottle(UserRateThrottle):
    rate = "20/hour"
    scope = "moderated_images"


def photo_data(photo, user):
    profile = getattr(photo.owner, "player_profile", None) if photo.owner_id else None
    label = (
        photo.center.name
        if photo.center_id
        else (
            getattr(profile, "gamer_tag", None) or getattr(profile, "display_name", "") or "بازیکن"
        )
    )
    return {
        "id": str(photo.pk),
        "purpose": photo.purpose,
        "position": photo.position,
        "state": photo.state,
        "width": photo.width,
        "height": photo.height,
        "byteSize": photo.byte_size,
        "createdAt": photo.created_at.isoformat(),
        "reviewNote": photo.review_note,
        "subject": label,
        "previewUrl": image_url(photo) if photo.state in {"pending", "approved"} else None,
        "canReview": is_platform_operator(user) and may_review_photo(user, photo),
    }


class UploadView(PrivateView):
    parser_classes = [MultiPartParser, FormParser]

    def initialize_request(self, request, *args, **kwargs):
        request.upload_handlers.insert(0, BoundedImageUpload(request))
        return super().initialize_request(request, *args, **kwargs)

    def get_throttles(self):
        return [ImageUploadThrottle()] if self.request.method == "POST" else []

    def upload(self, request, center_id=None):
        class Input(StrictSerializer):
            file = serializers.FileField()
            purpose = serializers.ChoiceField(choices=["cover", "gallery", "avatar"])
            position = serializers.IntegerField(min_value=0, max_value=7, default=0)

        if (
            set(request.FILES) != {"file"}
            or len(request.FILES.getlist("file")) != 1
            or any(len(request.data.getlist(k)) != 1 for k in request.data)
        ):
            raise ValidationError("Upload exactly one image")
        s = Input(data=request.data)
        s.is_valid(raise_exception=True)
        values = s.validated_data
        if (center_id and values["purpose"] == "avatar") or (
            not center_id and values["purpose"] != "avatar"
        ):
            raise ValidationError("Invalid image target")
        photo = submit(request.user, center_id=center_id, **values)
        return Response(photo_data(photo, request.user), status=201)


class CenterPhotosView(UploadView):
    def get(self, request, center_id):
        center_access(request.user, center_id, write=True)
        photos = PhotoSubmission.objects.filter(center_id=center_id).select_related(
            "center", "owner__player_profile"
        )
        return Response(
            {
                "items": [
                    photo_data(p, request.user)
                    for p in photos.order_by("state", "-created_at", "-id").defer("image_bytes")[
                        :100
                    ]
                ]
            }
        )

    def post(self, request, center_id):
        center_access(request.user, center_id, write=True)
        return self.upload(request, center_id)


class MyAvatarView(UploadView):
    def get(self, request):
        photos = PhotoSubmission.objects.filter(owner=request.user)
        return Response(
            {
                "items": [
                    photo_data(p, request.user)
                    for p in photos.order_by("state", "-created_at", "-id").defer("image_bytes")[
                        :30
                    ]
                ]
            }
        )

    def post(self, request):
        return self.upload(request)


class WithdrawPhotoView(PrivateView):
    def delete(self, request, photo_id):
        get_object_or_404(PhotoSubmission, pk=photo_id)
        withdraw(request.user, photo_id)
        return Response(status=204)


class OperatorPhotosView(PrivateView):
    def get(self, request):
        if not is_platform_operator(request.user):
            raise PermissionDenied("Platform operator required")
        state = request.query_params.get("state", "pending")
        if state not in {"pending", "approved", "rejected", "withdrawn", "superseded"}:
            raise ValidationError("Invalid image state")
        photos = PhotoSubmission.objects.filter(state=state).select_related(
            "center", "owner__player_profile"
        )
        return Response(
            {"items": [photo_data(p, request.user) for p in photos.defer("image_bytes")[:100]]}
        )


class ReviewPhotoView(PrivateView):
    def post(self, request, photo_id):
        if not is_platform_operator(request.user):
            raise PermissionDenied("Platform operator required")
        get_object_or_404(PhotoSubmission, pk=photo_id)

        class Input(StrictSerializer):
            decision = serializers.ChoiceField(choices=["approved", "rejected"])
            note = serializers.CharField(min_length=10, max_length=1000)

        s = Input(data=request.data)
        s.is_valid(raise_exception=True)
        photo = review(request.user, photo_id, **s.validated_data)
        return Response(photo_data(photo, request.user))


class PhotoImageView(PrivateView):
    permission_classes = [AllowAny]

    def get(self, request, photo_id):
        photo = get_object_or_404(
            PhotoSubmission.objects.select_related("center", "owner"),
            pk=photo_id,
            state__in=["pending", "approved"],
        )
        public = photo.state == "approved" and (
            photo.owner_id
            and photo.owner.is_active
            or photo.center_id
            and photo.center.publication_state == "published"
            and photo.center.verified
        )
        if not public:
            allowed = is_platform_operator(request.user)
            if request.user.is_authenticated:
                if photo.owner_id:
                    allowed = allowed or photo.owner_id == request.user.pk
                elif photo.center_id:
                    allowed = (
                        allowed
                        or photo.center.memberships.filter(
                            user=request.user, is_active=True, role__in=["owner", "manager"]
                        ).exists()
                    )
            if not allowed:
                # Do not reveal whether a private submission exists.
                from django.http import Http404

                raise Http404
        response = HttpResponse(bytes(photo.image_bytes), content_type="image/webp")
        response["Cache-Control"] = "private, no-store"
        response["Vary"] = "Cookie"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Disposition"] = 'inline; filename="photo.webp"'
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response


class RevokePhotoView(PrivateView):
    def post(self, request, photo_id):
        if not is_platform_operator(request.user):
            raise PermissionDenied("Platform operator required")
        get_object_or_404(PhotoSubmission, pk=photo_id)

        class Input(StrictSerializer):
            note = serializers.CharField(min_length=10, max_length=1000)

        s = Input(data=request.data)
        s.is_valid(raise_exception=True)
        photo = revoke(request.user, photo_id, s.validated_data["note"])
        return Response(photo_data(photo, request.user))
