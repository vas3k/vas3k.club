from bs4 import BeautifulSoup
from django.test import TestCase
from django.urls import reverse

from debug.utils_for_tests import create_approved_user, login
from users.models.user import User


class GodmodeFilterTests(TestCase):
    def setUp(self):
        self.url = reverse("godmode_list_model", args=["users"])
        self.member = create_approved_user("filter_target", secret_hash="hidden-test-marker")

    def test_hidden_fields_are_unavailable_to_every_list_role(self):
        for role in (User.ROLE_CURATOR, User.ROLE_MODERATOR, User.ROLE_GOD):
            with self.subTest(role=role):
                login(self.client, create_approved_user(f"filter_{role}", roles=[role]))
                page = self.client.get(self.url)
                self.assertEqual(page.status_code, 200)
                options = BeautifulSoup(page.content, "html.parser").select('select[name="filter_field"] option')
                fields = {option["value"] for option in options}
                self.assertIn("slug", fields)
                self.assertNotIn("secret_hash", fields)

                for field in ("", "any"):
                    result = self.client.get(self.url, {"filter_field": field, "filter_value": self.member.secret_hash})
                    self.assertEqual(result.context["items"].paginator.count, 0)

                for params in [
                    {"filter_field": "secret_hash", "filter_operator": "contains", "filter_value": "test"},
                    {"sort_field": "secret_hash", "sort_direction": "asc"},
                ]:
                    self.assertEqual(self.client.get(self.url, params).status_code, 400)

    def test_only_direct_columns_are_allowed(self):
        login(self.client, create_approved_user("filter_admin", roles=[User.ROLE_GOD]))
        posts = reverse("godmode_list_model", args=["posts"])
        self.assertEqual(self.client.get(posts, {
            "filter_field": "author__slug", "filter_operator": "=", "filter_value": self.member.slug,
        }).status_code, 400)
        result = self.client.get(posts, {"sort_field": "author__slug", "sort_direction": "desc"})
        self.assertEqual(result.status_code, 400)

    def test_visible_fields_still_support_search_and_sorting(self):
        login(self.client, create_approved_user("filter_staff", roles=[User.ROLE_MODERATOR]))
        other = create_approved_user("filter_target_z")

        for field in ("slug", ""):
            response = self.client.get(self.url, {
                "filter_field": field, "filter_operator": "starts_with", "filter_value": "FILTER_TARGET",
                "sort_field": "slug", "sort_direction": "desc",
            })
            self.assertEqual(list(response.context["items"]), [other, self.member])
