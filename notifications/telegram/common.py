import logging
from collections import namedtuple

from telegram import InlineKeyboardMarkup, LinkPreviewOptions, Message, ReplyParameters
from telegram.constants import ParseMode
from telegram.error import TelegramError
from django.conf import settings
from django.template import loader

from common.embeds import find_image_urls
from notifications.telegram.bot import bot

log = logging.getLogger(__name__)

Chat = namedtuple("Chat", ["id"])

ADMIN_CHAT = Chat(id=settings.TELEGRAM_ADMIN_CHAT_ID) if settings.TELEGRAM_ADMIN_CHAT_ID else None
CLUB_CHAT = Chat(id=settings.TELEGRAM_CLUB_CHAT_ID) if settings.TELEGRAM_CLUB_CHAT_ID else None
CLUB_CHANNEL = Chat(id=settings.TELEGRAM_CLUB_CHANNEL_ID) if settings.TELEGRAM_CLUB_CHANNEL_ID else None
CLUB_ONLINE = Chat(id=settings.TELEGRAM_ONLINE_CHANNEL_ID) if settings.TELEGRAM_ONLINE_CHANNEL_ID else None
VIBES_CHAT = Chat(id=settings.TELEGRAM_VIBES_CHAT_ID) if settings.TELEGRAM_VIBES_CHAT_ID else None
PARLIAMENT_CHAT = Chat(id=settings.TELEGRAM_PARLIAMENT_CHAT_ID) if settings.TELEGRAM_PARLIAMENT_CHAT_ID else None

NORMAL_TEXT_LIMIT = 4096
PHOTO_TEXT_LIMIT = 1024
RICH_TEXT_LIMIT = 32768
RICH_MESSAGE_READ_TIMEOUT = 30


def send_telegram_message(
    chat: Chat,
    text: str,
    parse_mode: str = ParseMode.HTML,
    reply_markup: InlineKeyboardMarkup | None = None,
    reply_to_message_id: int | None = None,
    disable_preview: bool = True,
) -> Message | None:
    if not bot:
        log.warning("No telegram token. Skipping")
        return

    if not chat:
        log.warning("No chat id. Skipping")
        return

    log.info("Telegram: sending message")

    link_preview_options = LinkPreviewOptions(is_disabled=disable_preview)
    reply_parameters = ReplyParameters(message_id=reply_to_message_id) if reply_to_message_id else None

    images_in_message = [
        url for url in find_image_urls(text)
        if not url.split("?", 1)[0].lower().endswith(".svg")
    ]

    if len(images_in_message) == 1 and len(text) < PHOTO_TEXT_LIMIT:
        try:
            return bot.send_photo(
                chat_id=chat.id,
                photo=images_in_message[0],
                caption=text[:PHOTO_TEXT_LIMIT],
                parse_mode=parse_mode,
                reply_markup=reply_markup,
                reply_parameters=reply_parameters,
            )
        except TelegramError as ex:
            log.warning(f"Telegram photo error, falling back to text message: {ex}")

    try:
        return bot.send_message(
            chat_id=chat.id,
            text=text[:NORMAL_TEXT_LIMIT],
            parse_mode=parse_mode,
            link_preview_options=link_preview_options,
            reply_markup=reply_markup,
            reply_parameters=reply_parameters,
        )
    except TelegramError as ex:
        log.warning(f"Telegram error: {ex}")


def send_telegram_rich_message(
    chat: Chat,
    html_text: str,
    fallback_text: str | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
    reply_to_message_id: int | None = None,
    disable_preview: bool = True,
) -> Message | None:
    if not bot:
        log.warning("No telegram token. Skipping")
        return None

    if not chat:
        log.warning("No chat id. Skipping")
        return None

    log.info("Telegram: sending rich message")

    api_kwargs = {
        "chat_id": chat.id,
        "rich_message": {
            "html": html_text[:RICH_TEXT_LIMIT],
        },
    }

    if reply_markup is not None:
        api_kwargs["reply_markup"] = reply_markup

    if reply_to_message_id:
        api_kwargs["reply_parameters"] = ReplyParameters(message_id=reply_to_message_id)

    try:
        return bot.do_api_request(
            "sendRichMessage",
            api_kwargs=api_kwargs,
            return_type=Message,
            read_timeout=RICH_MESSAGE_READ_TIMEOUT,
        )
    except TelegramError as ex:
        log.warning(f"Telegram rich message error: {ex}")

        if fallback_text is not None:
            return send_telegram_message(
                chat=chat,
                text=fallback_text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
                reply_to_message_id=reply_to_message_id,
                disable_preview=disable_preview,
            )

        return None


def send_telegram_image(
    chat: Chat,
    image_url: str,
    text: str,
    parse_mode: str = ParseMode.HTML,
) -> Message | None:
    if not bot:
        log.warning("No telegram token. Skipping")
        return

    log.info("Telegram: sending image")

    try:
        return bot.send_photo(
            chat_id=chat.id,
            photo=image_url,
            caption=text[:PHOTO_TEXT_LIMIT],
            parse_mode=parse_mode,
        )
    except TelegramError as ex:
        log.warning(f"Telegram error: {ex}")


def render_html_message(template, **data):
    if template.startswith("helpdeskbot"):
        template_name = f"messages/{template}"
    else:
        template_name = f"notifications/telegram/{template}"
    template = loader.get_template(template_name)
    return template.render({
        **data,
        "settings": settings
    })
