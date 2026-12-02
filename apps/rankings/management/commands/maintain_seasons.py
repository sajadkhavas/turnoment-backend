from django.core.management.base import BaseCommand

from apps.rankings.season_engine import maintain_seasons


class Command(BaseCommand):

    help = "Maintain the continuous competitive season calendar."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):

        result = maintain_seasons(
            dry_run=options["dry_run"],
        )

        self.stdout.write(str(result))
        self.stdout.write("SEASON_MAINTENANCE_OK")
