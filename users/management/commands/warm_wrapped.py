from datetime import datetime, timezone

from django.core.management import BaseCommand
from django.db import connection, transaction
from django_redis import get_redis_connection

from users.wrapped import SNAPSHOT, build_snapshot


class Command(BaseCommand):
    help = "Populate the shared 2026 Wrapped snapshot once, before starting web workers"

    def handle(self, *args, **options):
        redis = get_redis_connection("default")

        if redis.exists(SNAPSHOT):
            return

        with redis.lock(f"{SNAPSHOT}:lock", timeout=1800, blocking_timeout=30):
            if redis.exists(SNAPSHOT):
                return

            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")

                snapshot = build_snapshot(datetime.now(timezone.utc))

            # A single Redis command publishes the summary and every member's counters together.
            redis.hset(SNAPSHOT, mapping=snapshot)
            self.stdout.write(f"Wrapped snapshot ready for {len(snapshot) - 1} users.")
