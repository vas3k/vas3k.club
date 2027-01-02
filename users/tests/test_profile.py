from datetime import datetime, timedelta
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from django.urls import reverse

from authn.models.session import Code, Session
from comments.models import Comment
from map.models import Geo
from posts.models.post import Post
from rooms.models import Room, RoomSubscription
from users.models.notes import UserNote
from users.models.user import User


def _create_user(slug, **kwargs):
    defaults = dict(
        email=f"{slug}@test.com",
        full_name=slug,
        membership_started_at=datetime.utcnow() - timedelta(days=5),
        membership_expires_at=datetime.utcnow() + timedelta(days=365),
        moderation_status=User.MODERATION_STATUS_APPROVED,
        is_email_verified=True,
    )
    defaults.update(kwargs)
    return User.objects.create(slug=slug, **defaults)


def _create_post(slug, author, **kwargs):
    defaults = dict(
        title=f"Post {slug}",
        text=f"Text of {slug}",
        type=Post.TYPE_POST,
        visibility=Post.VISIBILITY_EVERYWHERE,
        published_at=datetime.utcnow() - timedelta(hours=1),
        last_activity_at=datetime.utcnow() - timedelta(hours=1),
        moderation_status=Post.MODERATION_NONE,
    )
    defaults.update(kwargs)
    return Post.objects.create(slug=slug, author=author, **defaults)


def _create_comment(post, author, **kwargs):
    defaults = dict(
        text="Test comment",
        created_at=datetime.utcnow(),
    )
    defaults.update(kwargs)
    return Comment.objects.create(post=post, author=author, **defaults)


def _login(client, user):
    session = Session.create_for_user(user)
    client.cookies["token"] = session.token


