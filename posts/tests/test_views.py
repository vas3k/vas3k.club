import itertools
import json
from datetime import datetime, timedelta
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import reverse
from django.test import TestCase

from debug.helpers import HelperClient
from users.models.user import User
from posts.models.post import Post
from posts.templatetags.posts import link_icon, link_summary
from posts.forms.compose import PostLinkForm, PostRequestForm, PostTextForm
from rooms.models import Room
from tags.models import Tag

class ModelCreator:
    _exist_posts = 0
    _exist_users = 0

    def create_post(self, **kwargs):
        self._exist_posts += 1
        return Post.objects.create(
            type=kwargs.pop("type", Post.TYPE_POST),
            slug='test_{}'.format(self._exist_posts),
            title='title_{}'.format(self._exist_posts),
            author=self.create_user(),
            visibility=Post.VISIBILITY_EVERYWHERE,
            **kwargs,
        )

    def create_user(self):
        self._exist_users += 1
        return User.objects.create(
            email="testemail_{}@xx.com".format(self._exist_users),
            membership_started_at=datetime.now() - timedelta(days=5),
            membership_expires_at=datetime.now() + timedelta(days=5),
            moderation_status=User.MODERATION_STATUS_APPROVED,
            slug="ujlbu4_{}".format(self._exist_users),
        )

