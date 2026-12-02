from django.conf import settings
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.gaming_centers.models import CenterMembership
from apps.registrations.models import Registration

from .models import FinanceReceipt, OrganizerPaymentSettings, Tournament
from .organizer_services import (
    center_access,
    create_tournament,
    operator_required,
    publish_tournament,
    respond_to_prize,
    review_receipt,
    submit_receipt,
)
from .services import transition_tournament


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if set(data) - set(self.fields):
            raise ValidationError({"non_field_errors": ["Unknown fields"]})
        return super().to_internal_value(data)


class PrizeInput(StrictSerializer):
    place = serializers.IntegerField(min_value=1, max_value=3)
    amount = serializers.IntegerField(min_value=1, max_value=10**12)


class TournamentInput(StrictSerializer):
    title = serializers.CharField(min_length=3, max_length=240)
    description = serializers.CharField(min_length=20, max_length=5000)
    game_id = serializers.CharField(max_length=128)
    game_platform = serializers.CharField(max_length=80, required=False)
    capacity = serializers.IntegerField(min_value=2, max_value=10000)
    entry_fee = serializers.IntegerField(min_value=0, max_value=10**12)
    starts_at = serializers.DateTimeField()
    registration_closes_at = serializers.DateTimeField()
    check_in_opens_at = serializers.DateTimeField()
    mode = serializers.ChoiceField(choices=["solo", "team"])
    format_label = serializers.CharField(max_length=100)
    format_key = serializers.CharField(max_length=96, default="", allow_blank=True)
    team_size = serializers.IntegerField(min_value=1, max_value=50, default=1)
    rules = serializers.ListField(
        child=serializers.CharField(min_length=3, max_length=1000), min_length=1, max_length=30
    )
    organizer_terms = serializers.CharField(min_length=20, max_length=5000)
    prizes = PrizeInput(many=True, allow_empty=True)

    def validate(self, attrs):
        if not (
            timezone.now()
            < attrs["registration_closes_at"]
            <= attrs["check_in_opens_at"]
            < attrs["starts_at"]
        ):
            raise ValidationError("Require future registration close <= check-in < start")
        if attrs["mode"] == "solo" and attrs["team_size"] != 1:
            raise ValidationError("Solo events require team_size=1")
        if attrs["mode"] == "team":
            from apps.games.models import CompetitiveFormat

            supported = CompetitiveFormat.objects.filter(
                game_id=attrs["game_id"],
                key=attrs["format_key"],
                team_size=attrs["team_size"],
                team_size__gt=1,
            ).first()
            if supported is None:
                raise ValidationError("Select an approved team format and its exact roster size")
            attrs["format_label"] = supported.label[:100]
        if attrs["capacity"] * attrs["entry_fee"] * attrs["team_size"] > 9007199254740991:
            raise ValidationError("Total amount exceeds supported money precision")
        places = [p["place"] for p in attrs["prizes"]]
        if len(places) != len(set(places)) or sorted(places) != list(range(1, len(places) + 1)):
            raise ValidationError("Define unique consecutive prize places starting at first")
        if len(places) > min(3, attrs["capacity"]):
            raise ValidationError("Too many prize places")
        return attrs


class ReceiptInput(StrictSerializer):
    kind = serializers.ChoiceField(choices=["commission", "prize"])
    place = serializers.IntegerField(min_value=1, max_value=3, required=False)
    recipient_id = serializers.UUIDField(required=False)
    amount = serializers.IntegerField(min_value=1, max_value=10**16)
    bank_reference = serializers.RegexField(r"^[A-Za-z0-9-]{6,100}$")
    paid_at = serializers.DateTimeField()
    file = serializers.FileField(write_only=True)

    def validate(self, attrs):
        if attrs["kind"] == "prize" and not all(k in attrs for k in ["place", "recipient_id"]):
            raise ValidationError("Prize place and recipient are required")
        return attrs


