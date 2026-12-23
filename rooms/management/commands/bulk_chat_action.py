from django.core.management import BaseCommand, CommandError
from django.db.models import Q

from rooms.helpers import ban_user_in_all_chats, print_user_in_all_chats, unban_user_in_all_chats
from users.models.user import User


class Command(BaseCommand):
    help = "Permanently ban, unban or list memberships across Telegram rooms"

    def add_arguments(self, parser):
        targets = parser.add_mutually_exclusive_group(required=True)
        targets.add_argument("--users", help="Comma-separated Club slugs or emails")
        targets.add_argument("--telegram-ids", help="Comma-separated Telegram user IDs")
        parser.add_argument("--action", required=True, help="ban, unban or list")

    def handle(self, *args, **options):
        action = options["action"]
        if options["telegram_ids"] is not None:
            telegram_ids = [value.strip() for value in options["telegram_ids"].split(",")]

            if any(not value.isascii() or not value.isdigit() or value.startswith("0") for value in telegram_ids):
                raise CommandError("Expected comma-separated positive Telegram user IDs")
            targets = [User(telegram_id=value) for value in telegram_ids]
        else:
            identifiers = [value.strip() for value in options["users"].split(",")]
            users = User.objects.filter(Q(email__in=identifiers) | Q(slug__in=identifiers))
            by_slug = {user.slug: user for user in users}
            by_email = {user.email: user for user in users}
            targets = []

            for identifier in identifiers:
                user = by_email.get(identifier) or by_slug.get(identifier)

                if not user:
                    self.stderr.write(f"No such user: {identifier}")
                elif not user.telegram_id:
                    self.stderr.write(f"No Telegram ID for {user.slug}")
                else:
                    targets.append(user)

        for user in targets:
            if action == "ban":
                ban_user_in_all_chats(user, is_permanent=True)
            elif action == "unban":
                unban_user_in_all_chats(user)
            elif action == "list":
                if options["telegram_ids"] is not None:
                    self.stdout.write(f"Telegram ID {user.telegram_id}")

                print_user_in_all_chats(user)
            else:
                self.stderr.write(f"Wrong action: {action}")

        self.stdout.write("Done 🥙")