class TestIntroEditing(TestCase):
    @patch("authn.views.email.async_task")
    @patch("users.views.intro.async_task")
    def test_intro_normalizes_email_and_allows_login(self, enqueue, send_email):
        user = _create_user("intro_email", moderation_status=User.MODERATION_STATUS_INTRO)
        other = _create_user("existing_email", email="Other@Example.org")
        _login(self.client, user)
        url = reverse("intro")
        page = BeautifulSoup(self.client.get(url).content, "html.parser")
        email_input = page.select_one("input[name=email]")
        self.assertEqual(email_input["type"], "email")
        self.assertEqual(int(email_input["maxlength"]), User._meta.get_field("email").max_length)
        data = {
            "slug": user.slug, "full_name": "Анна Иванова", "email": other.email.upper(),
            "city": "Берлин", "country": "Германия", "company": "Club", "position": "Developer",
            "bio": "Контакты", "privacy_policy_accepted": "on", "intro": "Я" * 600,
            "email_digest_type": User.EMAIL_DIGEST_TYPE_DAILY,
        }
        response = self.client.post(url, data)
        self.assertIn("email", response.context["form"].errors)
        user.refresh_from_db()
        self.assertNotEqual(user.email.lower(), other.email.lower())
        enqueue.assert_not_called()

        data["email"] = "  Anna+Club@Example.ORG  "
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("on_review"), fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertEqual(user.email, "anna+club@example.org")

        client = Client()
        response = client.post(reverse("email_login"), {"email_or_login": data["email"]})
        self.assertEqual(response.status_code, 200)
        code = Code.objects.get(recipient=user.email)
        self.assertEqual(code.user, user)
        response = client.get(reverse("email_login_code"), {"email": user.email.upper(), "code": code.code})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Session.objects.get(token=client.cookies["token"].value).user, user)

    @patch("users.views.intro.async_task")
    @patch("common.forms.upload_image_multipart", return_value="https://example.org/avatar.jpg")
    def test_retry_keeps_avatar_without_javascript(self, upload, enqueue):
        user = _create_user("intro_avatar", moderation_status=User.MODERATION_STATUS_INTRO)
        _login(self.client, user)
        url = reverse("intro")
        page = BeautifulSoup(self.client.get(url).content, "html.parser")
        self.assertIsNotNone(page.select_one("select[name=country] option[value=Германия]"))
        self.assertIsNotNone(page.select_one("input[name=city][required]"))
        self.assertIsNotNone(page.select_one("textarea[name=intro][data-validate-length]"))
        data = {
            "slug": user.slug, "full_name": "Анна Иванова", "email": user.email,
            "city": "Берлин", "country": "Германия", "company": "Club", "position": "Developer",
            "bio": "Контакты", "privacy_policy_accepted": "on", "intro": "Я" * 599,
            "email_digest_type": User.EMAIL_DIGEST_TYPE_DAILY,
        }
        response = self.client.post(url, {**data, "avatar": SimpleUploadedFile("me.jpg", b"test")})
        self.assertIn("intro", response.context["form"].errors)
        user.refresh_from_db()
        self.assertFalse(user.avatar)
        enqueue.assert_not_called()
        retry = BeautifulSoup(response.content, "html.parser")
        pending = retry.select_one("input[name=pending_avatar]")["value"]
        data["intro"] += "!"
        invalid = self.client.post(url, {**data, "pending_avatar": pending + "x"})
        self.assertIn("avatar", invalid.context["form"].errors)
        response = self.client.post(url, {**data, "pending_avatar": pending})
        self.assertRedirects(response, reverse("on_review"), fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertEqual(user.avatar, upload.return_value)
        upload.assert_called_once()
        enqueue.assert_called_once()

    @patch("posts.views.posts.async_task")
    def test_intro_edit_requires_600_characters(self, enqueue):
        user = _create_user("intro_length")
        _login(self.client, user)
        intro = _create_post(user.slug, user, type=Post.TYPE_INTRO, text="А" * 601)
        url = reverse("edit_post", args=[intro.slug])
        response = self.client.post(url, {"text": "Я" * 599 + "  "})
        self.assertIn("text", response.context["form"].errors)
        self.assertContains(response, "data-validate-length")
        intro.refresh_from_db()
        self.assertEqual(intro.text, "А" * 601)
        enqueue.assert_not_called()
        response = self.client.post(url, {"text": "Я" * 600})
        self.assertEqual(response.status_code, 302)
        intro.refresh_from_db()
        self.assertEqual(intro.text, "Я" * 600)

    @patch("users.views.intro.async_task")
    def test_retry_keeps_markdown_and_manual_location(self, enqueue):
        user = _create_user("intro_retry", moderation_status=User.MODERATION_STATUS_REJECTED)
        _login(self.client, user)
        data = {
            "slug": user.slug, "full_name": "Анна Иванова", "email": user.email,
            "city": "Берлин", "country": "Германия", "company": "Club", "position": "Developer",
            "latitude": "52.49", "longitude": "13.32", "bio": "Контакты",
            "email_digest_type": User.EMAIL_DIGEST_TYPE_WEEKLY, "privacy_policy_accepted": "on",
            "intro": "## Обо мне",
        }

        response = self.client.post(reverse("intro"), data)
        self.assertIn("intro", response.context["form"].errors)
        self.assertContains(response, data["intro"])
        self.assertContains(response, '&quot;manual&quot;: true')
        self.assertContains(response, '&quot;coordinates&quot;: [13.32, 52.49]')
        self.assertIsNone(Post.get_user_intro(user))
        enqueue.assert_not_called()

        data["intro"] += "\n\n" + "Мои **проекты** и увлечения. " * 25
        response = self.client.post(reverse("intro"), data)
        self.assertRedirects(response, reverse("on_review"), fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertEqual(user.geo, {"latitude": 52.49, "longitude": 13.32, "precise": True})
        self.assertEqual(Post.get_user_intro(user).text, data["intro"].strip())
        enqueue.assert_called_once()


class TestProfileEditing(TestCase):
    def test_approximate_location_only_becomes_precise_after_moving_the_pin(self):
        point = {"latitude": 52.49, "longitude": 13.32}
        user = _create_user("manual_location", country="Германия", city="Берлин", geo=point)
        _login(self.client, user)
        url = f"/user/{user.slug}/edit/profile/"
        response = self.client.get(url)
        self.assertIn("Берлин", response.context["cities"]["Германия"])
        self.assertContains(response, '&quot;coordinates&quot;: [13.32, 52.49]')

        data = {
            "country": user.country, "city": user.city, "bio": "Updated",
            "company": "Club", "position": "Editor", "profile_publicity_level": user.profile_publicity_level,
            **point,
        }
        self.client.post(url, data)
        user.refresh_from_db()
        self.assertEqual(user.bio, "Updated")
        self.assertEqual(user.geo, point)

        self.client.post(url, {**data, "longitude": 13.5})
        user.refresh_from_db()
        Geo.update_for_user(user, fuzzy=True)
        user.refresh_from_db()
        self.assertEqual(user.geo, {"latitude": 52.49, "longitude": 13.5, "precise": True})

    def test_profile_preserves_precise_pin_until_city_or_country_changes(self):
        point = {"latitude": 52.4900001, "longitude": 13.3200009, "precise": True}
        user = _create_user("saved_pin", country="Германия", city="Берлин", geo=point)
        _login(self.client, user)
        url = reverse("edit_profile", args=[user.slug])
        data = {
            "country": user.country, "city": user.city, "bio": "Updated",
            "company": "Club", "position": "Editor", "profile_publicity_level": user.profile_publicity_level,
        }
        response = self.client.post(url, data)
        self.assertContains(response, "&quot;manual&quot;: false")
        user.refresh_from_db()
        self.assertEqual(user.geo, point)
        self.assertEqual(user.bio, "Updated")

        self.client.post(url, {**data, "city": "Мюнхен"})
        user.refresh_from_db()
        city = Geo.objects.get(country="Германия", city="Мюнхен")
        self.assertEqual(user.geo, {"latitude": city.latitude, "longitude": city.longitude})

        self.client.post(url, {**data, "city": "Мюнхен", "latitude": 48.14, "longitude": 11.58})
        user.refresh_from_db()
        self.assertTrue(user.geo["precise"])
        self.client.post(url, {**data, "city": "Мюнхен", "country": "Австрия"})
        user.refresh_from_db()
        self.assertIsNone(user.geo)

    def test_custom_city_clears_precise_pin(self):
        user = _create_user("custom_city", country="Германия", city="Берлин",
                            geo={"latitude": 52.49, "longitude": 13.32, "precise": True})
        _login(self.client, user)
        self.client.post(reverse("edit_profile", args=[user.slug]), {
            "country": user.country, "city": "Своя деревня", "bio": "Updated",
            "company": "Club", "position": "Editor", "profile_publicity_level": user.profile_publicity_level,
        })
        user.refresh_from_db()
        self.assertEqual(user.city, "Своя деревня")
        self.assertIsNone(user.geo)

    def test_profile_and_intro_visibility_change_only_after_valid_submission(self):
        user = _create_user("profile_editor", profile_publicity_level=User.PUBLICITY_LEVEL_PRIVATE)
        intro = _create_post("profile_editor_intro", user, type=Post.TYPE_INTRO, is_public=False)
        _login(self.client, user)
        url = f"/user/{user.slug}/edit/profile/"
        data = {
            "company": "Club", "position": "Editor", "country": "Германия", "city": "Берлин",
            "latitude": "52.5", "longitude": "13.4", "profile_publicity_level": User.PUBLICITY_LEVEL_PUBLIC,
        }

        response = self.client.post(url, data)
        self.assertIn("bio", response.context["form"].errors)
        user.refresh_from_db()
        self.assertEqual(user.profile_publicity_level, User.PUBLICITY_LEVEL_PRIVATE)
        self.assertIsNone(user.geo)
        intro.refresh_from_db()
        self.assertFalse(intro.is_public)

        response = self.client.post(url, {**data, "bio": "Hello"})
        self.assertContains(response, "Изменения сохранены")
        user.refresh_from_db()
        intro.refresh_from_db()
        self.assertEqual(user.bio, "Hello")
        self.assertEqual(user.profile_publicity_level, User.PUBLICITY_LEVEL_PUBLIC)
        self.assertTrue(intro.is_public)


class TestProfilePostsTotal(TestCase):
    """Test that posts_total in profile context is accurate."""

    def setUp(self):
        self.user = _create_user("tprof_user")
        self.viewer = _create_user("tprof_viewer")
        self.client = Client()
        _login(self.client, self.viewer)

    def test_posts_total_counts_visible_posts(self):
        for i in range(5):
            _create_post(f"tprof_post_{i}", self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["posts_total"], 5)

    def test_posts_total_excludes_intros(self):
        _create_post("tprof_intro", self.user, type=Post.TYPE_INTRO)
        _create_post("tprof_regular", self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["posts_total"], 1)

    def test_posts_total_excludes_drafts(self):
        _create_post("tprof_draft", self.user, visibility=Post.VISIBILITY_DRAFT)
        _create_post("tprof_visible", self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["posts_total"], 1)

    def test_posts_total_excludes_digests(self):
        _create_post("tprof_digest", self.user, type=Post.TYPE_WEEKLY_DIGEST)
        _create_post("tprof_normal", self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["posts_total"], 1)

    def test_posts_total_zero_when_no_posts(self):
        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["posts_total"], 0)

    def test_posts_slice_limited_to_15(self):
        for i in range(20):
            _create_post(f"tprof_many_{i}", self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(len(response.context["posts"]), 15)
        self.assertEqual(response.context["posts_total"], 20)

    def test_posts_total_includes_coauthored(self):
        other = _create_user("tprof_other")
        _create_post("tprof_coauth", other, coauthors=[self.user.slug])
        _create_post("tprof_own", self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["posts_total"], 2)

    def test_posts_total_excludes_link_only_for_other_user(self):
        _create_post("tprof_link", self.user, visibility=Post.VISIBILITY_LINK_ONLY)
        _create_post("tprof_pub", self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["posts_total"], 1)

    def test_posts_total_includes_own_link_only(self):
        _create_post("tprof_own_link", self.viewer, visibility=Post.VISIBILITY_LINK_ONLY)
        _create_post("tprof_own_pub", self.viewer)

        response = self.client.get(f"/user/{self.viewer.slug}/")
        self.assertEqual(response.context["posts_total"], 2)


class TestProfileCommentsTotal(TestCase):
    """Test that comments_total in profile context is accurate."""

    def setUp(self):
        self.user = _create_user("tcprof_user")
        self.viewer = _create_user("tcprof_viewer")
        self.client = Client()
        _login(self.client, self.viewer)

    def test_comments_total_counts_visible(self):
        post = _create_post("tcprof_post", self.user)
        for i in range(4):
            _create_comment(post, self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["comments_total"], 4)

    def test_comments_total_excludes_draft_post_comments(self):
        visible_post = _create_post("tcprof_vis", self.user)
        draft_post = _create_post("tcprof_draft", self.user,
                                  visibility=Post.VISIBILITY_DRAFT)
        _create_comment(visible_post, self.user)
        _create_comment(draft_post, self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["comments_total"], 1)

    def test_comments_total_zero_when_no_comments(self):
        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(response.context["comments_total"], 0)

    def test_comments_slice_limited_to_3(self):
        post = _create_post("tcprof_post", self.user)
        for i in range(6):
            _create_comment(post, self.user)

        response = self.client.get(f"/user/{self.user.slug}/")
        self.assertEqual(len(response.context["comments"]), 3)
        self.assertEqual(response.context["comments_total"], 6)


class TestProfileAccessAndRedirects(TestCase):
    def setUp(self):
        self.user = _create_user("tprof_access_user")
        self.viewer = _create_user("tprof_access_viewer")
        self.client = Client()

    def test_user_me_redirects_to_real_profile(self):
        _login(self.client, self.user)

        response = self.client.get("/user/me/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, f"/user/{self.user.slug}/")

    def test_anonymous_cannot_view_private_profile(self):
        self.user.profile_publicity_level = User.PUBLICITY_LEVEL_PRIVATE
        self.user.save(update_fields=["profile_publicity_level"])

        response = self.client.get(f"/user/{self.user.slug}/")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "auth/private_profile.html")

    def test_authenticated_user_can_view_private_profile(self):
        self.user.profile_publicity_level = User.PUBLICITY_LEVEL_PRIVATE
        self.user.save(update_fields=["profile_publicity_level"])
        _login(self.client, self.viewer)

        response = self.client.get(f"/user/{self.user.slug}/")

        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.context["user"].slug, self.viewer.slug)
        self.assertEqual(response.context["user"].slug, self.user.slug)

    def test_comments_are_hidden_for_anonymous_viewer(self):
        self.user.profile_publicity_level = User.PUBLICITY_LEVEL_PUBLIC
        self.user.save(update_fields=["profile_publicity_level"])
        post = _create_post("tprof_access_post", self.user)
        _create_comment(post, self.user)

        response = self.client.get(f"/user/{self.user.slug}/")

        self.assertEqual(response.context["comments_total"], 0)
        self.assertEqual(list(response.context["comments"]), [])


class TestProfilePrivatePosts(TestCase):
    def setUp(self):
        self.author = _create_user("profile_private_author", profile_publicity_level=User.PUBLICITY_LEVEL_PUBLIC)
        self.viewer = _create_user("profile_private_viewer")
        self.published = _create_post("profile_published", self.author)
        self.pending = _create_post("profile_pending", self.author, moderation_status=Post.MODERATION_PENDING,
                                    visibility=Post.VISIBILITY_LINK_ONLY)
        self.rejected = _create_post("profile_rejected", self.author, moderation_status=Post.MODERATION_REJECTED,
                                     visibility=Post.VISIBILITY_DRAFT)
        self.draft = _create_post("profile_draft", self.author, visibility=Post.VISIBILITY_DRAFT)
        self.deleted = _create_post("profile_deleted", self.author, visibility=Post.VISIBILITY_DRAFT,
                                    deleted_at=datetime.utcnow())
        self.foreign_pending = _create_post(
            "foreign_pending", self.viewer, coauthors=[self.author.slug],
            moderation_status=Post.MODERATION_PENDING, visibility=Post.VISIBILITY_LINK_ONLY,
        )

    def test_author_sees_own_private_posts_and_drafts(self):
        _login(self.client, self.author)
        response = self.client.get(f"/user/{self.author.slug}/")
        self.assertEqual({p.id for p in response.context["posts"]},
                         {self.published.id, self.pending.id, self.rejected.id})
        self.assertEqual([p.id for p in response.context["drafts"]], [self.draft.id])
        self.assertEqual(response.context["posts_total"], 3)
        response = self.client.get(f"/user/{self.author.slug}/posts/")
        self.assertEqual({p.id for p in response.context["posts"]},
                         {self.published.id, self.pending.id, self.rejected.id})

    def test_staff_roles_see_private_posts_and_drafts(self):
        for role in [User.ROLE_CURATOR, User.ROLE_MODERATOR, User.ROLE_GOD]:
            with self.subTest(role=role):
                self.viewer.roles = [role]
                self.viewer.save()
                _login(self.client, self.viewer)
                response = self.client.get(f"/user/{self.author.slug}/")
                self.assertEqual({p.id for p in response.context["posts"]},
                                 {self.published.id, self.pending.id, self.rejected.id, self.foreign_pending.id})
                self.assertEqual([p.id for p in response.context["drafts"]], [self.draft.id])
                self.assertEqual(response.context["posts_total"], 4)
                response = self.client.get(f"/user/{self.author.slug}/posts/")
                self.assertEqual({p.id for p in response.context["posts"]},
                                 {self.published.id, self.pending.id, self.rejected.id, self.foreign_pending.id})

    def test_unrelated_and_anonymous_viewers_cannot_see_private_posts(self):
        stranger = _create_user("profile_stranger")
        for viewer in [None, stranger]:
            with self.subTest(viewer=viewer):
                self.client.cookies.clear()
                if viewer:
                    _login(self.client, viewer)
                response = self.client.get(f"/user/{self.author.slug}/")
                self.assertEqual([p.id for p in response.context["posts"]], [self.published.id])
                self.assertEqual(response.context["drafts"], [])
                self.assertEqual(response.context["posts_total"], 1)
                response = self.client.get(f"/user/{self.author.slug}/posts/")
                self.assertEqual([p.id for p in response.context["posts"]], [self.published.id])

    def test_private_post_author_can_see_it_on_coauthor_profile(self):
        _login(self.client, self.viewer)
        response = self.client.get(f"/user/{self.author.slug}/")
        self.assertEqual({p.id for p in response.context["posts"]}, {self.published.id, self.foreign_pending.id})
        self.assertEqual(response.context["drafts"], [])


class TestProfileSections(TestCase):
    def setUp(self):
        self.author = _create_user("profile_sections_author", profile_publicity_level=User.PUBLICITY_LEVEL_PUBLIC)
        self.viewer = _create_user("profile_sections_viewer")

    def test_me_redirects_preserve_requested_section(self):
        _login(self.client, self.viewer)

        for section in ["", "posts/", "comments/", "badges/"]:
            with self.subTest(section=section):
                response = self.client.get(f"/user/me/{section}")
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.url, f"/user/{self.viewer.slug}/{section}")

    def test_private_profile_sections_are_hidden_from_anonymous_viewers(self):
        self.author.profile_publicity_level = User.PUBLICITY_LEVEL_PRIVATE
        self.author.save()

        for section in ["", "posts/", "badges/"]:
            with self.subTest(section=section):
                response = self.client.get(f"/user/{self.author.slug}/{section}")
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "auth/private_profile.html")

    def test_projects_show_only_authored_published_projects(self):
        published = _create_post("profile_project_published", self.author, type=Post.TYPE_PROJECT)
        _create_post("profile_project_link", self.author, type=Post.TYPE_PROJECT, visibility=Post.VISIBILITY_LINK_ONLY)
        _create_post("profile_project_draft", self.author, type=Post.TYPE_PROJECT, visibility=Post.VISIBILITY_DRAFT)
        _create_post("profile_project_pending", self.author, type=Post.TYPE_PROJECT,
                     moderation_status=Post.MODERATION_PENDING)
        _create_post("profile_project_coauthor", self.viewer, type=Post.TYPE_PROJECT, coauthors=[self.author.slug])

        for viewer in [None, self.author, self.viewer]:
            with self.subTest(viewer=viewer):
                self.client.cookies.clear()

                if viewer:
                    _login(self.client, viewer)

                response = self.client.get(f"/user/{self.author.slug}/")
                self.assertEqual([post.id for post in response.context["projects"]], [published.id])

    def test_room_subscriptions_remain_complete_ordered_and_private(self):
        for index in range(12):
            room = Room.objects.create(
                slug=f"profile-room-{index}", title=f"Room {index}", color="#333", chat_member_count=index,
            )
            RoomSubscription.objects.create(user=self.author, room=room, is_chat_member=True, is_notified=False)

        hidden = Room.objects.create(slug="profile-hidden-room", title="Hidden", color="#333", is_visible=False)
        RoomSubscription.objects.create(user=self.author, room=hidden)
        inactive = Room.objects.create(slug="profile-inactive-room", title="Inactive", color="#333")
        RoomSubscription.objects.create(user=self.author, room=inactive, is_chat_member=False, is_notified=False)
        response = self.client.get(f"/user/{self.author.slug}/")
        self.assertFalse(response.context["room_subscriptions"].exists())
        _login(self.client, self.viewer)
        response = self.client.get(f"/user/{self.author.slug}/")
        self.assertEqual(
            [subscription.room.chat_member_count for subscription in response.context["room_subscriptions"]],
            list(range(11, -1, -1)),
        )

    def test_other_users_notes_are_visible_only_to_staff(self):
        other = _create_user("profile_sections_note_author")
        own_note = UserNote.objects.create(user_from=self.viewer, user_to=self.author, text="My note")
        other_note = UserNote.objects.create(user_from=other, user_to=self.author, text="Other note")
        _login(self.client, self.viewer)
        response = self.client.get(f"/user/{self.author.slug}/")
        self.assertEqual(response.context["note"].id, own_note.id)
        self.assertEqual(list(response.context["moderator_notes"]), [])
        self.viewer.roles = [User.ROLE_MODERATOR]
        self.viewer.save()
        _login(self.client, self.viewer)
        response = self.client.get(f"/user/{self.author.slug}/")
        self.assertEqual(response.context["note"].id, own_note.id)
        self.assertEqual([note.id for note in response.context["moderator_notes"]], [other_note.id])
