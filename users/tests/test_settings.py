from datetime import datetime, timedelta
from unittest.mock import patch

from django.conf import settings
from django.test import Client, TestCase, override_settings, RequestFactory
from django.urls import reverse

from authn.models.openid import OAuth2App, OAuth2AuthorizationCode, OAuth2Token
from authn.models.session import Session
from debug.utils_for_tests import create_approved_user, login
from users.views.settings import request_data


class TestUserSettingsViews(TestCase):
    def setUp(self):
        self.user = create_approved_user("settings_owner")
        self.other = create_approved_user("settings_other")
        self.client = Client()
        self.factory = RequestFactory()

    def test_non_owner_cannot_access_edit_notifications(self):
        login(self.client, self.other)

        response = self.client.get(reverse("edit_notifications", args=[self.user.slug]))

        self.assertEqual(response.status_code, 404)

    def test_edit_account_regenerate_changes_secret_hash(self):
        login(self.client, self.user)
        before = self.user.secret_hash

        response = self.client.post(reverse("edit_account", args=[self.user.slug]), data={"regenerate": "1"})

        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.secret_hash, before)

    def test_request_data_get_redirects_to_edit_data(self):
        login(self.client, self.user)

        response = self.client.get(reverse("request_user_data", args=[self.user.slug]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("edit_data", args=[self.user.slug]))

    @override_settings(DEBUG=False)
    @patch("users.views.settings.async_task")
    @patch("users.views.settings.DataRequests.register_archive_request")
    def test_request_data_post_enqueues_async_job(self, mock_register, mock_async_task):
        login(self.client, self.user)

        response = self.client.post(reverse("request_user_data", args=[self.user.slug]))

        self.assertEqual(response.status_code, 200)
        mock_register.assert_called_once_with(self.user)
        mock_async_task.assert_called_once()

    @patch("users.views.settings.settings.DEBUG", True)
    @patch("users.views.settings.generate_data_archive")
    @patch("users.views.settings.DataRequests.register_archive_request")
    def test_request_data_post_calls_sync_generator_in_debug(self, mock_register, mock_generate):
        request = self.factory.post(reverse("request_user_data", args=[self.user.slug]))
        request.me = self.user

        response = request_data(request, self.user.slug)
        self.assertEqual(response.status_code, 200)
        mock_register.assert_called_once_with(self.user)
        mock_generate.assert_called_once_with(self.user)


class TestUserSessionsSettings(TestCase):
    def setUp(self):
        self.user = create_approved_user("sessions_owner")
        self.other = create_approved_user("sessions_other")
        self.client = Client()

    def test_non_owner_cannot_access_sessions(self):
        login(self.client, self.other)

        response = self.client.get(reverse("edit_sessions", args=[self.user.slug]))

        self.assertEqual(response.status_code, 404)

    def test_deactivate_session_deletes_it(self):
        login(self.client, self.user)
        other_session = Session.create_for_user(self.user, ipaddress="198.51.100.20")

        response = self.client.post(
            reverse("deactivate_session", args=[self.user.slug, other_session.id])
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("edit_sessions", args=[self.user.slug]))
        self.assertFalse(Session.objects.filter(id=other_session.id).exists())
        self.assertTrue(Session.objects.filter(user=self.user).exists())

    def test_deactivate_current_session_logs_out(self):
        login(self.client, self.user)
        current = Session.objects.get(token=self.client.cookies["token"].value)

        response = self.client.post(
            reverse("deactivate_session", args=[self.user.slug, current.id])
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("index"))
        self.assertFalse(Session.objects.filter(id=current.id).exists())

    def test_cannot_deactivate_another_users_session(self):
        login(self.client, self.user)
        foreign = Session.create_for_user(self.other, ipaddress="192.0.2.1")

        response = self.client.post(
            reverse("deactivate_session", args=[self.user.slug, foreign.id])
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Session.objects.filter(id=foreign.id).exists())

    def test_deactivate_rejects_get(self):
        login(self.client, self.user)
        session = Session.objects.get(token=self.client.cookies["token"].value)

        response = self.client.get(
            reverse("deactivate_session", args=[self.user.slug, session.id])
        )

        self.assertEqual(response.status_code, 405)

    def test_deactivate_other_sessions_keeps_current(self):
        login(self.client, self.user)
        current = Session.objects.get(token=self.client.cookies["token"].value)
        other_a = Session.create_for_user(self.user, ipaddress="198.51.100.20")
        other_b = Session.create_for_user(self.user, ipaddress="203.0.113.10")

        response = self.client.post(reverse("deactivate_other_sessions", args=[self.user.slug]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("edit_sessions", args=[self.user.slug]))
        self.assertTrue(Session.objects.filter(id=current.id).exists())
        self.assertFalse(Session.objects.filter(id=other_a.id).exists())
        self.assertFalse(Session.objects.filter(id=other_b.id).exists())

    def test_deactivate_other_sessions_does_not_touch_another_user(self):
        login(self.client, self.user)
        foreign = Session.create_for_user(self.other, ipaddress="192.0.2.1")
        Session.create_for_user(self.user, ipaddress="198.51.100.20")

        response = self.client.post(reverse("deactivate_other_sessions", args=[self.user.slug]))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Session.objects.filter(id=foreign.id).exists())

    def test_non_owner_cannot_deactivate_other_sessions(self):
        login(self.client, self.other)

        response = self.client.post(reverse("deactivate_other_sessions", args=[self.user.slug]))

        self.assertEqual(response.status_code, 404)

    def test_deactivate_other_sessions_rejects_get(self):
        login(self.client, self.user)

        response = self.client.get(reverse("deactivate_other_sessions", args=[self.user.slug]))

        self.assertEqual(response.status_code, 405)


class TestAuthorizedApps(TestCase):
    def setUp(self):
        self.user = create_approved_user("app_user")
        self.other = create_approved_user("app_creator")
        self.app = OAuth2App.objects.create(name="Example app", owner=self.other)
        self.sessions = reverse("edit_sessions", args=[self.user.slug])
        self.revoke = reverse("revoke_app_access", args=[self.user.slug, self.app.id])
        self.token = OAuth2Token.objects.create(
            user=self.user, client_id=self.app.client_id, token_type="Bearer", access_token="first-token",
        )
        login(self.client, self.user)

    def test_latest_unrevoked_authorization_determines_access_status(self):
        expired = datetime.utcnow() - timedelta(seconds=settings.OPENID_JWT_EXPIRE_SECONDS + 1)
        OAuth2Token.objects.filter(id=self.token.id).update(issued_at=expired)
        page = self.client.get(self.sessions)
        self.assertContains(page, self.revoke)
        self.assertContains(page, "Доступ истёк")

        latest = OAuth2Token.objects.create(user=self.user, client_id=self.app.client_id, access_token="renewed")
        page = self.client.get(self.sessions)
        self.assertContains(page, self.revoke, count=1)
        self.assertNotContains(page, "Доступ истёк")

        OAuth2Token.objects.filter(id=latest.id).update(revoked=True)
        self.assertContains(self.client.get(self.sessions), "Доступ истёк")
        self.client.post(self.revoke)
        self.assertNotContains(self.client.get(self.sessions), self.app.name)

    def test_authorization_history_is_limited_to_120_days(self):
        token = OAuth2Token.objects.filter(id=self.token.id)
        now = datetime.utcnow()
        token.update(issued_at=now - timedelta(days=120) + timedelta(minutes=1))
        self.assertContains(self.client.get(self.sessions), self.app.name)
        token.update(issued_at=now - timedelta(days=120, seconds=1), refresh_token="refresh")
        self.assertNotContains(self.client.get(self.sessions), self.app.name)

    def test_revoke_clears_all_credentials_for_only_this_user_and_app(self):
        self.app.website = "https://example.com/app"
        self.app.save(update_fields=["website"])
        OAuth2Token.objects.create(user=self.user, client_id=self.app.client_id, access_token="second-token")
        other_user = OAuth2Token.objects.create(
            user=self.other, client_id=self.app.client_id, access_token="other-user",
        )
        other_app = OAuth2Token.objects.create(user=self.user, client_id="other-app", access_token="other-app")
        OAuth2AuthorizationCode.objects.create(user=self.user, client_id=self.app.client_id, code="pending")
        page = self.client.get(self.sessions)
        self.assertContains(page, self.revoke, count=1)
        self.assertContains(page, f'<a href="{self.app.website}">{self.app.name}</a>')
        self.assertContains(page, reverse("profile", args=[self.other.slug]))
        self.assertNotContains(page, self.token.access_token)
        api = reverse("api_profile", args=["me"])
        headers = {"Authorization": f"Bearer {self.token.access_token}"}
        self.assertEqual(self.client.get(api, headers=headers).status_code, 200)

        response = self.client.post(self.revoke)

        self.assertRedirects(response, self.sessions + "#apps", fetch_redirect_response=False)
        self.assertFalse(OAuth2AuthorizationCode.objects.filter(code="pending").exists())
        self.assertCountEqual(OAuth2Token.objects.all(), [other_user, other_app])
        self.assertEqual(self.client.get(api, headers=headers).status_code, 400)
        self.assertNotContains(self.client.get(self.sessions), self.app.name)

    def test_revoke_requires_csrf_token_from_sessions_page(self):
        client = Client(enforce_csrf_checks=True)
        login(client, self.user)
        client.get(self.sessions)
        self.assertEqual(client.post(self.revoke).status_code, 403)
        response = client.post(self.revoke, {"csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertEqual(response.status_code, 302)

    def test_other_user_and_get_cannot_revoke(self):
        self.assertEqual(self.client.get(self.revoke).status_code, 405)
        login(self.client, self.other)
        self.assertEqual(self.client.post(self.revoke).status_code, 404)
        self.assertTrue(OAuth2Token.objects.filter(id=self.token.id).exists())