class ReviewInput(StrictSerializer):
    decision = serializers.ChoiceField(choices=["approved", "rejected"])
    note = serializers.CharField(min_length=10, max_length=2000)


class PrizeResponseInput(StrictSerializer):
    response = serializers.ChoiceField(choices=["received", "disputed"])
    note = serializers.CharField(max_length=1000, allow_blank=True, default="")


def receipt_data(r):
    return {
        "id": str(r.pk),
        "tournamentId": str(r.tournament_id),
        "kind": r.kind,
        "place": r.place,
        "recipientId": str(r.recipient_id) if r.recipient_id else None,
        "amount": r.amount,
        "currency": "TOMAN",
        "bankReference": r.bank_reference,
        "paidAt": r.paid_at.isoformat(),
        "state": r.state,
        "reviewNote": r.review_note,
        "playerResponse": r.player_response,
        "playerNote": r.player_note,
        "followupNote": r.followup_note,
        "imageUrl": f"/api/v1/finance/receipts/{r.pk}/image/",
    }


def tournament_data(t):
    return {
        "id": str(t.pk),
        "title": t.title,
        "slug": t.slug,
        "capacity": t.capacity,
        "entryFee": t.entry_fee // 10,
        "commission": t.commission_amount,
        "currency": "TOMAN",
        "commissionState": t.commission_state,
        "published": t.published,
        "organizerArchived": t.organizer_archived,
        "lifecycle": t.lifecycle,
        "prizes": t.prize_plan,
        "terms": t.organizer_terms,
        "startsAt": t.starts_at.isoformat(),
        "registeredCount": t.registered_count,
        "description": t.description,
        "centerKey": t.center_key,
        "gameId": t.game_key,
        "gameName": t.game_name,
        "gamePlatform": t.game_platform,
        "gameImage": t.game_image or None,
        "mode": t.mode,
        "formatLabel": t.format_label,
        "teamSize": t.team_size,
        "formatKey": t.format_key,
        "registrationClosesAt": t.registration_closes_at.isoformat()
        if t.registration_closes_at
        else None,
        "checkInOpensAt": t.check_in_opens_at.isoformat() if t.check_in_opens_at else None,
        "rules": [r["description"] for r in t.rules if isinstance(r, dict)],
        "receipts": [receipt_data(r) for r in t.receipts.defer("image_bytes").all()],
    }


class PrivateView(APIView):
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, DjangoPermissionDenied):
            exc = PermissionDenied(str(exc))
        elif isinstance(exc, DjangoValidationError):
            exc = ValidationError(exc.messages)
        elif isinstance(exc, IntegrityError):
            return Response({"detail": "Duplicate receipt, reference or prize record"}, status=409)
        return super().handle_exception(exc)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response


class MyCentersView(PrivateView):
    def get(self, request):
        memberships = CenterMembership.objects.filter(user=request.user, is_active=True)
        destination = OrganizerPaymentSettings.objects.filter(pk=1).first()
        instructions = (
            (destination.instructions if destination.enabled else "")
            if destination
            else getattr(settings, "ORGANIZER_PAYMENT_INSTRUCTIONS", "")
        )
        return Response(
            {
                "items": [
                    {"id": str(m.center_id), "name": m.center.name, "role": m.role}
                    for m in memberships.select_related("center")
                ],
                "paymentInstructions": instructions if memberships.exists() else "",
                "currency": "TOMAN",
                "commissionPercent": 10,
                "isOperator": bool(
                    request.user.is_active and request.user.is_staff and request.user.is_superuser
                ),
            }
        )


