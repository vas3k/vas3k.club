"""One shared snapshot of Club activity, with live visibility checks on read."""

import json
import re
from bisect import insort
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from math import ceil
from zoneinfo import ZoneInfo

from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Count, F, Max, Q
from django_redis import get_redis_connection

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
SNAPSHOT = "club:wrapped:2026:v5"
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


def most_frequent(counts):
    return min(counts, key=lambda value: (-counts[value], value), default=None)


class MemberStats:
    def __init__(self):
        self.days = Counter()
        self.months = Counter()
        self.ranked_reads = 0
        self.first_posts = []
        self.read = []
        self.received = Counter()
        self.given = Counter()
        self.bot_votes = 0
        self.favorite = {"posts": [], "comments": []}
        self.best = {"posts": [], "comments": []}
        self.comments = 0
        self.bot_comments = 0
        self.badges = {"received": [], "sent": []}
        self.achievements = []
        self.infodesk = {"questions_asked": 0, "questions_answered": 0, "favorite_room": None}
        self.ranks = {}

    def serialize(self):
        votes = {}

        for key, counts in (("received", self.received), ("given", self.given)):
            votes[key] = {
                "posts": counts["posts"], "comments": counts["comments"], "total": counts.total(),
                "top_percent": self.ranks.get(key),
            }

        votes["received"]["posts_top_percent"] = self.ranks.get("received_posts")
        votes["received"]["comments_top_percent"] = self.ranks.get("received_comments")
        votes["given"]["bot_percent"] = (
            round(100 * self.bot_votes / self.given.total(), 2) if self.given.total() else None
        )

        return {
            "reading": {
                "total": self.days.total(), "top_percent": self.ranks.get("reading"),
                "most_active_weekday": most_frequent(self.days), "most_active_month": most_frequent(self.months),
                "first_posts": self.first_posts,
            },
            "read": self.read,
            "upvotes": votes,
            "favorite_authors": self.favorite,
            "best": {
                **self.best,
                "comments_total": self.comments,
                "bot_comment_percent": round(100 * self.bot_comments / self.comments, 2) if self.comments else None,
            },
            "badges": self.badges,
            "achievements": self.achievements,
            "infodesk": self.infodesk,
        }


def collect_reading(members, posts, meme_ids, start, end):
    top_posts = []
    starting_with_how = 0
    published = posts.filter(published_at__gte=start).annotate(
        votes_in_year=Count("voters", filter=Q(voters__created_at__gte=start, voters__created_at__lt=end)),
    ).order_by("-votes_in_year", "id")

    titles = published.values_list("id", "author_id", "title", "votes_in_year")

    for post_id, author_id, title, votes in titles.iterator():
        first_word = re.search(r"[^\W_]+", title.casefold())

        if first_word and first_word.group() == "как":
            starting_with_how += 1

        if post_id in meme_ids:
            continue

        if len(top_posts) < 10:
            top_posts.append((post_id, votes))

        best = members[author_id].best["posts"]

        if len(best) < 3:
            best.append((post_id, votes))

    top_ids = {post_id for post_id, votes in top_posts}
    views = PostView.objects.filter(
        first_view_at__gte=start, first_view_at__lt=end, user_id__isnull=False, post_id__in=posts.values("id"),
    ).order_by().values_list("user_id", "post_id", "first_view_at")

    for user_id, post_id, viewed in views.iterator(chunk_size=10000):
        member = members[user_id]
        local = viewed.replace(tzinfo=timezone.utc).astimezone(BERLIN)
        member.days[local.isoweekday()] += 1
        member.months[local.month] += 1
        member.ranked_reads += post_id not in meme_ids

        if post_id in top_ids:
            member.read.append(post_id)

        if len(member.first_posts) < 3 or (viewed, post_id) < member.first_posts[-1]:
            insort(member.first_posts, (viewed, post_id))
            del member.first_posts[3:]

    return top_posts, {"posts_starting_with_how": starting_with_how}


def collect_infodesk(members, period):
    published = Question.objects.exclude(channel_msg_id__isnull=True).exclude(channel_msg_id="")
    asked = published.filter(**period, user_id__isnull=False).order_by().values_list(
        "user_id", "room_id",
    ).annotate(total=Count("id"), latest=Max("created_at"))
    answered = Answer.objects.filter(
        **period, user_id__isnull=False, question__in=published, question__user_id__isnull=False,
    ).exclude(user_id=F("question__user_id")).order_by().values_list(
        "user_id", "question__room_id",
    ).annotate(total=Count("question_id", distinct=True), latest=Max("created_at"))

    rooms = defaultdict(dict)

    for metric, groups in (("questions_asked", asked), ("questions_answered", answered)):
        for user_id, room, total, latest in groups.iterator():
            members[user_id].infodesk[metric] += total

            if room:
                count, last = rooms[user_id].get(room, (0, latest))
                rooms[user_id][room] = (count + total, max(last, latest))

    for user_id, scores in rooms.items():
        members[user_id].infodesk["favorite_room"] = max(scores, key=lambda slug: (*scores[slug], slug))


