"""Frozen Club-wide aggregates and a live, member-scoped annual report."""

import json
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from math import ceil
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db.models import Count, Max, Q, Window
from django.urls import reverse

from badges.models import UserBadge
from comments.models import Comment, CommentVote
from helpdeskbot.models import Answer, Question
from posts.models.post import Post
from posts.models.views import PostView
from posts.models.votes import PostVote
from rooms.models import Room
from users.models.achievements import UserAchievement
from users.models.user import User


BERLIN = ZoneInfo("Europe/Berlin")
SNAPSHOT = Path("/tmp/wrapped2026.json")
YEAR = 2026
MEME_THREAD_SLUGS = (
    "30417", "30701", "30962", "31250", "31502", "31759",
    "31978", "32241", "32512", "32755", "33071", "33345",
)


def visible_posts():
    return Post.objects.filter(
        visibility=Post.VISIBILITY_EVERYWHERE,
        deleted_at__isnull=True,
        published_at__isnull=False,
        is_room_only=False,
    ).exclude(moderation_status__in=[Post.MODERATION_PENDING, Post.MODERATION_REJECTED])


def visible_comments():
    return Comment.visible_objects().select_related(None).filter(
        is_deleted=False, post_id__in=visible_posts().values("id"),
    )


def post_path(post_type, slug, comment_id=None):
    path = reverse("show_post", kwargs={"post_type": post_type, "post_slug": slug})
    return f"{path}#comment-{comment_id}" if comment_id else path


def most_frequent(counts):
    return min(counts, key=lambda value: (-counts[value], value), default=None)


class WrappedWindow:
    def __init__(self, generated_at, through):
        self.start = datetime(YEAR, 1, 1, tzinfo=BERLIN).astimezone(timezone.utc).replace(tzinfo=None)
        midnight = datetime.combine(through + timedelta(days=1), datetime.min.time(), BERLIN)
        self.end = midnight.astimezone(timezone.utc).replace(tzinfo=None)
        self.period = {"created_at__gte": self.start, "created_at__lt": self.end}
        self.active = User.objects.filter(
            created_at__lte=generated_at,
            deleted_at__isnull=True, moderation_status=User.MODERATION_STATUS_APPROVED,
            membership_expires_at__gte=generated_at, last_activity_at__gte=self.start,
        ).exclude(Q(is_banned_until__gt=generated_at) & ~Q(roles__contains=[User.ROLE_GOD])).order_by()
        self.posts = visible_posts().filter(published_at__lt=self.end)
        self.comments = visible_comments().filter(created_at__lt=self.end, post__published_at__lt=self.end)
        self.published = self.posts.filter(published_at__gte=self.start)
        self.rated_posts = self.published.exclude(slug__in=MEME_THREAD_SLUGS).annotate(
            votes_in_year=Count(
                "voters", filter=Q(voters__created_at__gte=self.start, voters__created_at__lt=self.end),
            ),
        ).order_by("-votes_in_year", "id")
        self.views = PostView.objects.filter(
            first_view_at__gte=self.start, first_view_at__lt=self.end, user_id__isnull=False,
        )
        self.votes = {
            "posts": PostVote.objects.filter(post_id__in=self.posts.values("id"), **self.period),
            "comments": CommentVote.objects.filter(comment_id__in=self.comments.values("id"), **self.period),
        }

        for kind, votes in self.votes.items():
            self.votes[kind] = votes.exclude(post__slug__in=MEME_THREAD_SLUGS)


def build_snapshot(now):
    generated_at = now.astimezone(timezone.utc).replace(tzinfo=None)
    through = min(now.astimezone(BERLIN).date(), date(YEAR, 12, 25))
    window = WrappedWindow(generated_at, through)
    top_posts = list(window.rated_posts.values_list("id", "votes_in_year")[:10])
    starting_with_how = 0

    for title in window.published.order_by().values_list("title", flat=True).iterator():
        first_word = re.search(r"[^\W_]+", title.casefold())

        if first_word and first_word.group() == "как":
            starting_with_how += 1

    cohort = dict(window.active.values_list("slug", "id"))
    views = window.views.filter(post_id__in=window.posts.values("id")).exclude(post__slug__in=MEME_THREAD_SLUGS)
    scores = {
        "reading": Counter(dict(views.values_list("user_id").annotate(total=Count("id")).order_by())),
        "received_posts": Counter(),
        "received_comments": Counter(dict(
            window.votes["comments"].values_list("comment__author_id").annotate(total=Count("id")).order_by()
        )),
        "given": Counter(),
    }
    post_votes = window.votes["posts"].values_list("post__author_id", "post__coauthors").annotate(
        total=Count("id"),
    ).order_by()

    for author_id, coauthors, total in post_votes:
        recipients = {author_id} | {cohort[slug] for slug in coauthors if slug in cohort}

        for recipient in recipients:
            scores["received_posts"][recipient] += total

    for votes in window.votes.values():
        scores["given"].update(dict(votes.values_list("user_id").annotate(total=Count("id")).order_by()))

    scores["received"] = scores["received_posts"] + scores["received_comments"]
    thresholds = {}

    for metric, counts in scores.items():
        frequencies = Counter(counts[user_id] for user_id in cohort.values())
        rank = 0
        cutoffs = {}

        # Equal scores share the last rank in the group. Keep only the lowest score per percentage.
        for score in sorted(frequencies, reverse=True):
            rank += frequencies[score]
            cutoffs[ceil(100 * rank / len(cohort))] = score

        thresholds[metric] = list(cutoffs.items())

    return {
        "year": YEAR, "through": through.isoformat(), "generated_at": generated_at.isoformat() + "Z",
        "top_posts": [(str(post_id), votes) for post_id, votes in top_posts],
        "club_stats": {"posts_starting_with_how": starting_with_how}, "thresholds": thresholds,
    }