class OrganizerTournamentsView(PrivateView):
    def get(self, request, center_id):
        center_access(request.user, center_id)
        return Response(
            {
                "items": [
                    tournament_data(t)
                    for t in Tournament.objects.filter(organizer_center_id=center_id).order_by(
                        "-created_at"
                    )[:100]
                ]
            }
        )

    def post(self, request, center_id):
        center_access(request.user, center_id, write=True)
        s = TournamentInput(data=request.data)
        s.is_valid(raise_exception=True)
        from apps.games.models import Game

        get_object_or_404(Game, pk=s.validated_data["game_id"], publication_state="published")
        return Response(
            tournament_data(create_tournament(request.user, center_id, dict(s.validated_data))),
            status=201,
        )


class OrganizerActionView(PrivateView):
    @transaction.atomic
    def post(self, request, tournament_id):
        t = get_object_or_404(Tournament.objects.select_for_update(), pk=tournament_id)
        center_access(request.user, t.organizer_center_id, write=True)
        if set(request.data) != {"command"}:
            raise ValidationError("command is required")
        command = request.data["command"]
        if command == "duplicate":
            from .organizer_services import duplicate_tournament
            return Response(tournament_data(duplicate_tournament(request.user, t.pk)), status=201)
        if command in {"archive", "unarchive"}:
            if command == "archive" and t.published and t.lifecycle not in {"completed", "cancelled"}:
                raise ValidationError("Finish or cancel an active tournament before archiving it")
            t.organizer_archived = command == "archive"
            t.save(update_fields=["organizer_archived"])
            from .organizer_services import audit
            audit(request.user, t, command)
            return Response(tournament_data(t))
        if command == "publish":
            return Response(tournament_data(publish_tournament(request.user, t.pk)))
        if not t.published or t.commission_state != "paid":
            raise ValidationError("Publish the paid tournament first")
        try:
            updated = transition_tournament(t.pk, command)
        except (KeyError, ValueError) as exc:
            raise ValidationError(str(exc)) from exc
        from .organizer_services import audit

        audit(request.user, updated, "lifecycle_changed", target=command)
        return Response(tournament_data(updated))


class OrganizerTournamentDetailView(PrivateView):
    def get(self, request, tournament_id):
        t = get_object_or_404(Tournament, pk=tournament_id)
        center_access(request.user, t.organizer_center_id)
        membership = t.organizer_center.memberships.get(user=request.user, is_active=True)
        destination = OrganizerPaymentSettings.objects.filter(pk=1).first()
        instructions = (
            (destination.instructions if destination.enabled else "")
            if destination else getattr(settings, "ORGANIZER_PAYMENT_INSTRUCTIONS", "")
        )
        return Response({"tournament": tournament_data(t), "role": membership.role,
                         "centerId": str(t.organizer_center_id),
                         "centerName": t.organizer_center.name,
                         "paymentInstructions": instructions})


class OrganizerCheckInView(PrivateView):
    def post(self, request, tournament_id, registration_id):
        from django.db import transaction

        from apps.checkins.services import check_in

        from .organizer_services import audit

        with transaction.atomic():
            t = get_object_or_404(Tournament.objects.select_for_update(), pk=tournament_id)
            center_access(request.user, t.organizer_center_id, write=True)
            registration = get_object_or_404(
                Registration.objects.select_related("user"), pk=registration_id, tournament=t
            )
            already_present = hasattr(registration, "checkin")
            result = check_in(tournament=t, user=registration.user)
            if result["outcome"] == "completed" and not already_present:
                audit(request.user, t, "organizer_check_in", registration_id=str(registration.pk))
            return Response(result)


class OrganizerParticipantsView(PrivateView):
    def get(self, request, tournament_id):
        t = get_object_or_404(Tournament, pk=tournament_id)
        center_access(request.user, t.organizer_center_id)
        return Response(
            {
                "items": [
                    {
                        "userId": str(r.user_id),
                        "registrationId": str(r.pk),
                        "name": getattr(getattr(r.user, "player_profile", None), "gamer_tag", "")
                        or str(r.user_id),
                        "status": r.status,
                        "teamName": r.team_name,
                        "checkedIn": hasattr(r, "checkin"),
                    }
                    for r in Registration.objects.filter(tournament=t)
                    .select_related("user__player_profile", "checkin")
                    .order_by("created_at", "id")
                ]
            }
        )