def rank_members(cohort, metric, score):
    # A tie takes the last position in its group, including the group with zero activity.
    groups = defaultdict(list)

    for member in cohort:
        groups[score(member)].append(member)

    rank = 0

    for value in sorted(groups, reverse=True):
        rank += len(groups[value])
        percent = ceil(100 * rank / len(cohort))

        for member in groups[value]:
            member.ranks[metric] = percent


def build_snapshot(now):
    utc_now = now.astimezone(timezone.utc).replace(tzinfo=None)
    today = now.astimezone(BERLIN).date()
    cutoff = min(today, date(YEAR, 12, 25))
    start = datetime(YEAR, 1, 1, tzinfo=BERLIN).astimezone(timezone.utc).replace(tzinfo=None)
    end = datetime.combine(cutoff + timedelta(days=1), datetime.min.time(), BERLIN)
    end = end.astimezone(timezone.utc).replace(tzinfo=None)
    period = {"created_at__gte": start, "created_at__lt": end}
    members = defaultdict(MemberStats)
    active = User.objects.filter(
        deleted_at__isnull=True, moderation_status=User.MODERATION_STATUS_APPROVED,
        membership_expires_at__gte=utc_now,
        last_activity_at__gte=start, last_activity_at__lt=end,
    ).exclude(
        Q(is_banned_until__gt=utc_now) & ~Q(roles__contains=[User.ROLE_GOD])
    ).order_by()
    cohort = [members[user_id] for user_id in active.values_list("id", flat=True).iterator()]
    posts = visible_posts().filter(published_at__lt=end)
    comments = visible_comments().filter(created_at__lt=end, post__published_at__lt=end)
    meme_ids = set(posts.filter(slug__in=MEME_THREAD_SLUGS).values_list("id", flat=True))
    top_posts, club_stats = collect_reading(members, posts, meme_ids, start, end)
    collect_infodesk(members, period)

    for kind, model, target, objects in (
        ("posts", PostVote, "post", posts),
        ("comments", CommentVote, "comment", comments),
    ):
        votes = model.objects.filter(**period, **{f"{target}_id__in": objects.values("id")}).exclude(
            post_id__in=meme_ids,
        )
        pairs = votes.values_list("user_id", f"{target}__author_id").annotate(
            count=Count("id"), bot_count=Count("id", filter=Q(ipaddress__isnull=True)),
        ).order_by("user_id", "-count", f"{target}__author_id")

        for voter, author, count, bot_count in pairs.iterator():
            if author:
                members[author].received[kind] += count

            if voter:
                members[voter].given[kind] += count
                members[voter].bot_votes += bot_count

                favorites = members[voter].favorite[kind]

                if author and author != voter and len(favorites) < 5:
                    favorites.append((author, count))

    replies = comments.filter(author_id__isnull=False, created_at__gte=start).annotate(
        votes_in_year=Count("votes", filter=Q(votes__created_at__gte=start, votes__created_at__lt=end)),
    ).order_by("-votes_in_year", "id").values_list("id", "post_id", "author_id", "useragent", "votes_in_year")

    for comment_id, post_id, author_id, agent, votes in replies.iterator():
        member = members[author_id]
        member.comments += 1
        member.bot_comments += agent == "TelegramBot (like TwitterBot)"

        if post_id not in meme_ids and len(member.best["comments"]) < 3:
            member.best["comments"].append((comment_id, votes))

    awards = UserBadge.objects.filter(**period).order_by("created_at", "id")

    for badge_id, sender, recipient in awards.values_list("id", "from_user_id", "to_user_id").iterator():
        members[recipient].badges["received"].append(badge_id)

        if sender:
            members[sender].badges["sent"].append(badge_id)

    achievements = UserAchievement.objects.filter(**period, achievement__is_visible=True).order_by("-created_at", "id")

    for item_id, user_id in achievements.values_list("id", "user_id").iterator():
        members[user_id].achievements.append(item_id)

    rank_members(cohort, "reading", lambda member: member.ranked_reads)
    rank_members(cohort, "received_posts", lambda member: member.received["posts"])
    rank_members(cohort, "received_comments", lambda member: member.received["comments"])
    rank_members(cohort, "received", lambda member: member.received.total())
    rank_members(cohort, "given", lambda member: member.given.total())

    summary = {
        "year": YEAR, "through": cutoff, "generated_at": utc_now.isoformat() + "Z",
        "top_posts": top_posts, "club_stats": club_stats,
    }
    snapshot = {"summary": json.dumps(summary, cls=DjangoJSONEncoder)}

    for user_id, member in members.items():
        snapshot[str(user_id)] = json.dumps(member.serialize(), cls=DjangoJSONEncoder)

    return snapshot