def collect_reading(window, user, top_ids):
    views = window.views.filter(user=user)
    days = Counter()
    months = Counter()
    ranked_reads = 0
    read = set()

    for post_id, viewed, slug in views.filter(post_id__in=window.posts.values("id")).values_list(
        "post_id", "first_view_at", "post__slug",
    ).iterator():
        local = viewed.replace(tzinfo=timezone.utc).astimezone(BERLIN)
        days[local.isoweekday()] += 1
        months[local.month] += 1
        ranked_reads += slug not in MEME_THREAD_SLUGS

        if str(post_id) in top_ids:
            read.add(str(post_id))

    # Do not silently promote a later open to first if the original post is hidden.
    first_posts = list(views.filter(post__published_at__lt=window.end).order_by(
        "first_view_at", "post_id",
    ).values_list("first_view_at", "post_id")[:3])
    return days, months, ranked_reads, read, first_posts


def collect_infodesk(user, period):
    published = Question.objects.exclude(channel_msg_id__isnull=True).exclude(channel_msg_id="")
    asked = published.filter(**period, user=user).order_by().values_list(
        "room_id",
    ).annotate(total=Count("id"), latest=Max("created_at"))
    answered = Answer.objects.filter(
        **period, user=user, question__in=published, question__user_id__isnull=False,
    ).exclude(question__user_id=user.id).order_by().values_list(
        "question__room_id",
    ).annotate(total=Count("question_id", distinct=True), latest=Max("created_at"))
    stats = {"questions_asked": 0, "questions_answered": 0, "favorite_room": None}
    rooms = {}

    for metric, groups in (("questions_asked", asked), ("questions_answered", answered)):
        for room, total, latest in groups:
            stats[metric] += total

            if room:
                count, last = rooms.get(room, (0, latest))
                rooms[room] = (count + total, max(last, latest))

    if rooms:
        slug = max(rooms, key=lambda room: (*rooms[room], room))
        stats["favorite_room"] = Room.objects.filter(slug=slug, is_visible=True).values_list("title", flat=True).first()

    return stats


def top_percent(thresholds, metric, score):
    cutoffs = thresholds.get(metric)

    if not cutoffs:
        return None

    for percent, minimum in cutoffs:
        if score >= minimum:
            return percent

    return 100


