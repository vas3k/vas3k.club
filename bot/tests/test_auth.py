import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bs4 import BeautifulSoup
from django.conf import settings
from django.test import TransactionTestCase
from django.urls import reverse

from bot.handlers.auth import command_auth
from debug.utils_for_tests import create_approved_user, login
from users.models.user import User


class TestBotLinking(TransactionTestCase):
    def test_connect_from_intro(self):
        user = create_approved_user("bot_intro", moderation_status=User.MODERATION_STATUS_INTRO)
        self.check_link(user, reverse("intro"))

    def test_reconnect_from_settings(self):
        user = create_approved_user("bot_settings", telegram_id="111")
        self.check_link(user, reverse("edit_bot", args=[user.slug]))

    @patch.dict("os.environ", {"DJANGO_ALLOW_ASYNC_UNSAFE": "true"})
    def check_link(self, user, url):
        login(self.client, user)
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        link = BeautifulSoup(page.content, "html.parser").select_one(".club-bot-actions a")
        self.assertEqual(link["href"], f"{settings.TELEGRAM_BOT_URL}?start={user.secret_hash}")

        update = SimpleNamespace(
            message=SimpleNamespace(text=f"/start {user.secret_hash}", delete=AsyncMock()),
            effective_chat=SimpleNamespace(send_message=AsyncMock()),
            effective_user=SimpleNamespace(
                id=123, username="member", first_name="Test", last_name="User", language_code="ru",
            ),
        )
        asyncio.run(command_auth(update, None))
        user.refresh_from_db()
        self.assertEqual(user.telegram_id, "123")