def wrapped_report(user):
    shared, personal = get_redis_connection("default").hmget(SNAPSHOT, ["summary", str(user.id)])

    if not shared:
        return None

    summary = json.loads(shared)
    report = json.loads(personal) if personal else MemberStats().serialize()
    room = report["infodesk"]["favorite_room"]

    if room:
        report["infodesk"]["favorite_room"] = Room.objects.filter(
            slug=room, is_visible=True,
        ).values_list("title", flat=True).first()

    first_posts = report["reading"]["first_posts"]
    read = set(report.pop("read"))
    best = report["best"]
    post_ids = {item[0] for item in summary["top_posts"] + best["posts"]}

    post_ids.update(post_id for viewed, post_id in first_posts)

    # Resolve mutable content at read time so the snapshot cannot reveal a removed post or comment.
    posts = {
        str(post.id): post
        for post in visible_posts().filter(id__in=post_ids).values_list(
            "id", "title", "author_id", "coauthors", named=True,
        )
    }
    badge_ids = report["badges"]["received"] + report["badges"]["sent"]
    for_post = Q(comment_id__isnull=True, post_id__in=visible_posts().values("id"))
    for_comment = Q(comment_id__in=visible_comments().values("id"))
    awards = UserBadge.objects.filter(
        Q(from_user=user) | Q(to_user=user), id__in=badge_ids,
    ).filter(for_post | for_comment).order_by("created_at", "id").values_list(
        "from_user_id", "to_user_id", "badge_id", "created_at", "comment_id", "post__title", "comment__post__title",
        named=True,
    )
    favorites = report["favorite_authors"]
    author_ids = {item[0] for group in favorites.values() for item in group}
    author_ids.update(post.author_id for post in posts.values())
    author_ids.update(award.from_user_id if award.to_user_id == user.id else award.to_user_id for award in awards)
    authors = {
        str(author.id): {"slug": author.slug, "full_name": author.full_name, "avatar": author.get_avatar()}
        for author in User.objects.filter(id__in=author_ids, deleted_at__isnull=True)
    }
    top_posts = []

    for post_id, votes in summary["top_posts"]:
        post = posts.get(post_id)

        if not post:
            continue

        own = post.author_id == user.id or user.slug in post.coauthors
        top_posts.append({
            "id": post_id, "title": post.title, "author": authors.get(str(post.author_id)), "upvotes": votes,
            "is_own": own, "is_read": own or post_id in read,
        })

    summary["top_posts"] = top_posts
    report["reading"]["first_posts"] = []

    if first_posts and first_posts[0][1] in posts:
        for viewed, post_id in first_posts:
            post = posts.get(post_id)

            if post:
                report["reading"]["first_posts"].append({
                    "id": post_id, "title": post.title, "author": authors.get(str(post.author_id)),
                    "first_view_at": viewed + "Z",
                })

    for kind, group in favorites.items():
        favorites[kind] = [
            {**authors[author_id], "upvotes": votes} for author_id, votes in group if author_id in authors
        ]

    best["posts"] = [
        {"id": post_id, "title": posts[post_id].title, "upvotes": votes}
        for post_id, votes in best["posts"] if post_id in posts and posts[post_id].author_id == user.id
    ]
    comments = {
        str(comment.id): comment for comment in visible_comments().filter(
            author=user, id__in=[item[0] for item in best["comments"]]
        )
    }
    best["comments"] = [
        {
            "id": comment_id, "text": comments[comment_id].text, "upvotes": votes,
            "created_at": comments[comment_id].created_at.isoformat() + "Z",
        }
        for comment_id, votes in best["comments"] if comment_id in comments
    ]
    report["badges"] = {"received": [], "sent": []}

    for award in awards:
        received = award.to_user_id == user.id
        contact = award.from_user_id if received else award.to_user_id
        report["badges"]["received" if received else "sent"].append({
            "kind": "comment" if award.comment_id else "post",
            "post_title": award.comment__post__title if award.comment_id else award.post__title,
            "code": award.badge_id, "created_at": award.created_at.isoformat() + "Z",
            "sender" if received else "recipient": authors.get(str(contact)),
        })

    achievements = UserAchievement.objects.filter(
        user=user, id__in=report["achievements"], achievement__is_visible=True,
    ).select_related("achievement").order_by("-created_at", "id")
    report["achievements"] = [
        {
            "code": item.achievement_id, "name": item.achievement.name, "image": item.achievement.image,
            "description": item.achievement.description, "created_at": item.created_at.isoformat() + "Z",
        }
        for item in achievements
    ]
    return {**summary, **report}