def wrapped_report(user):
    try:
        summary = json.loads(SNAPSHOT.read_bytes())
    except FileNotFoundError:
        return None

    generated_at = datetime.fromisoformat(summary["generated_at"]).replace(tzinfo=None)
    window = WrappedWindow(generated_at, date.fromisoformat(summary["through"]))
    thresholds = summary.pop("thresholds")
    top_ids = {item[0] for item in summary["top_posts"]}
    days, months, ranked_reads, read, first_posts = collect_reading(window, user, top_ids)
    best_posts = list(window.rated_posts.filter(
        Q(author=user) | Q(coauthors__contains=[user.slug]),
    ).exclude(type=Post.TYPE_INTRO).annotate(
        posts_total=Window(Count("*")),
    ).values_list("id", "votes_in_year", "posts_total", named=True)[:3])
    post_ids = top_ids.union(str(item.id) for item in best_posts)
    post_ids.update(str(post_id) for viewed, post_id in first_posts)
    posts = {
        str(post.id): post
        for post in window.posts.filter(id__in=post_ids).values_list(
            "id", "title", "author_id", "coauthors", "type", "slug", named=True,
        )
    }
    received = Counter()
    given = Counter()
    bot_votes = 0
    favorites = {"posts": [], "comments": []}

    for kind, votes in window.votes.items():
        target = "post" if kind == "posts" else "comment"
        author = f"{target}__author_id"
        recipient = Q(**{author: user.id})

        if kind == "posts":
            recipient |= Q(post__coauthors__contains=[user.slug])

        received[kind] = votes.filter(recipient).count()
        pairs = votes.filter(user=user).values_list(author, f"{target}__author__deleted_at").annotate(
            count=Count("id"), bot_count=Count("id", filter=Q(ipaddress__isnull=True)),
        ).order_by("-count", author)

        for author_id, deleted_at, count, bot_count in pairs:
            given[kind] += count
            bot_votes += bot_count

            if author_id and not deleted_at and author_id != user.id and len(favorites[kind]) < 5:
                favorites[kind].append((author_id, count))

    if not window.active.filter(id=user.id).exists():
        thresholds = {}

    replies = window.comments.filter(author=user, created_at__gte=window.start)
    counts = replies.aggregate(total=Count("id"), bot=Count("id", filter=Q(useragent="TelegramBot (like TwitterBot)")))
    best_comments = replies.exclude(post__slug__in=MEME_THREAD_SLUGS).annotate(
        votes_in_year=Count("votes", filter=Q(votes__created_at__gte=window.start, votes__created_at__lt=window.end)),
    ).order_by("-votes_in_year", "id").values_list(
        "id", "text", "created_at", "votes_in_year", "post__type", "post__slug", named=True,
    )[:3]
    for_post = Q(comment_id__isnull=True, post_id__in=visible_posts().values("id"))
    for_comment = Q(comment_id__in=visible_comments().values("id"))
    awards = UserBadge.objects.filter(
        Q(from_user=user) | Q(to_user=user), **window.period,
    ).filter(for_post | for_comment).order_by("created_at", "id").values_list(
        "from_user_id", "to_user_id", "badge_id", "created_at", "comment_id", "post__title", "comment__post__title",
        named=True,
    )
    author_ids = {item[0] for group in favorites.values() for item in group}
    author_ids.update(post.author_id for post in posts.values())
    author_ids.update(award.from_user_id if award.to_user_id == user.id else award.to_user_id for award in awards)
    authors = {
        author.id: {"slug": author.slug, "full_name": author.full_name, "avatar": author.get_avatar()}
        for author in User.objects.filter(id__in=author_ids, deleted_at__isnull=True)
    }
    top_posts = []

    for post_id, votes in summary["top_posts"]:
        post = posts.get(post_id)

        if post:
            own = post.author_id == user.id or user.slug in post.coauthors
            top_posts.append({
                "id": post_id, "title": post.title, "author": authors.get(post.author_id), "upvotes": votes,
                "path": post_path(post.type, post.slug), "is_own": own, "is_read": own or post_id in read,
            })

    summary["top_posts"] = top_posts
    opened = []

    if first_posts and str(first_posts[0][1]) in posts:
        opened = [
            {
                "id": str(post_id), "title": post.title, "author": authors.get(post.author_id),
                "first_view_at": viewed.isoformat() + "Z",
            }
            for viewed, post_id in first_posts if (post := posts.get(str(post_id)))
        ]

    for kind, group in favorites.items():
        favorites[kind] = [
            {**authors[author_id], "upvotes": votes} for author_id, votes in group if author_id in authors
        ]

    badges = {"received": [], "sent": []}

    for award in awards:
        incoming = award.to_user_id == user.id
        contact = award.from_user_id if incoming else award.to_user_id
        badges["received" if incoming else "sent"].append({
            "kind": "comment" if award.comment_id else "post",
            "post_title": award.comment__post__title if award.comment_id else award.post__title,
            "code": award.badge_id, "created_at": award.created_at.isoformat() + "Z",
            "sender" if incoming else "recipient": authors.get(contact),
        })

    achievements = UserAchievement.objects.filter(
        user=user, achievement__is_visible=True, **window.period,
    ).select_related("achievement").order_by("-created_at", "id")
    return {
        **summary,
        "reading": {
            "total": days.total(), "top_percent": top_percent(thresholds, "reading", ranked_reads),
            "most_active_weekday": most_frequent(days),
            "most_active_month": most_frequent(months), "first_posts": opened,
        },
        "upvotes": {
            "received": {
                **received, "total": received.total(),
                "top_percent": top_percent(thresholds, "received", received.total()),
                "posts_top_percent": top_percent(thresholds, "received_posts", received["posts"]),
                "comments_top_percent": top_percent(thresholds, "received_comments", received["comments"]),
            },
            "given": {
                **given, "total": given.total(), "top_percent": top_percent(thresholds, "given", given.total()),
                "bot_percent": round(100 * bot_votes / given.total(), 2) if given.total() else None,
            },
        },
        "favorite_authors": favorites,
        "best": {
            "posts_total": best_posts[0].posts_total if best_posts else 0,
            "posts": [
                {
                    "id": str(item.id), "title": post.title, "path": post_path(post.type, post.slug),
                    "upvotes": item.votes_in_year,
                }
                for item in best_posts if (post := posts.get(str(item.id)))
            ],
            "comments": [
                {
                    "id": str(item.id), "text": item.text, "upvotes": item.votes_in_year,
                    "path": post_path(item.post__type, item.post__slug, item.id),
                    "created_at": item.created_at.isoformat() + "Z",
                }
                for item in best_comments
            ],
            "comments_total": counts["total"],
            "bot_comment_percent": round(100 * counts["bot"] / counts["total"], 2) if counts["total"] else None,
        },
        "badges": badges,
        "achievements": [
            {
                "code": item.achievement_id, "name": item.achievement.name, "image": item.achievement.image,
                "description": item.achievement.description, "created_at": item.created_at.isoformat() + "Z",
            }
            for item in achievements
        ],
        "infodesk": collect_infodesk(user, window.period),
    }
