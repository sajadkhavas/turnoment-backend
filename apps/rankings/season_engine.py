"""Continuous non-overlapping competitive seasons."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import connection, transaction
from django.utils import timezone

from .models import Season, PlayerRating


ANCHOR = "azar-1405"
AUTO_PREFIX = "auto-season-"
DURATION = timedelta(days=30)
HORIZON = timedelta(days=90)
LOCK_KEY = 91120261202

TEHRAN = ZoneInfo("Asia/Tehran")
DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def persian_number(value):
    return str(value).translate(DIGITS)


def plan_windows(existing, now):
    if not existing:
        raise ValueError("Missing established season")

    if existing[0].slug != ANCHOR:
        raise ValueError("Unexpected season anchor")

    for i, season in enumerate(existing):

        if season.ends_at <= season.starts_at:
            raise ValueError("Invalid season duration")

        if i and season.starts_at != existing[i - 1].ends_at:
            raise ValueError(
                "Season gap or manual schedule conflict"
            )

    new = []
    cursor = existing[-1].ends_at
    index = len(existing) + 1

    while cursor < now + HORIZON:

        if len(new) >= 120:
            raise ValueError("Excessive automatic catch-up")

        slug = (
            AUTO_PREFIX +
            cursor.astimezone(TEHRAN).strftime("%Y%m%d")
        )

        end = cursor + DURATION

        new.append({
            "slug": slug,
            "label": f"فصل {persian_number(index)}",
            "starts_at": cursor,
            "ends_at": end,
            "is_published": cursor <= now,
        })

        cursor = end
        index += 1

    publish = []

    for season in existing:
        if season.starts_at <= now and not season.is_published:

            if not season.slug.startswith(AUTO_PREFIX):
                raise ValueError(
                    "Manual unpublished season requires review"
                )

            publish.append(season.pk)

    return new, publish


@transaction.atomic
def maintain_seasons(*, dry_run=False):

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(%s)",
            [LOCK_KEY],
        )

    now = timezone.now()

    anchor = Season.objects.get(
        slug=ANCHOR,
        is_published=True,
    )

    existing = list(
        Season.objects.select_for_update().filter(
            starts_at__gte=anchor.starts_at,
        ).order_by("starts_at", "pk")
    )

    new, publish = plan_windows(existing, now)

    if not dry_run:

        for fields in new:
            season = Season(**fields)
            season.full_clean()
            season.save(force_insert=True)

        Season.objects.filter(
            pk__in=publish,
            is_published=False,
        ).update(is_published=True)

    return {
        "created": len(new),
        "published": len(publish),
        "coverageUntil": (
            new[-1]["ends_at"].isoformat()
            if new else
            existing[-1].ends_at.isoformat()
        ),
    }


def season_overview():

    now = timezone.now()

    published = Season.objects.filter(
        is_published=True,
        starts_at__lte=now,
    )

    current = published.filter(
        ends_at__gt=now,
    ).order_by("-starts_at").first()

    next_season = Season.objects.filter(
        starts_at__gt=now,
        slug__startswith=AUTO_PREFIX,
    ).order_by("starts_at").first()

    archive = list(
        published.filter(
            ends_at__lte=now,
        ).order_by("-starts_at")[:12]
    )

    def serialize(season):

        if season is None:
            return None

        game = PlayerRating.objects.filter(
            season=season,
            kind="tournament",
            played__gt=0,
            game__publication_state="published",
            user__is_active=True,
            user__ranking_identity__is_published=True,
            user__player_profile__gamer_tag__isnull=False,
        ).exclude(
            user__player_profile__gamer_tag="",
        ).order_by(
            "-played", "game__slug", "user_id",
        ).values_list("game__slug", flat=True).first()

        index = Season.objects.filter(
            starts_at__lte=season.starts_at,
        ).count()

        return {
            "slug": season.slug,
            "label": season.label,
            "number": index,
            "startsAt": season.starts_at.isoformat(),
            "endsAt": season.ends_at.isoformat(),
            "defaultGame": game,
        }

    return {
        "serverNow": now.isoformat(),
        "current": serialize(current),
        "next": serialize(next_season),
        "archive": [
            serialize(season) for season in archive
        ],
    }
