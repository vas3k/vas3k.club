import logging
from datetime import datetime
from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from stripe.error import InvalidRequestError, StripeError

from authn.decorators.auth import require_auth
from club.exceptions import BadRequest
from payments.exceptions import PaymentException
from payments.helpers import finish_payment, parse_stripe_webhook_event
from payments.models import Payment
from payments.products import PRODUCTS, find_by_stripe_id, IS_TEST_STRIPE
from payments.service import stripe
from users.models.user import User

log = logging.getLogger()


def done(request):
    payment = Payment.get(reference=request.GET.get("reference"))
    return render(request, "payments/messages/done.html", {
        "payment": payment,
    })


def pay(request):
    product_code = request.GET.get("product_code")
    is_invite = request.GET.get("is_invite")
    is_recurrent = request.GET.get("is_recurrent")
    if is_recurrent:
        product_code = f"{product_code}_recurrent_yearly"

    # find product by code
    product = PRODUCTS.get(product_code)
    if not product:
        return render(request, "error.html", {
            "title": "Не выбран пакет 😣",
            "message": "Выберите что вы хотите купить или насколько пополнить свою карту"
        })

    # filter our legacy products
    if product_code.startswith("legacy"):
        return render(request, "error.html", {
            "title": "Это устаревший тариф ☠️",
            "message": "По этому коду больше нельзя совершать покупки, выберите другой"
        })

    payment_data = {}
    now = datetime.utcnow()

    # parse email
    email = request.GET.get("email") or ""
    if email:
        email = email.lower().strip()

    # who's paying?
    if not request.me:  # scenario 1: new user
        try:
            validate_email(email)
        except ValidationError:
            return render(request, "error.html", {
                "title": "Плохой e-mail адрес 😣",
                "message": "Нам ведь нужно будет как-то привязать аккаунт к платежу"
            })

        user, _ = User.objects.get_or_create(
            email=email,
            defaults=dict(
                membership_platform_type=User.MEMBERSHIP_PLATFORM_DIRECT,
                full_name=email[:email.find("@")],
                membership_started_at=now,
                membership_expires_at=now,
                created_at=now,
                updated_at=now,
                moderation_status=User.MODERATION_STATUS_INTRO,
            ),
        )
    else:  # scenario 2: account renewal or invite purchase
        user = request.me

    # reuse stripe customer ID if user already has it
    if user.stripe_id and not IS_TEST_STRIPE:
        customer_data = dict(
            customer=user.stripe_id,
            customer_update={
                "address": "auto",
                "shipping": "auto",
            }
        )
    else:
        customer_data = dict(customer_email=user.email)

    # create stripe session and payment (to keep track of history)
    try:
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[{
                "price": product["stripe_id"],
                "quantity": 1,
            }],
            **customer_data,
            mode="subscription" if is_recurrent else "payment",
            metadata=payment_data,
            automatic_tax={"enabled": True},
            success_url=settings.STRIPE_SUCCESS_URL,
            cancel_url=settings.STRIPE_CANCEL_URL,
        )
    except InvalidRequestError as ex:
        log.exception(ex)
        return render(request, "error.html", {
            "title": "Ошибка при создании платежа",
            "message": "Невалидный email или выбранный пакет не найден. "
                       "Попробуйте обновить страницу. Если ошибка повторится, напишите нам в поддержку."
        })

    payment = Payment.create(
        reference=session.id,
        user=user,
        product=product,
        data=payment_data,
    )

    return render(request, "payments/pay.html", {
        "session": session,
        "product": product,
        "payment": payment,
        "user": user,
        "is_invite": is_invite,
    })


