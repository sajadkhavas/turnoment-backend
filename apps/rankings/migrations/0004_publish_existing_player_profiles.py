import re

from django.db import migrations


def publish_existing(apps, schema_editor):
    db = schema_editor.connection.alias
    profiles = apps.get_model("accounts", "PlayerProfile").objects.using(db)
    identities = apps.get_model("rankings", "PublicRankingIdentity").objects.using(db)
    cities = apps.get_model("gaming_centers", "City").objects.using(db)
    eligible = profiles.filter(user__is_active=True, gamer_tag__isnull=False).exclude(gamer_tag="")
    identities.filter(user_id__in=eligible.values("user_id")).update(is_published=True)
    for profile in eligible.exclude(user_id__in=identities.values("user_id")).iterator():
        matches = list(cities.filter(name__iexact=profile.city.strip())[:2])
        city = matches[0] if len(matches) == 1 else cities.get_or_create(
            slug="player-city-unspecified", defaults={"name": "شهر اعلام نشده"},
        )[0]
        username = re.sub(r"[^a-z0-9_-]", "-", profile.gamer_tag.lower()).lstrip("-_")
        if len(username) < 2:
            username = "player"
        if identities.filter(username=username).exists():
            username = f"{username}-{profile.user_id.hex}"
        identities.create(user_id=profile.user_id, username=username, city_id=city.pk, is_published=True)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0003_playerprofile_player_tag_search_gin"),
        ("gaming_centers", "0001_initial"),
        ("rankings", "0003_publicrankingidentity_public_user_search_gin"),
    ]
    operations = [migrations.RunPython(publish_existing)]
