import re
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.test import Client, TestCase
from django.urls import reverse

from authn.models.openid import OAuth2App, OAuth2Token
from authn.models.session import Code, Session
from debug.utils_for_tests import create_approved_user, login
from posts.models.post import Post
from rooms.models import Room
from users.models.user import User


class TestCsrf(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.user = create_approved_user("csrf-user")

    @patch("authn.views.email.async_task")
    def test_login_rotates_token_and_logout_requires_new_token(self, enqueue):
        page = self.client.get(reverse("login"))
        url = reverse("email_login")
        form = BeautifulSoup(page.content, "html.parser").select_one(f'form[action="{url}"]')
        token = form.select_one('[name="csrfmiddlewaretoken"]')["value"]
        data = {"email_or_login": self.user.email}
        rejected = self.client.post(url, data)
        self.assertTemplateUsed(rejected, "error.html")
        self.assertContains(rejected, "Обновите страницу", status_code=403)
        enqueue.assert_not_called()

        data["csrfmiddlewaretoken"] = token
        self.assertEqual(self.client.post(url, data).status_code, 200)
        code = Code.objects.get(recipient=self.user.email)
        response = self.client.get(reverse("email_login_code"), {"email": self.user.email, "code": code.code})
        self.assertEqual(response.status_code, 302)
        session = Session.objects.get(token=self.client.cookies["token"].value)
        self.assertEqual(session.user, self.user)

        url = reverse("logout")
        self.assertEqual(self.client.post(url, {"csrfmiddlewaretoken": token}).status_code, 403)
        page = self.client.get(reverse("profile", args=[self.user.slug]))
        form = BeautifulSoup(page.content, "html.parser").select_one(".footer-logout")
        data = {"csrfmiddlewaretoken": form.select_one('[name="csrfmiddlewaretoken"]')["value"]}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertFalse(Session.objects.filter(token=session.token).exists())

    @patch("users.views.intro.async_task")
    def test_new_member_can_submit_intro_for_review(self, enqueue):
        self.user.moderation_status = User.MODERATION_STATUS_INTRO
        self.user.save()
        login(self.client, self.user)
        url = reverse("intro")
        page = self.client.get(url)
        form = BeautifulSoup(page.content, "html.parser").select_one(".intro-form")
        data = {
            "slug": self.user.slug, "full_name": "Анна Иванова", "email": self.user.email,
            "city": "Берлин", "country": "Германия", "company": "Club", "position": "Developer",
            "bio": "Живу в Берлине", "intro": "Пишу про разработку и путешествия. " * 23,
            "email_digest_type": User.EMAIL_DIGEST_TYPE_DAILY, "privacy_policy_accepted": "on",
        }
        self.assertEqual(self.client.post(url, data).status_code, 403)
        self.assertIsNone(Post.get_user_intro(self.user))
        enqueue.assert_not_called()

        data["csrfmiddlewaretoken"] = form.select_one('[name="csrfmiddlewaretoken"]')["value"]
        self.assertRedirects(self.client.post(url, data), reverse("on_review"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.moderation_status, User.MODERATION_STATUS_ON_REVIEW)
        self.assertFalse(self.user.geo.get("precise"))
        self.assertEqual(Post.get_user_intro(self.user).visibility, Post.VISIBILITY_DRAFT)
        enqueue.assert_called_once()

    def test_browser_api_requires_header_for_writes(self):
        login(self.client, self.user)
        room = Room.objects.create(slug="csrf", title="CSRF")
        url = reverse("toggle_room_subscription", args=[room.slug])
        page = self.client.get(reverse("profile", args=[self.user.slug]))
        token = re.search(r'window.csrfToken = "(\w+)"', page.content.decode())[1]
        self.assertEqual(self.client.get(url).status_code, 200)

        for method, subscribed in [(self.client.post, True), (self.client.delete, False)]:
            rejected = method(url)
            self.assertEqual(rejected.status_code, 403)
            self.assertEqual(rejected.json()["error"]["code"], "csrf")
            response = method(url, headers={"X-CSRFToken": token})
            self.assertEqual(response.json()["is_subscribed"], subscribed)

    def test_ajax_action_returns_json_without_logging_out(self):
        login(self.client, self.user)
        response = self.client.post(reverse("logout"), headers={"Accept": "application/json"})
        self.assertEqual(response.status_code, 403)
        self.assertIn("Обновите страницу", response.json()["error"]["message"])
        self.assertTrue(Session.objects.filter(user=self.user).exists())

    def test_api_replaces_malformed_csrf_cookie(self):
        login(self.client, self.user)
        self.client.cookies["csrftoken"] = "invalid"
        response = self.client.get(reverse("api_profile", args=["me"]))
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.cookies["csrftoken"].value, "invalid")

    def test_api_accepts_verified_tokens_without_browser_session(self):
        room = Room.objects.create(slug="csrf", title="CSRF")
        url = reverse("toggle_room_subscription", args=[room.slug])
        app = OAuth2App.objects.create(name="Test client", owner=self.user, scope="openid")
        token = OAuth2Token.objects.create(
            user=self.user, client_id=app.client_id, token_type="Bearer", scope="openid",
            access_token="test-access", refresh_token="test-refresh", expires_in=3600,
        )
        response = self.client.post(url, headers={"Authorization": f"Bearer {token.access_token}"})
        self.assertTrue(response.json()["is_subscribed"])
        response = self.client.delete(url, headers={"X-Service-Token": app.service_token})
        self.assertFalse(response.json()["is_subscribed"])

    def test_oauth_consent_requires_csrf_but_client_endpoints_use_oauth(self):
        login(self.client, self.user)
        self.assertEqual(self.client.post(reverse("openid_authorize"), {"confirmed": "true"}).status_code, 403)

        for name in ("openid_issue_token", "openid_revoke_token"):
            response = self.client.post(reverse(name), secure=True)
            self.assertIn("error", response.json())
