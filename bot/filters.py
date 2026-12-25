from telegram import Message
from telegram.ext import filters

from bot.config import COMMENT_EMOJI_RE, POST_EMOJI_RE
from bot.handlers.common import extract_rich_message_text, get_rich_message


class ReplyToBot(filters.MessageFilter):
    def filter(self, message: Message) -> bool:
        reply = message.reply_to_message
        return bool(reply and reply.from_user and reply.from_user.id == message.get_bot().id)


class ReplyToClubContent(filters.MessageFilter):
    def filter(self, message: Message) -> bool:
        reply = message.reply_to_message

        if not reply:
            return False

        rich_text = extract_rich_message_text(get_rich_message(reply))
        text = (reply.text or reply.caption or rich_text or "")[:10]
        return bool(COMMENT_EMOJI_RE.match(text) or POST_EMOJI_RE.match(text))
