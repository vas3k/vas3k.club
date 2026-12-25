from collections.abc import Mapping
import logging
from typing import Optional

from telegram import Update
from telegram.constants import ParseMode

from bot.config import COMMENT_URL_RE, POST_URL_RE
from comments.models import Comment
from posts.models.post import Post
from posts.moderation import PostRejectReason
from users.models.user import User
from users.moderation import UserRejectReason

log = logging.getLogger(__name__)


async def get_club_user(update: Update):
    user = User.objects.filter(telegram_id=update.effective_user.id).first()
    if not user:
        if update.callback_query:
            await update.callback_query.answer(text=f"☝️ Привяжи бота к профилю, братишка")
        else:
            await update.message.reply_text(
                f"😐 Привяжи <a href=\"https://vas3k.club/user/me/edit/bot/\">бота</a> к профилю, братишка",
                parse_mode=ParseMode.HTML
            )
        return None

    if user.is_banned:
        if update.callback_query:
            await update.callback_query.answer(text=f"🙈 Ты в бане, мы больше не дружим")
        else:
            await update.message.reply_text(f"🙈 Ты в бане, мы больше не дружим")
        return None

    if not user.is_member:
        if update.callback_query:
            await update.callback_query.answer(text=f"😣 Твой профиль в Клубе неактивен. Плоти долор!")
        else:
            await update.message.reply_text(f"😣 Твой профиль в Клубе неактивен. Плоти долор!")
        return None

    return user


def get_rich_message(message):
    api_kwargs = getattr(message, "api_kwargs", None)

    if isinstance(api_kwargs, Mapping):
        return api_kwargs.get("rich_message")

    return None


def extract_rich_message_text(rich_message) -> str:
    if not isinstance(rich_message, Mapping):
        return ""

    parts = []

    def walk(node):
        if isinstance(node, str):
            parts.append(node)
        elif isinstance(node, Mapping):
            if node.get("type") == "plain" and isinstance(node.get("text"), str):
                parts.append(node["text"])
            else:
                for key in ("blocks", "texts", "items", "rows", "cells", "header", "body", "text"):
                    if key in node:
                        walk(node[key])
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(rich_message)
    return "".join(parts)


def extract_rich_message_urls(rich_message) -> list[str]:
    if not isinstance(rich_message, Mapping):
        return []

    urls = []

    def walk(node):
        if isinstance(node, Mapping):
            if node.get("type") == "url" and isinstance(node.get("url"), str):
                urls.append(node["url"])

            for value in node.values():
                if isinstance(value, (Mapping, list, tuple)):
                    walk(value)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(rich_message)
    return urls


async def get_club_comment(update: Update) -> Optional[Comment]:
    reply_message = update.message.reply_to_message
    entities = reply_message.entities or reply_message.caption_entities or []
    url_entities = [
        entity.url for entity in entities if entity.type == "text_link"
    ]
    url_entities.extend(extract_rich_message_urls(get_rich_message(reply_message)))

    for url_entity in url_entities:
        match = COMMENT_URL_RE.match(url_entity)
        if match:
            comment_id = match.group(1)
            if comment_id:
                break
    else:
        log.warning(f"Comment URL not found in message: {update.message.reply_to_message}")
        return None

    comment = Comment.objects.filter(id=comment_id).first()
    if not comment:
        await update.message.reply_text(f"🤨 Коммент '{comment_id}' был удален или куда-то делся")
        return None

    return comment


async def get_club_post(update: Update) -> Optional[Post]:
    reply_message = update.message.reply_to_message
    entities = reply_message.entities or reply_message.caption_entities or []
    url_entities = [
        entity.url for entity in entities if entity.type == "text_link"
    ]
    url_entities.extend(extract_rich_message_urls(get_rich_message(reply_message)))

    for url_entity in url_entities:
        match = POST_URL_RE.match(url_entity)
        if match:
            post_id = match.group(1)
            if post_id:
                break
    else:
        log.warning(f"Post URL not found in message: {update.message.reply_to_message}")
        return None

    post = Post.objects.filter(slug=post_id).first()
    if not post or not post.is_commentable:
        await update.message.reply_text(f"🤨 Пост был удален, скрыт или украден, сорян")
        return None

    return post
