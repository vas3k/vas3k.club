import html

from django.conf import settings
from django.urls import reverse

from notifications.telegram.common import send_telegram_message, ADMIN_CHAT, VIBES_CHAT, Chat, NORMAL_TEXT_LIMIT


def notify_user_ban(user, days, reason):
    if user.telegram_id:
        send_telegram_message(
            chat=Chat(id=user.telegram_id),
            text=f"⛔ <b>К сожалению, вы получили бан в Клубе на {days} дней</b>.\n\n"
                 f"<b>Причина:</b> {html.escape(reason)}"
        )


def notify_admins_on_ban(user, days, reason):
    banned_user_profile_url = settings.APP_HOST + reverse("profile", kwargs={"user_slug": user.slug})
    text = f"⛔️ <b>Юзер <a href=\"{banned_user_profile_url}\">{html.escape(user.full_name)}</a> " \
        f"({user.slug}) забанен на {days} дней</b>" \
        f"\n\nПричина: <i>{html.escape(reason)}</i>"

    for chat in [ADMIN_CHAT, VIBES_CHAT]:
        send_telegram_message(chat=chat, text=text)


def notify_admins_on_chat_ban(user, chats, is_permanent):
    header = "⛔️ Юзер забанен во всех чатах" if is_permanent else "👢 Юзер кикнут из чатов"
    if user.slug:
        profile_url = settings.APP_HOST + user.get_absolute_url()
        header += f'\n<a href="{html.escape(profile_url)}">{html.escape(user.full_name)}</a>'
    header += f"\nTelegram ID: <code>{html.escape(str(user.telegram_id))}</code>\n\nЧаты ({len(chats)}): "

    text = header
    for title in chats:
        title = html.escape(title)
        if len(text) + len(title) + 2 > NORMAL_TEXT_LIMIT:
            send_telegram_message(chat=ADMIN_CHAT, text=text)
            text = header
        text += title if text == header else f", {title}"

    send_telegram_message(chat=ADMIN_CHAT, text=text)
