import fcntl
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.core.management import call_command
from django.test import TransactionTestCase
from django.urls import reverse
from django.db import connection
from django.test.utils import CaptureQueriesContext

from authn.models.openid import OAuth2App, OAuth2Token
from badges.models import Badge, UserBadge
from comments.models import Comment, CommentVote
from debug.utils_for_tests import create_approved_user, login
from helpdeskbot.models import Answer, Question
from posts.models.post import Post
from posts.models.views import PostView
from posts.models.votes import PostVote
from rooms.models import Room
from users.models.achievements import Achievement, UserAchievement
from users.models.user import User
from users.wrapped import wrapped_report


class WrappedTests(TransactionTestCase):
    def setUp(self):
        self.snapshot = Path(self.enterContext(TemporaryDirectory())) / "wrapped2026.json"
        self.enterContext(patch("users.wrapped.SNAPSHOT", self.snapshot))
        self.url = reverse("api_wrapped")
        self.reader = create_approved_user("reader")
        self.author = create_approved_user("writer")
        self.app = OAuth2App.objects.create(name="Test client", owner=self.author, scope="openid")
        self.token = OAuth2Token.objects.create(
            user=self.reader, client_id=self.app.client_id, token_type="Bearer",
            access_token="wrapped-bearer", refresh_token="wrapped-refresh", scope="openid", expires_in=3600,
        )
        self.headers = {"Authorization": f"Bearer {self.token.access_token}"}
        self.when = datetime(2026, 12, 23, 10)
        User.objects.update(
            created_at=datetime(2026, 1, 1),
            last_activity_at=self.when,
            membership_expires_at=max(datetime.utcnow(), self.when) + timedelta(days=365),
        )

    def warm(self, at=None):
        with patch("users.management.commands.warm_wrapped.datetime") as clock:
            clock.now.return_value = (at or self.when).replace(tzinfo=timezone.utc)
            call_command("warm_wrapped")

    def get_report(self):
        response = self.client.get(self.url, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.content[:500])
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")
        return response.json()

    def post(self, title, **fields):
        return Post.objects.create(
            slug=fields.pop("slug", str(uuid4())), title=title, text="body", author=fields.pop("author", self.author),
            visibility=fields.pop("visibility", Post.VISIBILITY_EVERYWHERE),
            published_at=fields.pop("published_at", self.when), **fields,
        )

    def test_member_cookie_and_bearer_select_their_own_reports(self):
        post = self.post("My post")
        self.warm()
        login(self.client, self.author)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")
        self.assertEqual(response.json()["best"]["posts"][0]["id"], str(post.id))
        self.assertEqual(self.get_report()["best"]["posts"], [])
        self.assertEqual(self.client.get(self.url, headers={"Authorization": "Bearer invalid"}).status_code, 400)
        token = self.client.cookies.pop("token").value
        self.assertEqual(self.client.get(self.url, {"token": token}).status_code, 400)

    def test_require_member_and_start_only_one_builder(self):
        launch = self.enterContext(patch("users.management.commands.warm_wrapped.subprocess.Popen"))
        self.assertEqual(self.client.get(self.url).status_code, 400)
        service = {"X-Service-Token": self.app.service_token}
        self.assertEqual(self.client.get(self.url, headers=service).status_code, 400)
        login(self.client, self.author)
        self.assertEqual(self.client.get(self.url, headers=service).status_code, 400)
        self.assertEqual(self.client.post(self.url, headers=self.headers).status_code, 405)
        launch.assert_not_called()

        def keep_lock(*args, pass_fds, **kwargs):
            self.child_fd = os.dup(pass_fds[0])
            return launch.return_value

        launch.side_effect = keep_lock
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.headers["Retry-After"], "6")
        self.assertEqual(response.headers["Cache-Control"], "private, no-store")

        try:
            self.assertEqual(self.client.get(self.url, headers=self.headers).status_code, 202)
            launch.assert_called_once()
            self.warm()
            self.assertFalse(self.snapshot.exists())
        finally:
            os.close(self.child_fd)

        self.assertEqual(self.client.get(self.url, headers=self.headers).status_code, 503)
        launch.assert_called_once()
        self.warm()
        report = self.get_report()
        self.assertEqual(report["reading"]["total"], 0)
        self.assertEqual(report["reading"]["first_posts"], [])
        self.assertEqual(report["best"]["posts_total"], 0)
        self.assertIsNone(report["reading"]["most_active_month"])
        self.assertEqual(report["achievements"], [])
        self.assertEqual(report["infodesk"], {"questions_asked": 0, "questions_answered": 0, "favorite_room": None})
        self.assertEqual(report["top_posts"], [])
        self.assertEqual(report["club_stats"], {"posts_starting_with_how": 0})
        User.objects.filter(id=self.reader.id).update(membership_expires_at=datetime.utcnow() - timedelta(days=1))
        self.assertEqual(self.client.get(self.url, headers=self.headers).json()["error"]["code"], "membership_expired")

    def test_file_contains_only_global_statistics_and_personal_data_is_live(self):
        post = self.post("Personal title")
        self.warm()
        raw = self.snapshot.read_bytes()
        summary = json.loads(raw)
        self.assertEqual(set(summary), {"year", "through", "generated_at", "top_posts", "club_stats", "thresholds"})
        self.assertNotIn(str(self.reader.id), str(summary))
        self.assertNotIn(str(self.author.id), str(summary))
        self.assertNotIn(post.title, str(summary))
        self.assertEqual(self.snapshot.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.get_report()["reading"]["total"], 0)
        view = PostView.objects.create(user=self.reader, post=post)
        PostView.objects.filter(id=view.id).update(first_view_at=self.when)
        reply = Comment.objects.create(author=self.reader, post=post, text="new")
        Comment.objects.filter(id=reply.id).update(created_at=self.when)
        report = self.get_report()
        self.assertNotIn("thresholds", report)
        self.assertEqual(report["reading"]["total"], 1)
        self.assertEqual(report["best"]["comments_total"], 1)
        self.assertEqual(self.snapshot.read_bytes(), raw)

    def test_failed_build_and_invalid_file(self):
        with patch("users.wrapped.build_snapshot", return_value={"bad": object()}):
            with self.assertRaises(TypeError):
                self.warm()

        self.assertFalse(self.snapshot.exists())
        self.snapshot.write_text("{")
        self.assertEqual(self.client.get(self.url, headers=self.headers).status_code, 503)

    def test_manual_warmup_and_inherited_lock(self):
        with self.snapshot.with_suffix(".lock").open("w+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)

            with patch("users.management.commands.warm_wrapped.subprocess.Popen") as launch:
                self.assertEqual(self.client.get(self.url, headers=self.headers).status_code, 202)
                launch.assert_not_called()

            call_command("warm_wrapped", lock_fd=os.dup(lock.fileno()))

        self.assertTrue(self.snapshot.exists())
        self.assertEqual(self.get_report()["reading"]["total"], 0)

    def test_infodesk_counts_distinct_questions_and_combines_both_roles(self):
        first = Room.objects.create(slug="first", title="First")
        second = Room.objects.create(slug="second", title="Second")
        own, other, old, another, public, draft = [
            Question.objects.create(user=user, room=room, channel_msg_id=message, json_text={"title": "private"})
            for user, room, message in (
                (self.reader, first, "1"), (self.author, first, "2"), (self.author, second, "3"),
                (self.author, second, "4"), (self.reader, None, "5"), (self.reader, second, None),
            )
        ]
        Question.objects.update(created_at=self.when)
        Question.objects.filter(id=old.id).update(created_at=datetime(2025, 1, 1))

        for index, question in enumerate([old, another, another, other, own, draft]):
            answer = Answer.objects.create(user=self.reader, question=question, text="private", telegram_data={})
            Answer.objects.filter(id=answer.id).update(created_at=self.when + timedelta(minutes=index))

        self.warm()
        stats = {"questions_asked": 2, "questions_answered": 3, "favorite_room": "First"}
        self.assertEqual(self.get_report()["infodesk"], stats)
        Room.objects.filter(slug=first.slug).update(is_visible=False)
        self.assertEqual(self.get_report()["infodesk"], {**stats, "favorite_room": None})

    def test_infodesk_uses_the_action_date_and_counts_roomless_questions(self):
        start = datetime(2025, 12, 31, 23)
        end = datetime(2026, 12, 25, 23)

        for index, instant in enumerate([start - timedelta(seconds=1), start, end]):
            own = Question.objects.create(user=self.reader, channel_msg_id=f"own-{index}", json_text={})
            other = Question.objects.create(user=self.author, channel_msg_id=f"other-{index}", json_text={})
            Question.objects.filter(id__in=[own.id, other.id]).update(created_at=instant)
            answer = Answer.objects.create(user=self.reader, question=other, text="answer", telegram_data={})
            Answer.objects.filter(id=answer.id).update(created_at=instant)

        self.warm(datetime(2026, 12, 29))
        self.assertEqual(self.get_report()["infodesk"], {
            "questions_asked": 1, "questions_answered": 1, "favorite_room": None,
        })

    def test_first_three_opens_use_time_then_id_and_recheck_visibility(self):
        middle = sorted([self.post("One"), self.post("Two")], key=lambda post: post.id)
        first = self.post("First")
        last = self.post("Last")

        for post, minutes in [(last, 3), (middle[1], 2), (middle[0], 2), (first, 1)]:
            view = PostView.objects.create(user=self.reader, post=post)
            PostView.objects.filter(id=view.id).update(first_view_at=self.when + timedelta(minutes=minutes))

        self.warm(self.when + timedelta(hours=1))
        reading = self.get_report()["reading"]
        self.assertEqual(reading["total"], 4)
        self.assertEqual([item["id"] for item in reading["first_posts"]], [
            str(first.id), str(middle[0].id), str(middle[1].id),
        ])
        self.assertEqual(reading["first_posts"][0]["author"]["slug"], self.author.slug)
        Post.objects.filter(id=middle[0].id).update(is_room_only=True)
        self.assertEqual([item["id"] for item in self.get_report()["reading"]["first_posts"]], [
            str(first.id), str(middle[1].id),
        ])
        Post.objects.filter(id=first.id).update(deleted_at=self.when)
        self.assertEqual(self.get_report()["reading"]["first_posts"], [])

    def test_window_ranks_words_and_frozen_cache(self):
        zero = create_approved_user("zero")
        absent = create_approved_user("absent")
        expired = create_approved_user("expired")
        User.objects.filter(id__in=[zero.id, absent.id, expired.id]).update(created_at=datetime(2026, 1, 1))
        User.objects.filter(id=zero.id).update(
            membership_expires_at=datetime(2027, 2, 1), last_activity_at=datetime(2026, 12, 28),
        )
        User.objects.filter(id=absent.id).update(last_activity_at=datetime(2025, 5, 1))
        User.objects.filter(id=expired.id).update(
            membership_expires_at=datetime(2026, 10, 1), last_activity_at=self.when,
        )
        old = self.post("Old", published_at=datetime(2025, 10, 1))
        new = self.post("🔥 КАК работает AI и как его обучить", coauthors=[self.reader.slug])
        other = self.post("AI и как в 2026")
        self.post("КАКТУС")
        self.post("КАК скрыто", visibility=Post.VISIBILITY_LINK_ONLY)
        self.post("КАК скрыто", is_room_only=True)
        self.post("КАК скрыто", deleted_at=self.when)
        self.post("КАК позже", published_at=datetime(2026, 12, 25, 23))
        boundary = datetime(2025, 12, 31, 23)

        for user, post, opened in [
            (self.reader, old, boundary), (self.reader, other, datetime(2026, 12, 25, 22, 59, 59)),
            (self.reader, new, datetime(2026, 12, 25, 23)), (self.author, old, boundary - timedelta(seconds=1)),
            (absent, old, self.when), (expired, old, self.when),
        ]:
            view = PostView.objects.create(user=user, post=post)
            PostView.objects.filter(id=view.id).update(first_view_at=opened)

        self.warm(datetime(2026, 12, 29))
        login(self.client, self.author)
        report = self.get_report()
        self.assertEqual(report["through"], "2026-12-25")
        self.assertEqual(report["reading"]["total"], 2)
        self.assertEqual(report["reading"]["top_percent"], 34)
        self.assertEqual(report["reading"]["most_active_weekday"], 4)
        self.assertEqual(report["reading"]["most_active_month"], 1)
        first_posts = report["reading"]["first_posts"]
        self.assertEqual(first_posts[0]["first_view_at"], "2025-12-31T23:00:00Z")
        self.assertEqual([item["title"] for item in first_posts], ["Old", other.title])
        cards = {item["id"]: item for item in report["top_posts"]}
        self.assertEqual(len(cards), 3)
        self.assertTrue(cards[str(new.id)]["is_own"])
        self.assertEqual(cards[str(new.id)]["path"], new.get_absolute_url())
        self.assertTrue(cards[str(new.id)]["is_read"])
        self.assertTrue(cards[str(other.id)]["is_read"])
        self.assertEqual(report["club_stats"], {"posts_starting_with_how": 1})
        frozen = self.snapshot.read_bytes()
        self.post("Late insert")

        with self.assertNumQueries(0):
            self.warm()

        self.assertEqual(self.snapshot.read_bytes(), frozen)
        User.objects.filter(id=self.reader.id).update(last_activity_at=datetime(2026, 12, 30))
        self.assertEqual(self.get_report(), report)
        Post.objects.filter(id=new.id).update(visibility=Post.VISIBILITY_DRAFT)
        self.assertNotIn(str(new.id), [item["id"] for item in self.get_report()["top_posts"]])

    def test_members_registered_after_snapshot_get_personal_data_without_ranks(self):
        self.warm()
        newcomer = create_approved_user("newcomer")
        later = self.when + timedelta(seconds=1)
        User.objects.filter(id=newcomer.id).update(
            created_at=later,
            last_activity_at=later,
            membership_expires_at=max(datetime.utcnow(), later) + timedelta(days=1),
        )
        post = self.post("Late post", author=newcomer, published_at=later)
        login(self.client, newcomer)
        report = self.client.get(self.url).json()
        self.assertEqual(report["best"]["posts"][0]["id"], str(post.id))
        self.assertIsNone(report["reading"]["top_percent"])
        self.assertIsNone(report["upvotes"]["given"]["top_percent"])

        for field in ("posts_top_percent", "comments_top_percent", "top_percent"):
            self.assertIsNone(report["upvotes"]["received"][field])

    def test_shared_post_credits_each_author_once_and_excludes_intro_from_personal_best(self):
        voter = create_approved_user("voter")
        User.objects.filter(id=voter.id).update(
            created_at=self.when, last_activity_at=self.when, membership_expires_at=self.when + timedelta(days=365),
        )
        shared = self.post("Shared", coauthors=[self.reader.slug, self.reader.slug, self.author.slug])
        self.post("Solo", author=self.reader)
        intro = self.post("Intro", author=self.reader, type=Post.TYPE_INTRO)
        PostVote.objects.create(user=voter, post=shared)
        PostVote.objects.update(created_at=self.when)
        self.warm()
        reader = self.get_report()
        self.assertIn(str(intro.id), [item["id"] for item in reader["top_posts"]])
        self.assertEqual([item["title"] for item in reader["best"]["posts"]], ["Shared", "Solo"])
        self.assertEqual(reader["best"]["posts_total"], 2)

        for report in (reader, wrapped_report(self.author)):
            self.assertEqual(report["best"]["posts"][0]["upvotes"], 1)
            self.assertEqual(report["upvotes"]["received"]["posts"], 1)
            self.assertEqual(report["upvotes"]["received"]["total"], 1)
            self.assertEqual(report["upvotes"]["received"]["posts_top_percent"], 67)
            self.assertEqual(report["upvotes"]["received"]["top_percent"], 67)

        given = wrapped_report(voter)
        self.assertEqual(given["upvotes"]["given"]["total"], 1)
        self.assertEqual(given["upvotes"]["given"]["top_percent"], 34)
        self.assertEqual([item["slug"] for item in given["favorite_authors"]["posts"]], [self.author.slug])

    def test_deleted_favorites_do_not_take_slots_or_reduce_given_counts(self):
        for index in range(6):
            writer = create_approved_user(f"writer{index}")

            for number in range(2 if index == 0 else 1):
                post = self.post(f"Title {index}/{number}", author=writer)
                reply = Comment.objects.create(author=writer, post=post, text="reply")
                PostVote.objects.create(user=self.reader, post=post)
                CommentVote.objects.create(user=self.reader, post=post, comment=reply)

        Comment.objects.update(created_at=self.when)
        PostVote.objects.update(created_at=self.when)
        CommentVote.objects.update(created_at=self.when)
        self.warm()
        User.objects.filter(slug="writer0").update(deleted_at=self.when)
        report = self.get_report()
        self.assertEqual(report["upvotes"]["given"]["total"], 14)

        for kind in ("posts", "comments"):
            favorites = report["favorite_authors"][kind]
            self.assertEqual({item["slug"] for item in favorites}, {f"writer{i}" for i in range(1, 6)})

    def test_comment_total_precedes_the_top_three_limit(self):
        post = self.post("Discussion")

        for index in range(5):
            Comment.objects.create(author=self.reader, post=post, text=str(index))

        Comment.objects.update(created_at=self.when)
        self.warm()
        best = self.get_report()["best"]
        self.assertEqual(best["comments_total"], 5)
        self.assertEqual(len(best["comments"]), 3)
        login(self.client, self.author)
        self.assertEqual(self.client.get(self.url).json()["best"]["comments_total"], 0)

    def test_votes_favorites_best_and_awards(self):
        old = self.post("Before", published_at=datetime(2025, 3, 5))
        mine = self.post("Mine", author=self.reader)
        theirs = self.post("Other", type=Post.TYPE_THREAD)
        reply = Comment.objects.create(author=self.author, post=theirs, text="answer")
        own = Comment.objects.create(
            author=self.reader, post=theirs, text="mine", useragent="TelegramBot (like TwitterBot)",
        )
        Comment.objects.create(author=self.reader, post=theirs, text="deleted", is_deleted=True)
        Comment.objects.create(author=self.reader, post=theirs, text="another")
        Comment.objects.update(created_at=self.when)
        PostVote.objects.create(user=self.reader, post=old)
        PostVote.objects.create(user=self.author, post=mine, ipaddress="127.0.0.1")
        PostVote.objects.update(created_at=self.when)
        PostVote.objects.create(user=self.reader, post=theirs)
        PostVote.objects.filter(post=theirs).update(created_at=datetime(2026, 12, 23, 23))
        CommentVote.objects.create(user=self.reader, post=theirs, comment=reply, ipaddress="127.0.0.1")
        CommentVote.objects.create(user=self.author, post=theirs, comment=own)
        CommentVote.objects.update(created_at=self.when)
        badge = Badge.objects.create(code="kind", title="Kind")
        UserBadge.objects.create(from_user=self.reader, to_user=self.author, badge=badge, comment=reply)
        UserBadge.objects.create(from_user=self.author, to_user=self.reader, badge=badge, post=mine, note="secret")
        UserBadge.objects.update(created_at=self.when)
        achievement = Achievement.objects.create(code="award", name="Award", description="ok")
        UserAchievement.objects.create(user=self.reader, achievement=achievement)
        UserAchievement.objects.update(created_at=self.when)
        self.warm()
        report = self.get_report()
        with CaptureQueriesContext(connection) as queries:
            wrapped_report(self.reader)

        self.assertLessEqual(len(queries), 17)
        self.assertEqual(report["through"], "2026-12-23")
        self.assertEqual(report["upvotes"]["given"], {
            "posts": 1, "comments": 1, "total": 2, "top_percent": 100, "bot_percent": 50,
        })
        self.assertEqual(report["upvotes"]["received"]["total"], 2)
        self.assertEqual(report["upvotes"]["received"]["top_percent"], 100)
        self.assertEqual(report["best"]["bot_comment_percent"], 50)
        self.assertEqual(report["best"]["comments_total"], 2)
        self.assertEqual(report["best"]["posts"][0]["upvotes"], 1)
        self.assertEqual(report["best"]["posts"][0]["path"], mine.get_absolute_url())
        self.assertEqual(report["best"]["comments"][0]["text"], "mine")
        self.assertEqual(report["best"]["comments"][0]["path"], own.get_absolute_url())
        self.assertEqual(len(report["best"]["comments"]), 2)

        for group in ("posts", "comments"):
            favorite, = report["favorite_authors"][group]
            self.assertEqual(favorite["slug"], self.author.slug)
            self.assertEqual(favorite["upvotes"], 1)

        self.assertEqual(report["badges"]["received"][0]["sender"]["slug"], self.author.slug)
        self.assertEqual(report["badges"]["sent"][0]["kind"], "comment")
        self.assertEqual(report["badges"]["sent"][0]["post_title"], "Other")
        self.assertEqual(report["achievements"][0]["code"], "award")
        self.assertNotIn("secret", str(report))
        self.assertNotIn("@test.com", str(report))
        Comment.objects.filter(id=reply.id).update(is_deleted=True)
        self.assertEqual(self.get_report()["badges"]["sent"], [])

    def test_monthly_meme_threads_count_as_reading_and_keep_badges_but_never_compete(self):
        slugs = "30417 30701 30962 31250 31502 31759 31978 32241 32512 32755 33071 33345"

        for slug in slugs.split():
            meme = self.post("Monthly memes", slug=slug, type=Post.TYPE_THREAD)
            PostView.objects.create(user=self.reader, post=meme)
            PostVote.objects.create(user=self.reader, post=meme)

        regular = self.post("Monthly memes", type=Post.TYPE_THREAD, author=self.reader)
        PostVote.objects.create(user=self.author, post=regular, ipaddress="127.0.0.1")
        reply = Comment.objects.create(author=self.author, post=meme, text="meme")
        CommentVote.objects.create(user=self.reader, post=meme, comment=reply)
        Comment.objects.create(author=self.author, post=regular, text="regular")
        badge = Badge.objects.create(code="funny", title="Funny")
        UserBadge.objects.create(from_user=self.reader, to_user=self.author, badge=badge, comment=reply)
        PostView.objects.update(first_view_at=self.when)
        PostVote.objects.update(created_at=self.when)
        Comment.objects.update(created_at=self.when)
        CommentVote.objects.update(created_at=self.when)
        UserBadge.objects.update(created_at=self.when)
        self.warm()

        reader = self.get_report()
        self.assertEqual([item["id"] for item in reader["top_posts"]], [str(regular.id)])
        self.assertEqual(reader["reading"]["total"], 12)
        self.assertEqual(reader["reading"]["top_percent"], 100)
        self.assertEqual(reader["reading"]["first_posts"][0]["title"], "Monthly memes")
        self.assertEqual(reader["upvotes"]["given"]["total"], 0)
        self.assertIsNone(reader["upvotes"]["given"]["bot_percent"])
        self.assertEqual(reader["upvotes"]["received"]["top_percent"], 50)
        self.assertEqual(reader["favorite_authors"], {"posts": [], "comments": []})
        self.assertEqual(reader["badges"]["sent"][0]["code"], "funny")

        login(self.client, self.author)
        author = self.client.get(self.url).json()
        self.assertEqual(author["best"]["posts"], [])
        self.assertEqual(author["best"]["posts_total"], 0)
        self.assertEqual(author["best"]["comments_total"], 2)
        self.assertEqual([item["text"] for item in author["best"]["comments"]], ["regular"])
        self.assertEqual(author["upvotes"]["received"]["total"], 0)
        self.assertEqual(author["upvotes"]["given"]["top_percent"], 50)
        self.assertEqual(author["badges"]["received"][0]["code"], "funny")

    def test_limit_lists_and_isolate_users_and_clients(self):
        for index in range(6):
            writer = create_approved_user(f"author{index}")

            for number in range(index + 1):
                post = self.post(f"Title {index}/{number}", author=writer)
                PostVote.objects.create(user=self.reader, post=post)

        PostVote.objects.update(created_at=self.when)
        self.warm()
        report = self.get_report()
        self.assertEqual(len(report["top_posts"]), 10)
        self.assertEqual(report["upvotes"]["given"]["total"], 21)
        self.assertEqual([item["upvotes"] for item in report["favorite_authors"]["posts"]], [6, 5, 4, 3, 2])
        other = OAuth2App.objects.create(name="Another client", owner=self.reader, scope="openid")
        token = OAuth2Token.objects.create(
            user=writer, client_id=other.client_id, token_type="Bearer",
            access_token="another-token", refresh_token="another-refresh", scope="openid", expires_in=3600,
        )
        self.headers = {"Authorization": f"Bearer {token.access_token}"}
        report = self.get_report()
        self.assertEqual(report["upvotes"]["given"]["total"], 0)
        self.assertEqual(report["upvotes"]["received"]["total"], 6)
        self.assertEqual(report["best"]["posts_total"], 6)
        self.assertEqual(len(report["best"]["posts"]), 3)
        self.assertTrue(all(item["title"].startswith("Title 5/") for item in report["best"]["posts"]))
        OAuth2Token.objects.filter(id=token.id).update(revoked=True)
        self.assertEqual(self.client.get(self.url, headers=self.headers).status_code, 400)