@require_POST
@require_auth
def stripe_portal(request):
    user = User.objects.get(pk=request.me.pk)

    if user.stripe_id and user.is_email_verified:
        try:
            customer = stripe.Customer.retrieve(user.stripe_id)

            if (customer.get("email") or "").lower() == user.email.lower():
                session = stripe.billing_portal.Session.create(
                    customer=user.stripe_id,
                    return_url=settings.APP_HOST + reverse("edit_payments", args=[user.slug]),
                )
                return redirect(session.url)
        except StripeError:
            log.warning("Could not open Stripe portal for user %s", user.pk)

    return redirect(settings.STRIPE_CUSTOMER_PORTAL_URL + "?" + urlencode({"prefilled_email": user.email}))


@require_POST
@require_auth
def stop_subscription(request, subscription_id):
    try:
        subscription = stripe.Subscription.retrieve(subscription_id)
    except stripe.error.InvalidRequestError:
        subscription = None

    if not subscription or subscription.customer != request.me.stripe_id:
        return render(request, "error.html", {
            "title": "Подписка не найдена",
            "message": "Подписка с таким ID не найдена. Возможно, она уже была отменена. Если с вас до сих пор списывается денежка — напишите нам на почту, проверим!"
        })

    if subscription.status == "canceled":
        return render(request, "payments/messages/subscription_stopped.html")

    if subscription.status == "incomplete":
        try:
            checkout_sessions = stripe.checkout.Session.list(subscription=subscription_id)
            for session in checkout_sessions.auto_paging_iter():
                if session.status == "open":
                    stripe.checkout.Session.expire(session.id)
        except stripe.error.InvalidRequestError:
            log.exception("Failed to expire checkout session", exc_info=True)

    try:
        stripe.Subscription.cancel(subscription_id)
    except stripe.error.InvalidRequestError as e:
        return render(request, "error.html", {
            "title": "Какая-то ошибочка",
            "message": f"Stripe сказал: {str(e)}. "
                       f"Попробуйте отменить подписку через их Customer Portal: {settings.STRIPE_CUSTOMER_PORTAL_URL}"
                       f" (email тот же, что и здесь)"
        })

    return render(request, "payments/messages/subscription_stopped.html")


@csrf_exempt
def stripe_webhook(request):
    try:
        event = parse_stripe_webhook_event(request, settings.STRIPE_WEBHOOK_SECRET)

        if event["type"] in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
            session = event["data"]["object"]
            status = session.get("payment_status")

            if status != "paid":
                log.warning("Stripe checkout not paid: %s", status)
                pending = status in {"unpaid", "no_payment_required"}
                return HttpResponse("[not paid]", status=200 if pending else 400)

            finish_payment(session["id"], session)
            return HttpResponse("[ok]", status=200)
    except BadRequest as ex:
        return HttpResponse(ex.message, status=ex.code)
    except PaymentException:
        return HttpResponse("[payment unavailable]", status=409)

    if event["type"] == "invoice.paid":
        invoice = event["data"]["object"]

        if invoice["billing_reason"] != "subscription_cycle":
            return HttpResponse("[ok]", status=200)

        customer_id = invoice.get("customer")
        user = User.objects.filter(stripe_id=customer_id).first() if customer_id else None

        if not user:
            return HttpResponse("[customer not found]", status=409)

        lines = (invoice.get("lines") or {}).get("data") or []
        plan = lines[0].get("plan") if lines else None
        product = find_by_stripe_id(plan.get("id")) if plan else None

        if not product or not product.get("recurrent"):
            return HttpResponse("[unknown product]", status=400)

        with transaction.atomic():
            payment, created = Payment.get_or_create_success(invoice["id"], user, product, invoice)

            if created:
                product["activator"](product, payment, user)
            elif payment.status != Payment.STATUS_SUCCESS:
                return HttpResponse("[payment unavailable]", status=409)
        return HttpResponse("[ok]", status=200)

    if event["type"] in {"customer.created", "customer.updated"}:
        customer = event["data"]["object"]
        User.objects.filter(email=customer["email"]).update(stripe_id=customer["id"])

    return HttpResponse("[ok]", status=200)
