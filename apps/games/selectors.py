from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db.models import F, Q

from .models import Game


def published_games():
    """Single authority for the public catalog, details and home finder."""
    return Game.objects.filter(publication_state=Game.Publication.PUBLISHED)


def search_games(*, q="", platform="", slug="", game_id=""):
    qs = published_games()
    if q:
        vector = SearchVector("name", "short_name", "description", config="simple")
        qs = qs.annotate(_search=vector).filter(
            Q(_search=SearchQuery(q, config="simple"))
            | Q(name__icontains=q)
            | Q(short_name__icontains=q)
        )
    if platform:
        qs = qs.filter(platforms__contains=[platform])
    if slug:
        qs = qs.filter(slug=slug)
    if game_id:
        qs = qs.filter(id=game_id)
    return qs.order_by("sort_order", "id")


def game_identity(game):
    return {"gameId": game.pk, "slug": game.slug, "name": game.name}


def catalog_item(game):
    from apps.tournaments.public import upcoming_tournaments

    return {
        **game_identity(game),
        "publicationState": "published",
        "slug": game.slug,
        "shortName": game.short_name,
        "description": game.description,
        "platforms": game.platforms,
        "coverImage": game.cover_image,
        "tournamentCount": upcoming_tournaments().filter(game_key=game.pk).count(),
    }


def detail_projection(game, *, related=None):
    """Game details with real public tournament, center and opt-in ranking data."""
    if related is None:
        from django.utils import timezone

        from apps.gaming_centers.models import GamingCenter
        from apps.gaming_resources.photos import center_cover
        from apps.rankings.api import public_ratings
        from apps.rankings.models import Season
        from apps.tournaments.public import game_summary, upcoming_tournaments

        now = timezone.now()
        season = Season.objects.filter(
            is_published=True, starts_at__lte=now, ends_at__gt=now
        ).first()
        ratings = public_ratings(game, season, "tournament") if season else None
        centers = (
            GamingCenter.objects.filter(
                publication_state="published",
                public_id__in=upcoming_tournaments().filter(game_key=game.pk).values("center_key"),
            )
            .select_related("city")
            .order_by("name", "id")
        )
        inventory = upcoming_tournaments().filter(game_key=game.pk)
        related = {
            "stats": {
                "openTournamentCount": inventory.filter(
                    Q(entry_fee=0) | Q(commission_state="paid"),
                    Q(registration_closes_at__isnull=True) | Q(registration_closes_at__gt=now),
                    lifecycle__in=["registration_open", "filling"],
                    registered_count__lt=F("capacity"),
                ).count(),
                "upcomingTournamentCount": inventory.count(),
                "supportingCenterCount": inventory.values("center_key").distinct().count(),
                "rankedPlayerCount": ratings.count() if ratings is not None else 0,
            },
            "tournaments": [game_summary(t) for t in inventory[:24]],
            "ranking": {
                "state": "active"
                if ratings is not None and ratings.exists()
                else "empty"
                if season
                else "inactive",
                "entries": [
                    {
                        "rank": i,
                        "gamerTag": r.user.player_profile.gamer_tag,
                        "city": r.user.ranking_identity.city.name,
                        "rating": r.rating,
                        "played": r.played,
                        "wins": r.wins,
                        "trend": "flat",
                    }
                    for i, r in enumerate(ratings[:10], 1)
                ]
                if ratings is not None
                else [],
            },
            "centers": [
                {
                    "id": c.public_id,
                    "name": c.name,
                    "verified": c.verified,
                    "city": c.city.name,
                    "district": c.district,
                    "rating": None,
                    "reviews": None,
                    "image": center_cover(c),
                    "equipment": list(
                        c.equipment.filter(is_public=True)
                        .order_by("label")
                        .values_list("label", flat=True)[:16]
                    ),
                }
                for c in centers[:12]
            ],
        }
    return {
        "id": game.pk,
        "slug": game.slug,
        "detailVersion": game.detail_version,
        "publicationState": "published",
        "name": game.name,
        "shortName": game.short_name,
        "description": game.description,
        "heroImage": game.hero_image,
        "platforms": game.platforms,
        "competitiveFormats": [
            {
                "id": item.key,
                "label": item.label,
                "description": item.description,
                "teamSize": item.team_size,
            }
            for item in game.competitive_formats.all()
        ],
        **related,
        "seo": {
            "title": game.seo_title or game.name,
            "description": game.seo_description or game.description,
        },
    }


