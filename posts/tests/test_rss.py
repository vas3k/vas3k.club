from datetime import datetime, timedelta
from xml.etree import ElementTree

from bs4 import BeautifulSoup
from django.test import TestCase, Client, SimpleTestCase

from debug.utils_for_tests import login
from posts.models.post import Post
from posts.rss import NewPostsRss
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
        moderation_status=Post.MODERATION_APPROVED,
        is_public=True,
    )
    defaults.update(kwargs)
    return Post.objects.create(slug=slug, author=author, **defaults)


class TestNewPostsRss(TestCase):

    def setUp(self):
        self.user = _create_user("rss_user")
        self.client = Client()

    def test_approved_public_post_in_rss(self):
        _create_post("rss_visible", self.user)

        response = self.client.get("/posts.rss")

        self.assertEqual(response.status_code, 200)
        self.assertIn("rss_visible", response.content.decode())

    def test_only_approved_posts_in_rss(self):
        _create_post("rss_approved", self.user)
        _create_post("rss_pending", self.user, moderation_status=Post.MODERATION_PENDING)
        _create_post("rss_none", self.user, moderation_status=Post.MODERATION_NONE)

        content = self.client.get("/posts.rss").content.decode()

        self.assertIn("rss_approved", content)
        self.assertNotIn("rss_pending", content)
        self.assertNotIn("rss_none", content)

    def test_private_posts_and_weekly_digest_hide_content_in_both_feeds(self):
        digest = "<style>table { border: 0 }</style><table><tr><td>Private digest</td></tr></table>"
        _create_post("rss_private", self.user, is_public=False, text="Private post", html="<p>Private post</p>")
        _create_post("rss_digest", self.user, type=Post.TYPE_WEEKLY_DIGEST, is_public=False, text=digest, html=digest)

        for url in ("/posts.rss", f"/user/{self.user.slug}/posts.rss"):
            with self.subTest(url=url):
                content = self.client.get(url).content.decode()
                self.assertIn("rss_private", content)
                self.assertIn("rss_digest", content)
                self.assertNotIn("Private", content)
                self.assertNotIn("table", content)

    def test_post_and_digest_access_is_scoped_to_each_feed_request(self):
        body = '<style>.hidden { color: red }</style><p>Private <b>news</b>.</p><p>Second</p>'
        teaser = '<style>p { color: red }</style><p style="color: red">Weekly &amp; monthly</p>'
        _create_post("issue", self.user, type=Post.TYPE_WEEKLY_DIGEST, is_public=False,
                     text=body, html=body, metadata={"og_description": teaser})
        _create_post("empty", self.user, type=Post.TYPE_WEEKLY_DIGEST, is_public=False, text=body, html=body)
        _create_post("open", self.user, type=Post.TYPE_WEEKLY_DIGEST, text="<p>Open</p>")
        _create_post("ordinary", self.user, is_public=False, text="Private **article**", html="<p>Cached body</p>")
        _create_post("preview", self.user, is_public=False, text="Private **story**", html="<p>Cached story</p>",
                     metadata={"og_description": '<style>b { color: red }</style><b style="color: red">Story</b>'})

        member = Client()
        login(member, _create_user("reader"))
        expired = Client()
        login(expired, _create_user("expired", membership_expires_at=datetime.utcnow() - timedelta(days=1)))
        banned = Client()
        login(banned, _create_user("banned", is_banned_until=datetime.utcnow() + timedelta(days=1)))
        pending = Client()
        login(pending, _create_user("pending", moderation_status=User.MODERATION_STATUS_ON_REVIEW))

        for url in ("/posts.rss", f"/user/{self.user.slug}/posts.rss"):
            for client in (self.client, member, expired, banned, pending, member, self.client):
                with self.subTest(url=url, client=client):
                    response = client.get(url)
                    self.assertIn("private", response["Cache-Control"])
                    self.assertIn("no-store", response["Cache-Control"])
                    self.assertIn("Cookie", response["Vary"])
                    self.assertNotIn("Эта страница доступна только участникам Клуба".encode(), response.content)
                    self.assertNotIn(b"Cached", response.content)
                    self.assertNotIn(b"color: red", response.content)
                    feed = ElementTree.fromstring(response.content)
                    descriptions = {item.findtext("title"): item.findtext("description")
                                    for item in feed.findall("channel/item")}
                    self.assertEqual(descriptions["Post open"], "Open")

                    if client is member:
                        self.assertEqual(descriptions["Post ordinary 🔒"], "<p>Private <strong>article</strong></p>")
                        self.assertEqual(descriptions["Post preview 🔒"], "<p>Private <strong>story</strong></p>")
                        self.assertEqual(descriptions["Post issue 🔒"], "Private news.\n\nSecond")
                        self.assertEqual(descriptions["Post empty 🔒"], "Private news.\n\nSecond")
                    else:
                        self.assertNotIn(b"Private", response.content)
                        self.assertEqual(descriptions["Post ordinary 🔒"], "")
                        self.assertEqual(descriptions["Post preview 🔒"], "Story")
                        self.assertEqual(descriptions["Post issue 🔒"], "Weekly &amp; monthly")
                        self.assertEqual(descriptions["Post empty 🔒"], "")

            token = member.cookies["token"].value
            response = self.client.get(url, {"token": token})
            self.assertIn(b"Private news.", response.content)
            self.assertIn(b"article", response.content)
            self.assertNotIn(token.encode(), response.content)

    def test_public_digest_as_text_in_both_feeds(self):
        digest = (
            "<html><head><title>Mail</title><style>table { border: 0 }</style></head>"
            "<body><style>td { color: red }</style><table><tr><td style=\"color: blue\">Week</td>"
            "<td>One &amp; &lt;img&gt;</td></tr></table><p>Next\n line<br>End</p></body></html>"
        )
        _create_post("journal", self.user, type=Post.TYPE_WEEKLY_DIGEST, is_public=True, text=digest, html=digest)

        for url in ("/posts.rss", f"/user/{self.user.slug}/posts.rss"):
            with self.subTest(url=url):
                feed = ElementTree.fromstring(self.client.get(url).content)
                self.assertEqual(feed.findtext("channel/item/description"),
                                 "Week One &amp; &lt;img&gt;\n\nNext line\n\nEnd")

    def test_public_markdown_in_both_feeds(self):
        text = (
            "First **paragraph**.\n\n![Harbour](https://example.com/port.jpg)\n\n"
            "[Second](https://example.com/) & <script>alert(1)</script>"
        )
        _create_post("rss_article", self.user, text=text)

        for url in ("/posts.rss", f"/user/{self.user.slug}/posts.rss"):
            with self.subTest(url=url):
                feed = ElementTree.fromstring(self.client.get(url).content)
                body = BeautifulSoup(feed.findtext("channel/item/description"), "html.parser")
                self.assertEqual(body.p.strong.text, "paragraph")
                self.assertEqual(body.img["src"], "https://example.com/port.jpg")
                self.assertEqual(body.a["href"], "https://example.com/")
                self.assertIsNot(body.p, body.a.parent)
                self.assertIsNone(body.script)
                self.assertIn("& <script>", body.get_text())

    def test_description_is_truncated(self):
        long_text = "**" + "A" * 6000 + "**"
        _create_post("rss_long", self.user, text=long_text)

        feed = ElementTree.fromstring(self.client.get("/posts.rss").content)
        self.assertEqual(feed.findtext("channel/item/description"), "<p><strong>" + "A" * 5000 + "</strong></p>")

    def test_intro_posts_excluded(self):
        _create_post("rss_intro", self.user, type=Post.TYPE_INTRO)

        content = self.client.get("/posts.rss").content.decode()

        self.assertNotIn("rss_intro", content)


