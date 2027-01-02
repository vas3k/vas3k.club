from datetime import timedelta
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.test import Client, TestCase
from django.urls import reverse

from debug.utils_for_tests import create_approved_user, login
from invites.models import Invite
from users.models.user import User


class GodmodeCsrfTest(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.admin = create_approved_user("admin", roles=[User.ROLE_GOD])
        login(self.client, self.admin)

    def test_admin_writes_require_csrf(self):
        for name, args in [
            ("godmode_create_model", ["settings"]),
            ("godmode_edit_model", ["settings", "test"]),
            ("godmode_delete_model", ["settings", "test"]),
            ("godmode_show_page", ["invite"]),
            ("godmode_generate_invite_code", []),
        ]:
            with self.subTest(view=name):
                self.assertEqual(self.client.post(reverse(name, args=args)).status_code, 403)

    @patch("godmode.actions.user_prolong.send_telegram_message")
    def test_action_requires_token_and_matching_origin(self, notify):
        member = create_approved_user("member")
        before = member.membership_expires_at
        url = reverse("godmode_action", args=["users", member.id, "prolong"])
        login(self.client, create_approved_user("csrf_moderator", roles=[User.ROLE_MODERATOR]))
        page = self.client.get(url, secure=True)
        token = BeautifulSoup(page.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
        data = {"add_membership_days": 1}
        self.assertEqual(self.client.post(url, data).status_code, 403)
        data["csrfmiddlewaretoken"] = token
        response = self.client.post(url, data, secure=True, HTTP_ORIGIN="https://other.example")
        self.assertEqual(response.status_code, 403)
        member.refresh_from_db()
        self.assertEqual(member.membership_expires_at, before)
        notify.assert_not_called()

        response = self.client.post(url, data, secure=True, HTTP_ORIGIN="https://testserver")
        self.assertEqual(response.status_code, 200)
        member.refresh_from_db()
        self.assertEqual(member.membership_expires_at, before + timedelta(days=1))
        notify.assert_called_once()

        login(self.client, member)
        response = self.client.post(url, data, secure=True, HTTP_ORIGIN="https://testserver")
        self.assertEqual(response.status_code, 400)
        member.refresh_from_db()
        self.assertEqual(member.membership_expires_at, before + timedelta(days=1))
        notify.assert_called_once()

    def test_invite_form_issues_a_usable_token(self):
        page = self.client.get(reverse("invites"))
        url = reverse("godmode_generate_invite_code")
        token = BeautifulSoup(page.content, "html.parser").select_one(
            f'form[action="{url}"] [name="csrfmiddlewaretoken"]'
        )["value"]
        response = self.client.post(url, {"csrfmiddlewaretoken": token})
        self.assertRedirects(response, reverse("invites"))
        self.assertEqual(Invite.objects.filter(user=self.admin).count(), 1)