class SubmitReceiptView(PrivateView):
    def post(self, request, tournament_id):
        t = get_object_or_404(Tournament, pk=tournament_id)
        center_access(request.user, t.organizer_center_id, write=True)
        s = ReceiptInput(data=request.data)
        s.is_valid(raise_exception=True)
        values = dict(s.validated_data)
        file = values.pop("file")
        return Response(receipt_data(submit_receipt(request.user, t.pk, values, file)), status=201)


class ReceiptImageView(PrivateView):
    def get(self, request, receipt_id):
        r = get_object_or_404(FinanceReceipt, pk=receipt_id)
        if not (
            request.user.is_active and request.user.is_staff and request.user.is_superuser
        ) and (r.kind != "prize" or r.recipient_id != request.user.pk):
            center_access(request.user, r.tournament.organizer_center_id, write=True)
        response = HttpResponse(bytes(r.image_bytes), content_type="image/png")
        response["Content-Disposition"] = 'inline; filename="receipt.png"'
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response


class OperatorReceiptsView(PrivateView):
    def get(self, request):
        operator_required(request.user)
        return Response(
            {
                "items": [
                    receipt_data(r)
                    for r in FinanceReceipt.objects.defer("image_bytes").order_by(
                        "state", "-submitted_at"
                    )[:200]
                ]
            }
        )


class ReviewReceiptView(PrivateView):
    def post(self, request, receipt_id):
        operator_required(request.user)
        get_object_or_404(FinanceReceipt, pk=receipt_id)
        s = ReviewInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(receipt_data(review_receipt(request.user, receipt_id, **s.validated_data)))


class MyPrizesView(PrivateView):
    def get(self, request):
        return Response(
            {
                "items": [
                    receipt_data(r)
                    for r in FinanceReceipt.objects.filter(
                        recipient=request.user, kind="prize"
                    ).defer("image_bytes")[:100]
                ]
            }
        )


class PrizeResponseView(PrivateView):
    def post(self, request, receipt_id):
        get_object_or_404(FinanceReceipt, pk=receipt_id, recipient=request.user, kind="prize")
        s = PrizeResponseInput(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(
            receipt_data(respond_to_prize(request.user, receipt_id, **s.validated_data))
        )


class ReceiptFollowupView(PrivateView):
    @transaction.atomic
    def post(self, request, receipt_id):
        operator_required(request.user)
        get_object_or_404(FinanceReceipt, pk=receipt_id)
        if set(request.data) != {"note"}:
            raise ValidationError("Only note is accepted")
        note = serializers.CharField(min_length=10, max_length=2000).run_validation(
            request.data["note"]
        )
        from .organizer_services import follow_up_prize

        return Response(receipt_data(follow_up_prize(request.user, receipt_id, note)))


class CenterGalleryView(PrivateView):
    def get(self, request, center_id):
        center = center_access(request.user, center_id)
        return Response(
            {
                "items": [
                    {"url": i.image_url, "public": i.is_public}
                    for i in center.gallery.order_by("position")
                ]
            }
        )

    def put(self, request, center_id):
        center_access(request.user, center_id, write=True)
        raise ValidationError("Use moderated image uploads instead of direct gallery URLs")


class OrganizerDraftView(PrivateView):
    def patch(self, request, tournament_id):
        from apps.games.models import Game

        from .organizer_services import update_draft

        t = get_object_or_404(Tournament, pk=tournament_id)
        center_access(request.user, t.organizer_center_id, write=True)
        s = TournamentInput(data=request.data)
        s.is_valid(raise_exception=True)
        get_object_or_404(Game, pk=s.validated_data["game_id"], publication_state="published")
        return Response(tournament_data(update_draft(request.user, t.pk, dict(s.validated_data))))
