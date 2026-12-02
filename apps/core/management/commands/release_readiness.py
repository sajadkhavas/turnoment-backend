"""Read-only readiness evidence; never activates providers, workers or migrations."""

import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone


class Command(BaseCommand):
    help = "Read-only database, cache, migration, season and delivery readiness report."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true")

    def handle(self, *args, **options):
        from apps.notifications.models import NotificationDelivery
        from apps.rankings.models import Season

        checks = {}
        try:
            connection.ensure_connection()
            checks["database"] = connection.vendor == "postgresql"
            executor = MigrationExecutor(connection)
            checks["migrations"] = not executor.migration_plan(executor.loader.graph.leaf_nodes())
            now = timezone.now()
            checks["published_current_season"] = (
                Season.objects.filter(
                    is_published=True, starts_at__lte=now, ends_at__gt=now
                ).count()
                == 1
            )
            checks["no_failed_deliveries"] = not NotificationDelivery.objects.filter(
                state="failed"
            ).exists()
        except Exception:
            checks["database_checks"] = False
        try:
            # PING does not mutate shared cache or reveal its URL/credentials.
            import redis

            checks["redis"] = bool(
                redis.Redis.from_url(
                    settings.REDIS_URL, socket_connect_timeout=3, socket_timeout=3
                ).ping()
            )
        except Exception:
            checks["redis"] = False
        checks["production_settings"] = (
            not settings.DEBUG
            and settings.SESSION_COOKIE_SECURE
            and settings.CSRF_COOKIE_SECURE
            and settings.SECURE_SSL_REDIRECT
        )
        checks["configured_production_otp"] = not settings.OTP_SENDER_BACKEND.endswith(
            ("DisabledOtpSender", "ConsoleOtpSender", "MemoryOtpSender")
        )
        # Worker liveness and gateway settlement require external acceptance. Configuration
        # cannot prove either, so this command never labels the release as deploy-ready.
        self.stdout.write(
            json.dumps(
                {
                    "checks": checks,
                    "external_acceptance_required": [
                        "worker_liveness",
                        "browser_roles_and_workflows",
                        "gateway_real_transaction",
                        "sms_real_delivery",
                        "backup_restore",
                        "public_https_health",
                    ],
                },
                sort_keys=True,
            )
        )
        if options["strict"] and not all(checks.values()):
            raise CommandError("Release checks incomplete; no changes were made")
