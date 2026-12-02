from django.core.management.base import BaseCommand
from django.db import connection, transaction

from apps.achievements.honors import (
    official_podium,
    project_honors,
    tournaments,
)


class Command(BaseCommand):
    help = "Project verified official tournament honors."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):

        if options["dry_run"]:

            with transaction.atomic():

                with connection.cursor() as cursor:
                    cursor.execute("SET TRANSACTION READ ONLY")

                count = 0

                for tournament in tournaments():

                    for place, reg in official_podium(tournament):

                        self.stdout.write(
                            f"PODIUM: {tournament.pk} "
                            f"PLAYER={reg.user_id} PLACE={place}"
                        )

                        count += 1

                self.stdout.write(f"VERIFIED_PODIUMS={count}")
                self.stdout.write("HONORS_DRY_RUN_OK")

            return

        created = project_honors()

        self.stdout.write(f"NEW_HONORS={created}")
        self.stdout.write("HONORS_PROJECTION_OK")
