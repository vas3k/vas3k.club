import hashlib
import hmac
import json
from unittest.mock import patch

from django.conf import settings
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from authn.models.openid import OAuth2App, OAuth2Token
from club.exceptions import NotFound
from debug.utils_for_tests import create_approved_user, login
from notifications.helpers import generate_notification_token
from users.models.user import User


def _telegram_hash(data, token):
    payload = dict(data)
    payload.pop("hash", None)
    check_string = "\n".join(sorted([f"{k}={v}" for k, v in payload.items()]))
    secret_key = hashlib.sha256(token.encode()).digest()
    return hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()


@override_settings(TELEGRAM_TOKEN="test-telegram-token")
class TestNotificationViews(TestCase):
    def setUp(self):
        self.user = create_approved_user("notify_user", is_email_verified=False, is_email_unsubscribed=False)
        self.client = Client()

    def test_email_confirm_accepts_signed_token(self):
        secret = generate_notification_token(self.user)
        url = reverse("email_confirm", args=[self.user.id, secret])
        self.assertNotIn(self.user.secret_hash, secret)
        self.assertNotIn(self.user.secret_hash, url)

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_email_verified)

    def test_email_confirm_rejects_secret_hash(self):
        response = self.client.get(reverse("email_confirm", args=[self.user.id, self.user.secret_hash]))
        self.assertEqual(response.status_code, 404)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_verified)

    def test_email_confirm_rejects_another_users_token(self):
        other = create_approved_user("notify_other")
        response = self.client.get(
            reverse("email_confirm", args=[self.user.id, generate_notification_token(other)])
        )
        self.assertEqual(response.status_code, 404)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_verified)

    def test_email_unsubscribe_sets_flags(self):
        secret = generate_notification_token(self.user)
        url = reverse("email_unsubscribe", args=[self.user.id, secret])
        self.assertNotIn(self.user.secret_hash, secret)
        self.assertNotIn(self.user.secret_hash, url)

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_email_unsubscribed)
        self.assertEqual(self.user.email_digest_type, User.EMAIL_DIGEST_TYPE_NOPE)

    def test_email_unsubscribe_rejects_secret_hash(self):
        response = self.client.get(reverse("email_unsubscribe", args=[self.user.id, self.user.secret_hash]))
        self.assertEqual(response.status_code, 404)

    def test_email_unsubscribe_rejects_another_users_token(self):
        other = create_approved_user("notify_unsub_other")
        response = self.client.get(
            reverse("email_unsubscribe", args=[self.user.id, generate_notification_token(other)])
        )
        self.assertEqual(response.status_code, 404)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_unsubscribed)

    def test_email_digest_switch_to_daily_resets_unsubscribed(self):
        self.user.is_email_unsubscribed = True
        self.user.email_digest_type = User.EMAIL_DIGEST_TYPE_NOPE
        self.user.save(update_fields=["is_email_unsubscribed", "email_digest_type"])

        secret = generate_notification_token(self.user)
        url = reverse("email_digest_switch", args=[User.EMAIL_DIGEST_TYPE_DAILY, self.user.id, secret])
        self.assertNotIn(self.user.secret_hash, secret)
        self.assertNotIn(self.user.secret_hash, url)

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_unsubscribed)
        self.assertEqual(self.user.email_digest_type, User.EMAIL_DIGEST_TYPE_DAILY)

    def test_email_digest_switch_invalid_type_returns_404(self):
        response = self.client.get(
            reverse("email_digest_switch", args=["invalid", self.user.id, generate_notification_token(self.user)])
        )
        self.assertEqual(response.status_code, 404)

    def test_link_telegram_requires_session_cookie_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        login(client, self.user)
        client.get(reverse("edit_bot", args=[self.user.slug]))
        csrf = client.cookies[settings.CSRF_COOKIE_NAME].value
        url = reverse("link_telegram")
        payload = {
            "id": "123456",
            "username": "teleuser",
            "first_name": "Test",
            "last_name": "User",
        }
        payload["hash"] = _telegram_hash(payload, settings.TELEGRAM_TOKEN)

        rejected = client.post(url, payload, content_type="application/json")
        self.assertEqual(rejected.status_code, 403)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.telegram_id)

        cookie = client.cookies.pop("token")
        response = client.post(
            url, payload, content_type="application/json", headers={"X-CSRFToken": csrf},
            query_params={"token": cookie.value},
        )
        self.assertEqual(response.json()["error"]["code"], "api-access-denied")
        self.user.refresh_from_db()
        self.assertIsNone(self.user.telegram_id)

        client.cookies["token"] = cookie.value
        response = client.post(url, payload, content_type="application/json", headers={"X-CSRFToken": csrf})
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.telegram_id, "123456")
        self.assertEqual(self.user.telegram_data["username"], "teleuser")

    def test_link_telegram_rejects_app_tokens_even_with_a_session(self):
        client = Client(enforce_csrf_checks=True)
        self.user.telegram_id = "111"
        self.user.telegram_data = {"id": "111"}
        self.user.save()
        app = OAuth2App.objects.create(name="Test client", owner=self.user, scope="openid")
        token = OAuth2Token.objects.create(
            user=self.user, client_id=app.client_id, token_type="Bearer", scope="openid",
            access_token="test-access", refresh_token="test-refresh", expires_in=3600,
        )
        payload = {"id": "222"}
        payload["hash"] = _telegram_hash(payload, settings.TELEGRAM_TOKEN)

        for session in (False, True):
            if session:
                login(client, self.user)

            for headers in ({"Authorization": f"Bearer {token.access_token}"}, {"X-Service-Token": app.service_token}):
                with self.subTest(session=session, header=next(iter(headers))):
                    response = client.post(
                        reverse("link_telegram"), payload, content_type="application/json", headers=headers,
                    )
                    self.assertEqual(response.json()["error"]["code"], "api-access-denied")
                    self.user.refresh_from_db()
                    self.assertEqual(self.user.telegram_id, "111")
                    self.assertEqual(self.user.telegram_data, {"id": "111"})

    def test_link_telegram_invalid_signature_is_forbidden(self):
        login(self.client, self.user)
        payload = {
            "id": "123456",
            "username": "teleuser",
            "hash": "invalid",
        }

        response = self.client.post(
            reverse("link_telegram"),
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)

    def test_link_telegram_malformed_json_returns_400(self):
        login(self.client, self.user)

        response = self.client.post(
            reverse("link_telegram"),
            data="{broken json",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)

    def test_link_telegram_empty_body_returns_400(self):
        login(self.client, self.user)

        response = self.client.post(
            reverse("link_telegram"),
            data="",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)

    def test_render_weekly_digest_returns_html(self):
        with patch("notifications.views.generate_weekly_digest", return_value=("<h1>Digest</h1>", None)):
            response = self.client.get(reverse("render_weekly_digest"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("Digest", response.content.decode())

    def test_render_weekly_digest_404_when_not_found(self):
        with patch("notifications.views.generate_weekly_digest", side_effect=NotFound()):
            response = self.client.get(reverse("render_weekly_digest"))

        self.assertEqual(response.status_code, 404)

    def test_welcome_email_does_not_leak_secret_hash(self):
        from notifications.email.users import send_welcome_drink

        with patch("notifications.email.users.send_transactional_email") as mock_send:
            send_welcome_drink(self.user)

        html = mock_send.call_args.kwargs["html"]
        self.assertNotIn(self.user.secret_hash, html)
        self.assertIn(str(self.user.id), html)