DATE_BUCKETS = (
    {"value": "today", "label": "امروز"},
    {"value": "tomorrow", "label": "فردا"},
    {"value": "weekend", "label": "آخر هفته"},
    {"value": "week", "label": "این هفته"},
)


def home_game_projection():
    """Public Home inventory; counts come from published domain records."""
    from apps.tournaments.public import home_inventory

    inventory = home_inventory()
    return {
        "schemaVersion": 1,
        "stats": inventory["stats"],
        "finder": {
            "games": [game_identity(game) for game in published_games()[:30]],
            "cities": inventory["cities"],
            "dateBuckets": list(DATE_BUCKETS),
        },
        "popularGames": inventory["popularGames"],
        "featuredTournaments": inventory["featuredTournaments"],
        "featuredGamingCenters": inventory["featuredGamingCenters"],
        "featuredShowdown": latest_public_showdown(),
    }



def latest_public_showdown():
    """Project a verified completed encounter through its official bracket."""

    from apps.rankings.models import AppliedMatchEvent
    from apps.brackets.models import BracketMatch
    from apps.results.models import FinalizedResultEvent
    from apps.tournaments.public import public_tournaments

    events = AppliedMatchEvent.objects.filter(
        kind="tournament",
        game__publication_state="published",
        season__is_published=True,
        user_a__is_active=True,
        user_b__is_active=True,
        user_a__ranking_identity__is_published=True,
        user_b__ranking_identity__is_published=True,
        user_a__player_profile__gamer_tag__isnull=False,
        user_b__player_profile__gamer_tag__isnull=False,
    ).exclude(
        user_a__player_profile__gamer_tag=""
    ).exclude(
        user_b__player_profile__gamer_tag=""
    ).select_related(
        "user_a__player_profile",
        "user_b__player_profile",
        "user_a__ranking_identity__city",
        "user_b__ranking_identity__city",
    ).order_by(
        "-finalized_at", "-applied_at", "-source_event_id"
    )[:30]

    for e in events:

        entry = BracketMatch.objects.filter(
            official_match_id=e.source_match_id,
            official_match__state="completed",
            official_match__source_kind="tournament",
            official_match__source_id=e.source_id,
            official_match__game_id=e.game_id,
            official_match__participant_a_id=e.user_a_id,
            official_match__participant_b_id=e.user_b_id,
            state="completed",
        ).select_related("round__tournament").first()

        if entry is None:
            continue

        tournament = public_tournaments().filter(
            pk=entry.round.tournament_id,
            lifecycle="completed",
            game_key=e.game_id,
        ).first()

        if tournament is None:
            continue

        if not FinalizedResultEvent.objects.filter(
            pk=e.source_event_id,
            match_id=e.source_match_id,
            player_a_id=e.user_a_id,
            player_b_id=e.user_b_id,
            score_a=e.score_a,
            score_b=e.score_b,
        ).exists():
            continue

        def player(user, before, after, score, opponent):
            identity = user.ranking_identity
            result = (
                "پیروزی" if score > opponent
                else "شکست" if score < opponent
                else "تساوی"
            )

            return {
                "playerId": str(user.pk),
                "username": identity.username,
                "gamerTag": user.player_profile.gamer_tag,
                "city": identity.city.name,
                "rating": after,
                "recordLabel": f"{result} · {after-before:+d} Elo",
            }

        return {
            "tournamentId": str(tournament.pk),
            "tournamentSlug": tournament.slug,
            "matchId": str(e.source_match_id),
            "eyebrow": "آخرین رویارویی رسمی — پایان یافته",
            "title": tournament.title,
            "subtitle": (
                f"نتیجه نهایی: {e.score_a} - {e.score_b}"
                " · امتیاز پس از مسابقه"
            ),
            "startsAt": tournament.starts_at.isoformat(),
            "timezone": e.timezone,
            "venueName": tournament.center_name,
            "playerA": player(
                e.user_a, e.rating_a_before, e.rating_a_after,
                e.score_a, e.score_b,
            ),
            "playerB": player(
                e.user_b, e.rating_b_before, e.rating_b_after,
                e.score_b, e.score_a,
            ),
        }

    return None
