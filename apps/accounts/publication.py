import re

from apps.gaming_centers.models import City
from apps.rankings.models import PublicRankingIdentity


def publish_completed_profile(profile):
    if not all((profile.gamer_tag, profile.display_name.strip())):
        return
    if PublicRankingIdentity.objects.filter(user_id=profile.user_id).exists():
        return
    cities = list(City.objects.filter(name__iexact=profile.city.strip())[:2])
    city = cities[0] if len(cities) == 1 else City.objects.get_or_create(
        slug="player-city-unspecified", defaults={"name": "شهر اعلام نشده"},
    )[0]

    # The public URL is stable even if the player later edits their gamer tag.
    base = re.sub(r"[^a-z0-9_-]", "-", profile.gamer_tag.lower()).lstrip("-_")
    if len(base) < 2:
        base = "player"
    if PublicRankingIdentity.objects.filter(username=base).exists():
        base = f"{base}-{profile.user_id.hex}"
    PublicRankingIdentity.objects.create(
        user_id=profile.user_id, username=base, city=city, is_published=True,
    )
