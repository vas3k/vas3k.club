import logging

from django.urls import reverse
from telegram import LinkPreviewOptions, Update
from telegram.constants import ParseMode
from telegram.ext import CallbackContext

from bot.config import MIN_COMMENT_LEN, SKIP_COMMANDS, COMMENT_EMOJI_RE, POST_EMOJI_RE
from bot.handlers.common import get_club_user, get_club_comment, get_club_post, extract_rich_message_text
from bot.decorators import is_club_member, ensure_fresh_db_connection
from club import settings
from club.exceptions import AccessDenied, NotFound
from comments.helpers import publish_comment
from comments.models import Comment
from comments.rate_limits import is_comment_rate_limit_exceeded
from posts.models.post import Post

log = logging.getLogger(__name__)


@ensure_fresh_db_connection
async def comment(update: Update, context: CallbackContext) -> None:
    log.info("Comment handler triggered")

    reply_message = update.message.reply_to_message
    api_kwargs = getattr(reply_message, "api_kwargs", None)
    rich_text = extract_rich_message_text(api_kwargs.get("rich_message")) if isinstance(api_kwargs, dict) else ""
    reply_text_start = (
        reply_message.text or
        reply_message.caption or
        rich_text or
        ""
    )[:10]

    log.info("Original message start: %s", reply_text_start)

    if COMMENT_EMOJI_RE.match(reply_text_start):
        return await reply_to_comment(update, context)

    if POST_EMOJI_RE.match(reply_text_start):
        return await comment_to_post(update, context)

    # skip normal replies
    log.info("Skipping...")
    return None


@is_club_member
async def reply_to_comment(update: Update, context: CallbackContext) -> None:
    log.info("Reply_to_comment handler triggered")

    user = await get_club_user(update)
    if not user:
        log.info("User not found")
        return None

    comment = await get_club_comment(update)
    if not comment:
        log.info("Original comment not found. Skipping.")
        return None

    # closed posts and deleted comments are rejected on publishing with their own messages
    if comment.post.is_commentable and not comment.is_deleted and is_comment_rate_limit_exceeded(comment.post, user):
        await update.message.reply_text(
            f"🙅‍♂️ Извините, вы комментировали слишком часто и достигли дневного лимита"
        )
        return None

    text = update.message.text or update.message.caption
    if not text:
        await update.message.reply_text(
            f"😣 Сорян, я пока умею только в текстовые реплаи"
        )
        return None

    for skip_word in SKIP_COMMANDS:
        if skip_word in text:
            return None

    # max 3 levels of comments are allowed
    # (don't move replies to deleted comments, they must be rejected on publishing)
    reply_to = comment
    if not comment.is_deleted and comment.reply_to_id and comment.reply_to.reply_to_id:
        reply_to = comment.reply_to

    try:
        reply = publish_comment(Comment(
            author=user,
            post=comment.post,
            reply_to=reply_to,
            text=f"@{comment.author.slug}, {text}",
            useragent="TelegramBot (like TwitterBot)",
            metadata={
                "telegram": update.to_dict()
            }
        ))
    except AccessDenied:
        await update.message.reply_text(
            "🙅‍♂️ Комментарии к этому посту закрыты"
        )
        return None
    except NotFound:
        await update.message.reply_text(
            "😣 Этот комментарий удалили, ответить на него уже нельзя"
        )
        return None

    new_comment_url = settings.APP_HOST + reverse("show_comment", kwargs={
        "post_slug": reply.post.slug,
        "comment_id": reply.id
    })

    await update.message.reply_text(
        f"➜ <a href=\"{new_comment_url}\">Отвечено</a> 👍",
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True)
    )

    return None


@is_club_member
async def comment_to_post(update: Update, context: CallbackContext) -> None:
    log.info("Reply_to_post handler triggered")

    user = await get_club_user(update)
    if not user:
        log.info("User not found")
        return None

    post = await get_club_post(update)
    if not post or post.type in [Post.TYPE_BATTLE, Post.TYPE_WEEKLY_DIGEST]:
        return None

    if is_comment_rate_limit_exceeded(post, user):
        await update.message.reply_text(
            f"🙅‍♂️ Извините, вы комментировали слишком часто и достигли дневного лимита"
        )
        return None

    text = update.message.text or update.message.caption
    if not text:
        await update.message.reply_text(
            f"😣 Сорян, я пока умею только в текстовые реплаи"
        )
        return None

    for skip_word in SKIP_COMMANDS:
        if skip_word in text:
            return None

    if len(text) < MIN_COMMENT_LEN:
        await update.message.reply_text(
            f"😋 Твой коммент слишком короткий. Не буду постить его в Клуб, пускай остается в чате"
        )
        return None

    reply = publish_comment(Comment(
        author=user,
        post=post,
        text=text,
        useragent="TelegramBot (like TwitterBot)",
        metadata={
            "telegram": update.to_dict()
        }
    ))

    new_comment_url = settings.APP_HOST + reverse("show_comment", kwargs={
        "post_slug": reply.post.slug,
        "comment_id": reply.id
    })

    await update.message.reply_text(
        f"➜ <a href=\"{new_comment_url}\">Отвечено</a> 👍",
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True)
    )

    return None
