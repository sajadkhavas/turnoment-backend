import time

from django.core.management.base import BaseCommand, CommandError

from apps.notifications.delivery import dispatch_one
from apps.rankings.services import drain_b08_events


class Command(BaseCommand):
    help = "Process durable ranking events and queued player deliveries."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--interval", type=int, default=5)

    def handle(self, *args, **options):
        while True:
            failed = False
            try:
                count = drain_b08_events(limit=100)
                if count:
                    self.stdout.write(f"Applied ranking events: {count}")
            except Exception as exc:
                failed = True
                self.stderr.write(f"Ranking drain failed ({type(exc).__name__}); events retained")
            try:
                for _ in range(100):
                    if not dispatch_one():
                        break
            except Exception as exc:
                failed = True
                self.stderr.write(f"Delivery drain failed ({type(exc).__name__}); queue retained")
            if options["once"]:
                if failed:
                    raise CommandError("Player event processing incomplete; inspect worker health")
                return
            time.sleep(max(1, options["interval"]))
