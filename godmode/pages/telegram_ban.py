from django import forms
from django.template.loader import render_to_string
from django_q.tasks import async_task

from rooms.helpers import ban_user_in_all_chats
from users.models.user import User


class TelegramBanForm(forms.Form):
    telegram_id = forms.RegexField(
        regex=r"^[1-9][0-9]{0,15}\Z",
        label="Telegram ID",
        widget=forms.TextInput(attrs={"inputmode": "numeric"}),
        error_messages={"invalid": "Введи числовой Telegram ID без @."},
    )
    is_permanent = forms.BooleanField(label="Навсегда", initial=True, required=False)


def telegram_ban(request, admin_page):
    form = TelegramBanForm(request.POST if request.method == "POST" else None)

    if form.is_valid():
        user = User(telegram_id=form.cleaned_data["telegram_id"])
        is_permanent = form.cleaned_data["is_permanent"]
        async_task(ban_user_in_all_chats, user, is_permanent=is_permanent)

        return render_to_string("godmode/pages/message.html", {
            "title": "Бан поставлен в очередь" if is_permanent else "Кик поставлен в очередь",
            "message": f"Telegram ID {user.telegram_id}",
        }, request=request)

    return render_to_string("godmode/pages/simple_form.html", {"form": form}, request=request)
