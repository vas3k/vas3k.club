import ipaddress
import json
import logging
from datetime import timedelta, datetime

import stripe
from django.conf import settings
from django.db import transaction
from yookassa.domain.notification import WebhookNotification

from club.exceptions import BadRequest
from common.request import parse_ip_address
from payments.exceptions import PaymentException, PaymentNotFound
from payments.models import Payment
from payments.products import PRODUCTS, YOOKASSA_PRODUCTS
from users.models.user import User

log = logging.getLogger(__name__)


@transaction.atomic
def finish_payment(reference, data, *, expected_product_code=None):
    payment = Payment.objects.select_for_update().filter(reference=reference).first()

    if not payment:
        raise PaymentNotFound()
    if payment.status == Payment.STATUS_SUCCESS:
        return payment

    if expected_product_code is not None:
        if expected_product_code != payment.product_code:
            raise PaymentException()
        product = YOOKASSA_PRODUCTS.get(payment.product_code)
    else:
        product = PRODUCTS.get(payment.product_code)

    if payment.status != Payment.STATUS_STARTED or not product or not payment.user_id:
        raise PaymentException()

    payment.status = Payment.STATUS_SUCCESS
    payment.data = json.dumps(data)
    payment.save(update_fields=["status", "data"])
    product["activator"](product, payment, payment.user)
    return payment


def parse_stripe_webhook_event(request, webhook_secret, **kwargs):
    payload = request.body
    sig_header = request.META.get("HTTP_STRIPE_SIGNATURE")

    if not payload or not sig_header:
        raise BadRequest(code=400, message="[invalid payload]")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, webhook_secret, **kwargs
        )
    except ValueError:
        raise BadRequest(code=400, message="[invalid payload]")
    except stripe.error.SignatureVerificationError:
        raise BadRequest(code=400, message="[invalid signature]")

    return event


def cancel_all_stripe_subscriptions(stripe_id: str) -> bool:
    if not stripe_id:
        return False

    stripe_subscriptions = stripe.Subscription.list(customer=stripe_id, limit=100)
    for subscription in stripe_subscriptions["data"]:
        try:
            stripe.Subscription.delete(subscription["id"])
        except Exception:
            log.exception("Stripe subscription cancellation error")

    return True


def extend_membership(days, user):
    if days <= 0:
        raise BadRequest(message="Количество дней должно быть больше 0")

    with transaction.atomic():
        user = User.objects.select_for_update().get(id=user.id)
        user.membership_expires_at = max(user.membership_expires_at, datetime.utcnow()) + timedelta(days=days)
        user.membership_platform_type = User.MEMBERSHIP_PLATFORM_DIRECT
        user.save()

    return user.membership_expires_at


def parse_yookassa_webhook_event(request, **kwargs):
    if not request.body:
        raise BadRequest(code=400, message="[missing payload]")

    try:
        ip = ipaddress.ip_address(parse_ip_address(request))
    except ValueError:
        raise BadRequest(code=400, message="[invalid IP address]")

    if not any(ip in network for network in settings.YOOKASSA_IP_WHITELIST):
        raise BadRequest(code=403, message="[unauthorized IP]")

    try:
        payload = json.loads(request.body)
    except Exception:
        raise BadRequest(code=400, message="[invalid payload]")

    try:
        event = WebhookNotification(payload)
    except Exception:
        raise BadRequest(code=400, message="[bad webhook data]")

    if not settings.DEBUG and event.object.test:
        raise BadRequest(code=400, message="[test webhook data]")

    return event