class TestUserPostsRss(TestCase):

    def setUp(self):
        self.user = _create_user("rss_author")
        self.other = _create_user("rss_other")
        self.client = Client()

    def test_shows_only_user_posts(self):
        _create_post("urss_mine", self.user)
        _create_post("urss_other", self.other)

        content = self.client.get(f"/user/{self.user.slug}/posts.rss").content.decode()

        self.assertIn("urss_mine", content)
        self.assertNotIn("urss_other", content)

    def test_only_approved_posts(self):
        _create_post("urss_approved", self.user)
        _create_post("urss_pending", self.user, moderation_status=Post.MODERATION_PENDING)
        _create_post("urss_none", self.user, moderation_status=Post.MODERATION_NONE)

        content = self.client.get(f"/user/{self.user.slug}/posts.rss").content.decode()

        self.assertIn("urss_approved", content)
        self.assertNotIn("urss_pending", content)
        self.assertNotIn("urss_none", content)

    def test_nonexistent_user_returns_404(self):
        response = self.client.get("/user/no_such_user/posts.rss")
        self.assertEqual(response.status_code, 404)


class TestRssPrivacy(SimpleTestCase):
    def test_public_body_is_bounded_and_escaped(self):
        post = Post(is_public=True, visibility=Post.VISIBILITY_EVERYWHERE, text="Public text " * 1000,
                    type=Post.TYPE_POST, html="Short teaser")
        description = str(NewPostsRss().item_description(post))
        self.assertEqual(len(BeautifulSoup(description, "html.parser").get_text()), 5000)
        self.assertNotEqual(description, post.description)

    def test_guest_cannot_read_body_derived_description(self):
        post = Post(is_public=False, visibility=Post.VISIBILITY_EVERYWHERE, text="Private body",
                    type=Post.TYPE_POST, html="<p>Private body</p>")
        self.assertEqual(post.description, "Private body")
        self.assertEqual(NewPostsRss().item_description(post), "")
