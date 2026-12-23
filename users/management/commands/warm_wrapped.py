import fcntl
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.db import connection, transaction

from users import wrapped


class Command(BaseCommand):
    help = "Prepare the Club-wide 2026 Wrapped statistics once"

    def add_arguments(self, parser):
        parser.add_argument("--background", action="store_true")
        parser.add_argument("--lock-fd", type=int, help="Inherited warmup lock descriptor")

    def handle(self, *args, **options):
        snapshot = wrapped.SNAPSHOT

        if snapshot.exists():
            return

        descriptor = options["lock_fd"]

        if descriptor is None:
            descriptor = os.open(snapshot.with_suffix(".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)

        with os.fdopen(descriptor, "r+b") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return

            if snapshot.exists():
                return

            if options["background"]:
                # Avoid launching a new process on every poll after a failed start.
                state = os.fstat(descriptor)

                if state.st_size and time.time() - state.st_mtime < 60:
                    raise CommandError("Wrapped warmup failed recently")

                lock.write(b"1")
                lock.flush()
                process = subprocess.Popen(
                    [sys.executable, os.path.join(settings.BASE_DIR, "manage.py"),
                     "warm_wrapped", "--lock-fd", str(descriptor)],
                    pass_fds=(descriptor,), start_new_session=True,
                )
                Thread(target=process.wait, daemon=True).start()
                return

            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")

                summary = wrapped.build_snapshot(datetime.now(timezone.utc))

            with TemporaryDirectory(dir=snapshot.parent) as directory:
                output = Path(directory) / snapshot.name

                with output.open("w") as stream:
                    os.fchmod(stream.fileno(), 0o600)
                    json.dump(summary, stream, separators=(",", ":"))

                output.replace(snapshot)

            lock.truncate(0)
            self.stdout.write("Wrapped snapshot ready.")
