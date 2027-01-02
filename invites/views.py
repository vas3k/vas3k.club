from datetime import datetime, timedelta

from django.db import transaction
from django.http import Http404
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse

from authn.decorators.auth import require_auth
from django.conf import settings
from django_q.tasks import async_task

from authn.models.session import Code
from common.request import parse_ip_address, parse_useragent
from notifications.email.users import send_auth_email
from notifications.telegram.users import notify_user_auth
from club.exceptions import AccessDenied
from invites.models import Invite
from payments.models import Payment
from payments.products import club_subscription_activator, PRODUCTS
from users.models.user import User
from utils.strings import random_string


@require_auth
def list_invites(request):
    return render(request, "invites/list_invites.html", {
        "invites": Invite.for_user(request.me),
    })


def show_invite(request, invite_code):
    invite = get_object_or_404(Invite, code=invite_code)

    if invite.user == request.me:
        return render(request, "invites/edit.html", {
            "invite": invite,
        })

    if invite.is_used:
        return render(request, "error.html", {
            "title": "Этот инвайт-код уже использован 🥲",
            "message": "Кажется, кто-то уже использовал этот инвайт. "
                       "Вы можете связаться с человеком, который вам его подарил, и спросить что случилось."
        })

    if invite.is_expired:
        return render(request, "error.html", {
            "title": "Этот инвайт истек 🥲",
            "message": "Инвайт-код никто не использовал в течение года и он протух. "
                       "По нему больше не получится зарегистрироваться."
        })

    return render(request, "invites/show.html", {
        "invite": invite
    })


def activate_invite(request, invite_code):
    invite = get_object_or_404(Invite, code=invite_code)

    if invite.is_used:
        if request.me and request.me.is_moderator:
            return render(request, "error.html", {
                "title": "Этот инвайт-код уже использован 🥲",
                "message": f"Включен режим модератора. Пользователь: {invite.invited_user.slug}"
            })

        return render(request, "error.html", {
            "title": "Этот инвайт-код уже использован 🥲",
            "message": "Кажется, кто-то уже использовал этот инвайт. "
                       "Вы можете связаться с человеком, который вам его подарил, и спросить что случилось."
        })

    if invite.is_expired:
        return render(request, "error.html", {
            "title": "Этот инвайт истек 🥲",
            "message": "Инвайт-код никто не использовал в течение года и он протух. "
                       "По нему больше не получится зарегистрироваться."
        })

    email = request.POST.get("email")
    if not email or "@" not in email or "." not in email:
        return render(request, "error.html", {
            "title": "Странный email",
            "message": "Пожалуйста, введите нормальный адрес почты, чтобы зарегистрироваться."
        })

    email = email.lower().strip()

    if request.me and request.me.email == email:
        now = datetime.utcnow()
        with transaction.atomic():
            is_claimed = Invite.objects.filter(id=invite.id, used_at__isnull=True)\
                .update(used_at=now, invited_user=request.me)
            if not is_claimed:
                return render(request, "error.html", {
                    "title": "Этот инвайт-код уже использован 🥲",
                    "message": "Возможно вы уже активировали его ранее? Проверьте свой профиль."
                })

            club_subscription_activator(PRODUCTS[invite.payment.product_code], invite.payment, request.me)

        return redirect(reverse("profile", args=[request.me.slug]))

    now = datetime.utcnow()
    user, _ = User.objects.get_or_create(
        email=email,
        defaults=dict(
            membership_platform_type=User.MEMBERSHIP_PLATFORM_DIRECT,
            full_name=email[:email.find("@")],
            membership_started_at=now,
            membership_expires_at=now + timedelta(days=1), # prevent "insufficient funds" error after redirect
            created_at=now,
            updated_at=now,
            moderation_status=User.MODERATION_STATUS_INTRO,
        ),
    )

    code = Code.create_for_user(
        user=user,
        recipient=user.email,
        length=settings.AUTH_CODE_LENGTH,
        ipaddress=parse_ip_address(request),
        useragent=parse_useragent(request),
    )
    goto = reverse("show_invite", args=[invite_code])
    async_task(send_auth_email, user, code, goto=goto)
    async_task(notify_user_auth, user, code)

    return render(request, "auth/email.html", {
        "email": user.email,
        "goto": goto,
    })


@require_auth
def godmode_generate_invite_code(request):
    if request.method != "POST":
        raise Http404()

    if not request.me.is_god:
        raise AccessDenied()

    Invite.objects.create(
        user=request.me,
        payment=Payment.create(
            reference="god-" + random_string(length=16),
            user=request.me,
            product=PRODUCTS["club1_invite"],
            status=Payment.STATUS_SUCCESS,
        )
    )

    return redirect("invites")