class TestPostViews(TestCase):
    def setUp(self):
        self.creator = ModelCreator()
        self.user = self.creator.create_user()

    def test_show_post(self):
        post = self.creator.create_post(
            is_public=True,
        )
        for user in [None, self.user]:
            client = self._authorized_client(user)

            response = client.get(self._post_url(post))

            self.assertContains(response=response, text='', status_code=200)

    def test_show_draft_post(self):
        '''
        Is regression test for #545.

        https://github.com/vas3k/vas3k.club/issues/545
        '''
        scenarios = itertools.product([None, self.user], [True, False])
        for user, post_is_public in scenarios:
            post = self.creator.create_post(
                is_public=post_is_public,
            )
            post.visibility = Post.VISIBILITY_DRAFT
            post.save()

            client = self._authorized_client(user)

            response = client.get(self._post_url(post))

            self.assertContains(response=response, text='', status_code=404)
            # Post title should not be shown
            assert (
                post.title not in str(response.content)
            )

    def test_moderator_edit_keeps_actual_author_out_of_initial_coauthors(self):
        post = self.creator.create_post(coauthors=[])
        post.coauthors = [post.author.slug]
        post.save(update_fields=["coauthors"])
        self.user.roles = [User.ROLE_MODERATOR]
        self.user.save(update_fields=["roles"])
        client = self._authorized_client(self.user)
        response = client.get(reverse("edit_post", args=[post.slug]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].instance.author_id, post.author_id)
        self.assertFalse(response.context["form"]["coauthors"].value())

    def test_moderated_room_post_stays_in_room_on_edit(self):
        room = Room.objects.create(slug="books", title="Books", is_visible=True, is_open_for_posting=True)
        for status in (Post.MODERATION_APPROVED, Post.MODERATION_FORGIVEN):
            post = self.creator.create_post(room=room, is_room_only=True, moderation_status=status)
            data = {"title": post.title, "text": "Updated", "room": room.slug, "is_public": "False"}
            form = PostTextForm(data={**data, "is_room_only": "on"}, instance=post)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertIn("is_room_only", PostTextForm(data=data, instance=post).errors)

    def test_invalid_post_does_not_create_collectible_tags(self):
        client = self._authorized_client(self.user)
        url = reverse("compose_type", args=[Post.TYPE_POST])
        data = {"is_public": "False", "text": "Draft", "collectible_tag_code": "🌷 Books"}
        for tag in ("🌷 " + "a" * 75, "🌷 " + "щ" * 15, "🌷   "):
            with self.subTest(tag=tag):
                response = client.post(url, {**data, "title": "Title", "collectible_tag_code": tag})
                self.assertIn("collectible_tag_code", response.context["form"].errors)

        self.assertIn("title", client.post(url, data).context["form"].errors)
        self.assertFalse(Tag.objects.filter(name="🌷 Books").exists())
        self.assertEqual(client.post(url, {**data, "title": "Title"}).status_code, 302)
        post = Post.objects.get(author=self.user)
        self.assertEqual(Tag.objects.get(code=post.collectible_tag_code).name, "🌷 Books")

    def test_event_reports_invalid_date_alongside_missing_fields(self):
        response = self._authorized_client(self.user).post(
            reverse("compose_type", args=[Post.TYPE_EVENT]), {"event_month": "2", "event_day": "31"},
        )
        errors = response.context["form"].errors
        self.assertIn("event_day", errors)
        self.assertIn("event_location", errors)
        self.assertIn("is_public", errors)

    def test_room_only_requires_a_room(self):
        data = {"title": "Title", "text": "Text", "is_room_only": "on"}
        self.assertIn("is_room_only", PostTextForm(data=data).errors)

    def test_hidden_post_without_room_stays_off_feed(self):
        post = self.creator.create_post(is_room_only=True, moderation_status=Post.MODERATION_APPROVED)
        form = PostTextForm({"title": post.title, "text": "Updated", "is_public": "False"}, instance=post)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        post.refresh_from_db()
        self.assertTrue(post.is_room_only)
        self.assertIsNone(post.room_id)

    def test_missing_pickers_preserve_post_settings_but_empty_values_clear_them(self):
        room = Room.objects.create(slug="books", title="Books")
        post = self.creator.create_post(room=room, is_room_only=True, collectible_tag_code="books")
        data = {"title": post.title, "text": "Updated", "is_public": "False"}

        for fields, expected in [
            ({}, ("books", True, "books")),
            ({"room": "", "collectible_tag_code": ""}, (None, False, None)),
        ]:
            form = PostTextForm({**data, **fields}, instance=post)
            self.assertTrue(form.is_valid(), form.errors)
            form.save()
            post.refresh_from_db()
            self.assertEqual((post.room_id, post.is_room_only, post.collectible_tag_code), expected)

    def test_missing_coauthors_preserves_access_but_empty_selection_removes_it(self):
        post = self.creator.create_post(coauthors=[self.user.slug])
        data = {"title": post.title, "text": "Updated", "is_public": "False"}
        invalid = PostTextForm({**data, "text": ""}, instance=post)
        self.assertFalse(invalid.is_valid())
        self.assertEqual(invalid["coauthors"].data, self.user.slug)

        for fields, expected in [({}, [self.user.slug]), ({"coauthors": ""}, [])]:
            form = PostTextForm({**data, **fields}, instance=post)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual("coauthors" in form.changed_data, bool(fields))
            form.save()
            post.refresh_from_db()
            self.assertEqual(post.coauthors, expected)

    def test_link_validation_error_restores_preview_only_for_links(self):
        client = self._authorized_client(self.user)
        data = {"url": "https://example.org/", "preview_title": "Original", "preview_image": "invalid"}
        response = client.post(reverse("compose_type", args=[Post.TYPE_LINK]), data)
        self.assertIn("title", response.context["form"].errors)
        island = BeautifulSoup(response.content, "html.parser").select_one('[data-island="LinkPreview"]')
        self.assertEqual(json.loads(island["data-props"])["initialPreview"], {"title": "Original"})

        project = client.get(reverse("compose_type", args=[Post.TYPE_PROJECT]))
        self.assertNotContains(project, 'data-island="LinkPreview"')

    @patch("requests.sessions.Session.request", side_effect=AssertionError("Unexpected HTTP request"))
    def test_link_saves_browser_preview_without_fetching(self, request):
        form = PostLinkForm({
            "url": "https://example.org/article", "title": "My title", "text": "Summary", "is_public": "False",
            "preview_title": "Original <title>", "preview_description": "Description",
            "preview_image": "https://example.org/cover.jpg",
        })
        self.assertTrue(form.is_valid(), form.errors)
        post = form.save(commit=False)
        post.type = Post.TYPE_LINK
        post.author = self.user
        post.save()
        post.refresh_from_db()
        self.assertEqual(post.title, "My title")
        self.assertEqual(post.metadata, {
            "title": "Original <title>", "description": "Description", "image": "https://example.org/cover.jpg",
        })
        html = link_summary(post)
        self.assertIn("Original &lt;title&gt;", html)
        self.assertIn("https://example.org/cover.jpg", html)
        request.assert_not_called()

    def test_link_edit_preserves_legacy_preview_until_url_changes(self):
        metadata = {
            "url": "https://old.example.org/", "title": "Original", "image": "https://old.example.org/img",
            "favicon": "https://old.example.org/icon.ico", "domain": "old.example.org",
            "description": "Old", "summary": "Old summary", "other": 42,
        }
        post = self.creator.create_post(
            type=Post.TYPE_LINK, url=metadata["url"], image=metadata["favicon"], metadata=metadata,
        )
        data = {"url": post.url, "title": "New title", "text": "Summary", "is_public": "False"}
        form = PostLinkForm(data, instance=post)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        post.refresh_from_db()
        self.assertEqual(post.metadata, metadata)
        self.assertIn(metadata["favicon"], link_icon(post))
        self.assertIn(metadata["image"], link_summary(post))

        form = PostLinkForm({**data, "url": "https://example.org/new"}, instance=post)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        post.refresh_from_db()
        self.assertEqual(post.metadata, {"other": 42})
        self.assertIsNone(post.image)
        self.assertIn("New title", link_summary(post))

    def test_link_ignores_invalid_optional_image_and_unrelated_fields(self):
        form = PostLinkForm({
            "url": "https://example.org/", "title": "Title", "text": "Summary", "is_public": "False",
            "preview_image": "data:text/html,invalid", "preview_title": "a" * 600,
            "metadata": '{"other": true}',
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save(commit=False).metadata, {"title": "a" * 512})

    def test_edit_public_request_makes_it_members_only(self):
        post = self.creator.create_post(type=Post.TYPE_REQUEST, is_public=True)
        form = PostRequestForm({"title": post.title, "text": "Updated"}, instance=post)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        post.refresh_from_db()
        self.assertFalse(post.is_public)

    def test_post_request_ignores_public_visibility(self):
        form = PostRequestForm({"title": "Title", "text": "Text", "is_public": "True"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertFalse(form.save(commit=False).is_public)

    def test_edit_private_battle_preserves_visibility_and_announcement(self):
        announcement = {"channel": {"message_id": 42}}
        post = self.creator.create_post(
            type=Post.TYPE_BATTLE, comment_count=settings.MAX_COMMENTS_FOR_DELETE_VS_CLEAR,
            metadata={"is_announced_in_club_channel": announcement},
        )
        client = self._authorized_client(post.author)
        data = {"side_a": "A", "side_b": "B", "text": "Updated"}
        url = reverse("edit_post", args=[post.slug])

        for payload in (data, {**data, "is_public": "True"}):
            self.assertEqual(client.post(url, payload).status_code, 302)
            post.refresh_from_db()
            self.assertFalse(post.is_public)
            self.assertEqual(post.metadata["is_announced_in_club_channel"], announcement)
            self.assertEqual(post.metadata["battle"]["sides"]["a"]["name"], "A")

        self.user.roles = [User.ROLE_MODERATOR]
        self.user.save(update_fields=["roles"])
        moderator = self._authorized_client(self.user)
        self.assertEqual(moderator.post(url, {**data, "is_public": "True"}).status_code, 302)
        post.refresh_from_db()
        self.assertTrue(post.is_public)

    def test_compose_form_removes_author_but_keeps_other_coauthors(self):
        post = self.creator.create_post()
        form = PostTextForm(data={
            "title": "Edited title",
            "text": "Edited text",
            "coauthors": f"@{post.author.slug},{self.user.slug}",
            "is_public": "False",
        }, instance=post)

        self.assertTrue(form.is_valid(), form.errors)
        saved_post = form.save()
        saved_post.refresh_from_db()
        self.assertEqual(saved_post.author_id, post.author_id)
        self.assertEqual(saved_post.coauthors, [self.user.slug])

    @staticmethod
    def _post_url(post) -> str:
        return reverse('show_post', args=(post.type, post.slug))

    @staticmethod
    def _authorized_client(user):
        client = HelperClient(user)
        if user is not None:
            client.authorise()
        return client
