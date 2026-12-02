from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import CharField, Exists, F, OuterRef
from django.db.models.functions import Cast

from apps.achievements.models import (
    AchievementCategory,
    AchievementDefinition,
    AchievementProgressEvent,
)

from apps.achievements.services import record_progress
from apps.rankings.models import AppliedMatchEvent


LOCK_KEY = 90620261202

CATEGORIES = {
    "competitive-path": "مسیر رقابتی",
    "consistency": "حضور و استمرار",
    "rivalry": "رویارویی‌ها",
}

# code, title, description, category, target, metric
CATALOG = [
    (
        "competitive_start",
        "آغاز مسیر",
        "اولین بازی رسمی خود را به پایان برسان.",
        "competitive-path",
        1,
        "played",
    ),
    (
        "first_victory",
        "اولین پیروزی",
        "اولین برد رسمی خود را ثبت کن.",
        "competitive-path",
        1,
        "wins",
    ),
    (
        "steady_rhythm",
        "ریتم ثابت",
        "پنج بازی رسمی را به پایان برسان.",
        "consistency",
        5,
        "played",
    ),
    (
        "experienced_player",
        "بازیکن باتجربه",
        "ده بازی رسمی را به پایان برسان.",
        "consistency",
        10,
        "played",
    ),
    (
        "victory_path",
        "مسیر پیروزی",
        "پنج برد رسمی به دست بیاور.",
        "competitive-path",
        5,
        "wins",
    ),
    (
        "first_challenge",
        "آغاز رویارویی",
        "اولین چالش رسمی خود را به پایان برسان.",
        "rivalry",
        1,
        "challenge",
    ),
]


def seed_catalog():
    for key, name in CATEGORIES.items():

        obj, _ = AchievementCategory.objects.get_or_create(
            pk=key,
            defaults={"name": name},
        )

        if obj.name != name:
            raise CommandError(
                f"Existing category conflict: {key}"
            )

    for position, item in enumerate(CATALOG, 1):

        code, title, description, category, target, metric = item

        values = {
            "title": title,
            "description": description,
            "category_id": category,
            "target": target,
            "has_progress": target > 1,
            "is_published": True,
            "position": position,
        }

        definition, created = (
            AchievementDefinition.objects.get_or_create(
                code=code,
                defaults=values,
            )
        )

        if not created:
            for field, expected in values.items():
                if getattr(definition, field) != expected:
                    raise CommandError(
                        f"Existing definition conflict: {code}/{field}"
                    )

        definition.full_clean()


def drain_progress(limit):

    processed = 0

    for item in CATALOG:

        code, title, description, category, target, metric = item

        definition = AchievementDefinition.objects.filter(
            code=code,
            is_published=True,
        ).first()

        if definition is None:
            continue

        for side, other in (("a", "b"), ("b", "a")):

            user_field = f"user_{side}_id"

            already_processed = AchievementProgressEvent.objects.filter(
                definition_id=definition.pk,
                user_id=OuterRef(user_field),
                event_key=Cast(
                    OuterRef("source_event_id"),
                    output_field=CharField(),
                ),
            )

            events = AppliedMatchEvent.objects.annotate(
                achievement_done=Exists(already_processed)
            ).filter(
                achievement_done=False
            )

            if metric == "wins":
                events = events.filter(
                    **{
                        f"score_{side}__gt": F(f"score_{other}")
                    }
                )

            elif metric == "challenge":
                events = events.filter(kind="challenge")

            events = list(
                events.select_related(f"user_{side}")
                .order_by("finalized_at", "source_event_id")[:limit]
            )

            for event in events:

                user = getattr(event, f"user_{side}")

                record_progress(
                    user=user,
                    definition_id=definition.pk,
                    event_key=str(event.source_event_id),
                    increment=1,
                )

                processed += 1

    return processed


class Command(BaseCommand):

    help = "Project achievements from authoritative applied match events."

    def add_arguments(self, parser):

        parser.add_argument(
            "--initialize",
            action="store_true",
        )

        parser.add_argument(
            "--limit",
            type=int,
            default=100,
        )

    @transaction.atomic
    def handle(self, *args, **options):

        limit = options["limit"]

        if not 1 <= limit <= 100:
            raise CommandError("Invalid batch limit")

        with connection.cursor() as cursor:

            cursor.execute(
                "SELECT pg_try_advisory_xact_lock(%s)",
                [LOCK_KEY],
            )

            if not cursor.fetchone()[0]:
                self.stdout.write("ACHIEVEMENT_WORKER_BUSY")
                return

        if options["initialize"]:
            seed_catalog()
            self.stdout.write("ACHIEVEMENT_CATALOG_READY")

        processed = drain_progress(limit)

        if processed or options["initialize"]:
            self.stdout.write(
                f"ACHIEVEMENT_EVENTS_APPLIED={processed}"
            )
