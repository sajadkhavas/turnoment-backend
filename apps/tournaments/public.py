"""Public cross-domain projections built only from published domain records."""

from django.db.models import Q
from django.utils import timezone

from .models import Tournament
from .projections import TEHRAN, city_key, game, registration_state

ACTIVE = [
    "registration_open",
    "filling",
    "registration_closed",
    "upcoming",
    "check_in",
    "in_progress",
]


def public_tournaments():
    from apps.games.models import Game
    from apps.gaming_centers.models import GamingCenter

    # Preserve legacy snapshot records; suppress any explicitly unpublished current identities.
    return Tournament.objects.filter(published=True).exclude(
        game_key__in=Game.objects.exclude(publication_state="published").values("pk")
    ).exclude(
        center_key__in=GamingCenter.objects.exclude(publication_state="published")
        .values("public_id")
    ).filter(
        Q(organizer_center__isnull=True)
        | Q(organizer_center__publication_state="published", organizer_center__verified=True)
    )


def upcoming_tournaments():
    return (
        public_tournaments()
        .filter(lifecycle__in=ACTIVE)
        .filter(Q(starts_at__gte=timezone.now()) | Q(lifecycle="in_progress"))
        .order_by("starts_at", "id")
    )


def center_tournaments(center):
    return upcoming_tournaments().filter(
        Q(organizer_center=center) | Q(organizer_center__isnull=True, center_key=center.public_id)
    )


def center_summary(t):
    return {
        "tournamentId": str(t.pk),
        "tournamentSlug": t.slug,
        "title": t.title,
        "game": game(t),
        "startsAt": t.starts_at.isoformat(),
        "displayDate": t.display_date,
        "displayTime": t.display_time,
        "registrationState": registration_state(t),
    }


def game_summary(t):
    local_date = t.starts_at.astimezone(TEHRAN).date()
    today = timezone.now().astimezone(TEHRAN).date()
    days = (local_date - today).days
    bucket = (
        "today" if days == 0 else "tomorrow" if days == 1 else "week" if 0 <= days < 7 else "later"
    )
    state = registration_state(t)
    return {
        "id": str(t.pk),
        "slug": t.slug,
        "title": t.title,
        "game": t.game_name,
        "gameId": t.game_key,
        "gamingCenterId": t.center_key,
        "formatKind": "team" if t.mode == "team" else "1v1",
        "bracket": t.bracket_format_label,
        "dateBucket": bucket,
        "venue": t.center_name,
        "venueVerified": t.center_verified,
        "city": t.center_city,
        "district": t.center_district,
        "date": t.display_date,
        "time": t.display_time,
        "format": t.format_label,
        "capacity": t.capacity,
        "registered": t.registered_count,
        "entryFee": t.entry_fee // 10,
        "fixedPrize": t.fixed_prize // 10,
        "status": "closed" if state == "unavailable" else state,
    }


def home_summary(t):
    state = registration_state(t)
    return {
        "tournamentId": str(t.pk),
        "tournamentSlug": t.slug,
        "title": t.title,
        "game": game(t),
        "venue": {
            "gamingCenterId": t.center_key,
            "name": t.center_name,
            "verified": t.center_verified,
            "city": t.center_city,
            "district": t.center_district,
        },
        "startsAt": t.starts_at.isoformat(),
        "timezone": "Asia/Tehran",
        "formatLabel": t.format_label,
        "capacity": t.capacity,
        "registeredCount": t.registered_count,
        "entryFee": t.entry_fee // 10,
        "fixedPrize": t.fixed_prize // 10,
        "registrationState": "unavailable" if state == "upcoming" else state,
        "lifecycleState": "live" if t.lifecycle == "in_progress" else "upcoming",
    }


def home_inventory():
    from apps.accounts.models import PlayerProfile
    from apps.games.models import Game
    from apps.gaming_centers.models import GamingCenter
    from apps.gaming_resources.photos import center_cover

    upcoming = upcoming_tournaments()
    centers = GamingCenter.objects.filter(publication_state="published")
    games = Game.objects.filter(publication_state="published").order_by("sort_order", "id")
    popular = []
    for item in games.exclude(cover_image="").exclude(cover_image__isnull=True)[:12]:
        count = upcoming.filter(game_key=item.pk).count()
        if count:
            popular.append(
                {
                    "gameId": item.pk,
                    "slug": item.slug,
                    "name": item.name,
                    "platformLabel": " / ".join(item.platforms),
                    "imageUrl": item.cover_image,
                    "activeTournamentCount": count,
                }
            )
    featured_centers = []
    for center in centers.select_related("city").order_by("name", "id")[:30]:
        cover = center_cover(center)
        if len(featured_centers) >= 6:
            break
        cover = cover or "/assets/tm-center-placeholder-v1.svg"
        featured_centers.append(
            {
                "gamingCenterId": center.public_id,
                "name": center.name,
                "verified": center.verified,
                "rating": None,
                "reviewCount": None,
                "city": center.city.name,
                "district": center.district,
                "imageUrl": cover,
                "equipmentLabels": list(
                    center.equipment.filter(is_public=True)
                    .order_by("label")
                    .values_list("label", flat=True)[:12]
                ),
                "upcomingTournamentCount": center_tournaments(center).count(),
            }
        )
    cities = {}
    for t in upcoming.iterator(chunk_size=500):
        key = city_key(t)
        if key not in cities and len(cities) < 50:
            cities[key] = {"value": key, "label": t.center_city}
    for t in public_tournaments().filter(
        center_city__in=centers.values("city__name")
    ).order_by("-starts_at", "id")[:500]:
        key = city_key(t)
        if key not in cities and len(cities) < 50:
            cities[key] = {"value": key, "label": t.center_city}

    return {
        "stats": {
            "activeGamingCenters": centers.count(),
            "openOrUpcomingTournaments": upcoming.count(),
            "registeredPlayers": PlayerProfile.objects.filter(user__is_active=True).count(),
        },
        "cities": list(cities.values()),
        "popularGames": popular,
        "featuredTournaments": [home_summary(t) for t in upcoming[:6]],
        "featuredGamingCenters": featured_centers,
    }
