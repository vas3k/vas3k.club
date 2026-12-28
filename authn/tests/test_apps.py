from datetime import datetime, timedelta

from bs4 import BeautifulSoup
from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from authn.models.openid import OAuth2App, OAuth2Token
from debug.utils_for_tests import create_approved_user, login


class TestAppList(TestCase):
    def test_counts_distinct_users_with_any_tokens_per_app(self):
        owner = create_approved_user("app_owner")
        other = create_approved_user("other_user")
        revoked = create_approved_user("revoked_user")
        login(self.client, owner)
        app = OAuth2App.objects.create(owner=owner, name="Demo")
        OAuth2App.objects.create(owner=owner, name="Empty")
        OAuth2App.objects.create(owner=other, name="Private app")

        for key, user in [("first", owner), ("second", owner), ("revoked", revoked), ("expired", other)]:
            OAuth2Token.objects.create(user=user, client_id=app.client_id, access_token=key, revoked=key == "revoked")

        OAuth2Token.objects.filter(access_token="expired").update(
            issued_at=datetime.utcnow() - timedelta(seconds=settings.OPENID_JWT_EXPIRE_SECONDS + 1),
        )

        response = self.client.get(reverse("apps"))
        cards = BeautifulSoup(response.content, "html.parser").select(".apps-list-item-name")
        self.assertCountEqual([card.get_text(" ", strip=True) for card in cards], ["Demo 3", "Empty 0"])
        self.assertNotContains(response, app.client_secret)
        self.assertNotContains(response, app.service_token)
