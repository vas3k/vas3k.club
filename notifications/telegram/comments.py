from django.urls import reverse
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from club import settings
from common.regexp import USERNAME_RE
from notifications.telegram.common import send_telegram_rich_message, Chat, render_html_message, CLUB_ONLINE
from notifications.telegram.moderation import notify_moderators_on_mention
from posts.models.post import Post
from posts.models.subscriptions import PostSubscription
from users.models.friends import Friend
from users.models.mute import UserMuted
from users.models.user import User


def send_comment_notification(chat, template, comment, comment_url, reply_markup=None):
    return send_telegram_rich_message(
        chat=chat,
        html_text=render_html_message(template, comment=comment, comment_url=comment_url, is_rich=True),
        fallback_text=render_html_message(template, comment=comment),
        reply_markup=reply_markup,
    )


def notify_on_comment_created(comment):
    notified_user_ids = set()
    muted_author_user_ids = set(
        UserMuted.who_muted_user(comment.author_id).values_list("user_from_id", flat=True)
    )

    comment_url = settings.APP_HOST + reverse("show_comment", kwargs={
        "post_slug": comment.post.slug,
        "comment_id": comment.id,
    })
    comment_reply_markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👍", callback_data=f"upvote_comment:{comment.id}"),
            InlineKeyboardButton("🔗", url=comment_url),
            InlineKeyboardButton("🔕", callback_data=f"unsubscribe:{comment.post_id}"),
        ],
    ])

    # notify post subscribers
    post_subscribers = PostSubscription.post_subscribers(comment.post)
    for post_subscriber in post_subscribers:
        if post_subscriber.user_id in muted_author_user_ids:
            continue

        if post_subscriber.user.telegram_id and comment.author != post_subscriber.user:
            # respect subscription type (i.e. all comments vs top level only)
            if post_subscriber.type == PostSubscription.TYPE_ALL_COMMENTS \
                    or (post_subscriber.type == PostSubscription.TYPE_TOP_LEVEL_ONLY and not comment.reply_to_id):
                send_comment_notification(
                    chat=Chat(id=post_subscriber.user.telegram_id),
                    template="comment_to_post.html",
                    comment=comment,
                    comment_url=comment_url,
                    reply_markup=comment_reply_markup,
                )
                notified_user_ids.add(post_subscriber.user.id)

    # notify thread author on reply (note: do not notify yourself)
    if comment.reply_to:
        thread_author = comment.reply_to.author
        if thread_author.telegram_id \
                and comment.author != thread_author \
                and thread_author.id not in notified_user_ids \
                and thread_author.id not in muted_author_user_ids:
            send_comment_notification(
                chat=Chat(id=thread_author.telegram_id),
                template="comment_to_thread.html",
                comment=comment,
                comment_url=comment_url,
                reply_markup=comment_reply_markup,
            )
            notified_user_ids.add(thread_author.id)

    # post top level comments to "online" channel
    if not comment.reply_to and comment.post.visibility != Post.VISIBILITY_DRAFT:
        send_comment_notification(
            chat=CLUB_ONLINE,
            template="channel_comment_announce.html",
            comment=comment,
            comment_url=comment_url,
        )

    # post top level comments to "rooms" (if necessary)
    if not comment.reply_to and not comment.post.is_draft and not comment.post.is_waiting_for_moderation:
        if comment.post.room_id and comment.post.room.chat_id and comment.post.room.send_new_comments_to_chat:
            send_comment_notification(
                chat=Chat(id=comment.post.room.chat_id),
                template="channel_comment_announce.html",
                comment=comment,
                comment_url=comment_url,
            )

    # notify friends about your comments (not replies)
    if not comment.reply_to and comment.post.visibility != Post.VISIBILITY_DRAFT:
        friends = Friend.friends_for_user(comment.author)
        for friend in friends:
            if friend.user_from.telegram_id \
                    and friend.is_subscribed_to_comments \
                    and friend.user_from.id not in notified_user_ids:
                send_comment_notification(
                    chat=Chat(id=friend.user_from.telegram_id),
                    template="friend_comment.html",
                    comment=comment,
                    comment_url=comment_url,
                    reply_markup=comment_reply_markup,
                )
                notified_user_ids.add(friend.user_from.id)

    # parse @nicknames and notify their users
    all_usernames = USERNAME_RE.findall(comment.text)

    if settings.MODERATOR_USERNAME in all_usernames:
        notify_moderators_on_mention(comment)

    usernames = {u for u in all_usernames if u != settings.MODERATOR_USERNAME}
    mentioned_users = User.objects.in_bulk(usernames, field_name="slug")

    for user in mentioned_users.values():
        if user.id in muted_author_user_ids:
            continue

        if user.telegram_id and user.id not in notified_user_ids:
            send_comment_notification(
                chat=Chat(id=user.telegram_id),
                template="comment_mention.html",
                comment=comment,
                comment_url=comment_url,
                reply_markup=comment_reply_markup,
            )
            notified_user_ids.add(user.id)
