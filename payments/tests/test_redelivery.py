from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime, timedelta
from ipaddress import ip_network
from unittest.mock import patch
from uuid import uuid4

from django.db import connections
from django.test import Client, TransactionTestCase
from django.urls import reverse
from yookassa.domain.response import PaymentResponse

from debug.utils_for_tests import create_approved_user
from invites.models import Invite
from notifications.email.users import send_registration_email, send_renewal_email
from payments.helpers import finish_payment
from payments.models import Payment
from payments.products import PRODUCTS, YOOKASSA_PRODUCTS


class PaymentRedeliveryTest(TransactionTestCase):
    def setUp(self):
        self.user = create_approved_user("payer", stripe_id="cus_test")
        self.expiry = self.user.membership_expires_at
        self.notify = self.enterContext(patch("payments.products.async_task"))

    def deliver_twice(self, url, payload):
        start = Barrier(2, timeout=10)

        def deliver():
            try:
                start.wait()
                return Client().post(url, payload, content_type="application/json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = [pool.submit(deliver) for _ in range(2)]
            self.assertEqual([response.result(timeout=15) for response in responses], [200, 200])
        self.assertEqual(self.client.post(url, payload, content_type="application/json").status_code, 200)
        self.notify.assert_called_once()

    def yookassa_event(self, email):
        return {
            "type": "notification",
            "event": "payment.succeeded",
            "object": {
                "id": str(uuid4()),
                "status": "succeeded",
                "paid": True,
                "test": False,
                "amount": {"value": YOOKASSA_PRODUCTS["club1_ru"]["amount"], "currency": "RUB"},
                "metadata": {"email": email, "product": "club1_ru"},
            },
        }

    def test_yookassa_repeated_renewal_after_email_change(self):
        product = YOOKASSA_PRODUCTS["club1_ru"]
        event = self.yookassa_event(self.user.email)
        verified = PaymentResponse(event["object"])
        Payment.create(verified.id, self.user, product)
        self.user.email = "new@example.org"
        self.user.save()
        other = create_approved_user("other", email=verified.metadata["email"])
        other_expiry = other.membership_expires_at

        with (
            self.settings(YOOKASSA_IP_WHITELIST=[ip_network("127.0.0.1")]),
            patch("payments.views.yookassa.YookassaPayment.find_one", return_value=verified),
        ):
            self.deliver_twice(reverse("yookassa_webhook"), event)

        self.user.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(other.membership_expires_at, other_expiry)
        self.assertEqual(self.user.membership_expires_at, self.expiry + product["data"]["timedelta"])
        self.notify.assert_called_once_with(send_renewal_email, self.user)

    def test_yookassa_registration_retry_after_verification_failure(self):
        event = self.yookassa_event("new@example.org")
        verified = PaymentResponse(event["object"])
        session = PaymentResponse({
            "id": verified.id,
            "status": "pending",
            "confirmation": {"type": "redirect", "confirmation_url": "https://example.org/pay"},
        })

        with patch("payments.views.yookassa.YookassaPayment.create", return_value=session) as create:
            response = self.client.get(reverse("rubles"), {"email": verified.metadata["email"]})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(create.call_args.args[0]["metadata"], verified.metadata)
        payment = Payment.get(verified.id)
        self.assertEqual(payment.status, Payment.STATUS_STARTED)
        url = reverse("yookassa_webhook")

        with (
            self.settings(YOOKASSA_IP_WHITELIST=[ip_network("127.0.0.1")]),
            patch("payments.views.yookassa.YookassaPayment.find_one") as verify,
        ):
            verify.side_effect = [TimeoutError(), PaymentResponse({"status": "pending"}), PaymentResponse({
                "status": "succeeded",
            }), verified, verified]

            for _ in range(3):
                self.assertEqual(self.client.post(url, event, content_type="application/json").status_code, 400)
                payment.refresh_from_db()
                self.assertEqual(payment.status, Payment.STATUS_STARTED)
                self.notify.assert_not_called()

            for _ in range(2):
                self.assertEqual(self.client.post(url, event, content_type="application/json").status_code, 200)

        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_SUCCESS)
        self.notify.assert_called_once_with(send_registration_email, payment.user)
        self.assertAlmostEqual(
            payment.user.membership_expires_at, datetime.utcnow() + YOOKASSA_PRODUCTS["club1_ru"]["data"]["timedelta"],
            delta=timedelta(seconds=10),
        )

    def test_yookassa_rejects_mismatched_product(self):
        event = self.yookassa_event(self.user.email)
        verified = PaymentResponse(event["object"])
        payment = Payment.create(verified.id, self.user, PRODUCTS["club1"])

        with (
            self.settings(YOOKASSA_IP_WHITELIST=[ip_network("127.0.0.1")]),
            patch("payments.views.yookassa.YookassaPayment.find_one", return_value=verified),
        ):
            response = self.client.post(reverse("yookassa_webhook"), event, content_type="application/json")

        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_STARTED)
        self.notify.assert_not_called()

    def test_yookassa_rejects_untrusted_and_test_notifications(self):
        event = self.yookassa_event(self.user.email)
        url = reverse("yookassa_webhook")

        with (
            self.settings(DEBUG=False, YOOKASSA_IP_WHITELIST=[ip_network("127.0.0.1")]),
            patch("payments.views.yookassa.YookassaPayment.find_one") as verify,
        ):
            response = self.client.post(url, event, content_type="application/json", REMOTE_ADDR="192.0.2.1")
            self.assertEqual(response.status_code, 403)
            event["object"]["test"] = True
            self.assertEqual(self.client.post(url, event, content_type="application/json").status_code, 400)
            verify.assert_not_called()

    def test_stripe_checkout_invite(self):
        payment = Payment.create("cs_test", self.user, PRODUCTS["club1_invite"])
        session = {"id": payment.reference, "payment_status": "paid"}
        event = {"type": "checkout.session.completed", "data": {"object": session}}
        with patch("payments.views.stripe.parse_stripe_webhook_event", return_value=event):
            self.deliver_twice(reverse("stripe_webhook"), event)
        self.assertEqual(Invite.objects.filter(payment=payment).count(), 1)

    def test_checkout_waits_for_payment(self):
        product = PRODUCTS["club1"]
        payment = Payment.create("cs_pending", self.user, product)
        session = {"id": payment.reference}
        event = {"type": "checkout.session.completed", "data": {"object": session}}
        url = reverse("stripe_webhook")

        with patch("payments.views.stripe.parse_stripe_webhook_event", return_value=event):
            self.assertEqual(self.client.post(url).status_code, 400)

            for status in ("no_payment_required", "unpaid"):
                session["payment_status"] = status
                self.assertEqual(self.client.post(url).status_code, 200)

            payment.refresh_from_db()
            self.user.refresh_from_db()
            self.assertEqual(payment.status, Payment.STATUS_STARTED)
            self.assertEqual(self.user.membership_expires_at, self.expiry)
            self.notify.assert_not_called()

            event["type"] = "checkout.session.async_payment_succeeded"
            session["payment_status"] = "paid"
            self.assertEqual(self.client.post(url).status_code, 200)
            event["type"] = "checkout.session.completed"
            self.assertEqual(self.client.post(url).status_code, 200)

        self.user.refresh_from_db()
        self.assertEqual(self.user.membership_expires_at, self.expiry + product["data"]["timedelta"])
        self.notify.assert_called_once()

    def test_ignored_events_do_not_activate(self):
        event = {"type": "invoice.paid", "data": {"object": {}}}

        with patch("payments.views.stripe.parse_stripe_webhook_event", return_value=event):
            for reason in ("subscription_create", "subscription_update", "manual", "subscription_threshold"):
                event["data"]["object"]["billing_reason"] = reason
                self.assertEqual(self.client.post(reverse("stripe_webhook")).status_code, 200)

            event["type"] = "invoice.created"
            self.assertEqual(self.client.post(reverse("stripe_webhook")).status_code, 200)

        self.assertFalse(Payment.objects.exists())
        self.notify.assert_not_called()

    def test_legacy_renewal_with_multiple_lines(self):
        product = PRODUCTS["legacy_club3_recurrent_yearly_01"]
        price = product["stripe_id"]
        invoice = {
            "id": "in_legacy",
            "customer": self.user.stripe_id,
            "billing_reason": "subscription_cycle",
            "lines": {"data": [
                {"plan": {"id": price}, "proration": True},
                {"plan": {"id": price}},
            ]},
        }
        event = {"type": "invoice.paid", "data": {"object": invoice}}

        with patch("payments.views.stripe.parse_stripe_webhook_event", return_value=event):
            self.assertEqual(self.client.post(reverse("stripe_webhook")).status_code, 200)

        self.assertEqual(Payment.get(invoice["id"]).product_code, product["code"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.membership_expires_at, self.expiry + product["data"]["timedelta"])
        self.notify.assert_called_once()

    def test_unresolved_renewal_does_not_create_payment(self):
        invoice = {"id": "in_bad", "customer": self.user.stripe_id, "billing_reason": "subscription_cycle"}
        event = {"type": "invoice.paid", "data": {"object": invoice}}

        with patch("payments.views.stripe.parse_stripe_webhook_event", return_value=event):
            for lines in (
                {"data": []},
                {"data": [{"plan": None}]},
                {"data": [{"plan": {"id": "unknown"}}]},
                {"data": [{"plan": {"id": PRODUCTS["club1_invite"]["stripe_id"]}}]},
            ):
                invoice["lines"] = lines
                self.assertEqual(self.client.post(reverse("stripe_webhook")).status_code, 400)

        self.assertFalse(Payment.objects.exists())
        self.notify.assert_not_called()

    def test_stripe_renewal(self):
        product = PRODUCTS["club1_recurrent_yearly"]
        invoice = {
            "id": "in_test",
            "customer": self.user.stripe_id,
            "billing_reason": "subscription_cycle",
            "lines": {"data": [{"plan": {"id": product["stripe_id"]}}]},
        }
        event = {"type": "invoice.paid", "data": {"object": invoice}}
        with patch("payments.views.stripe.parse_stripe_webhook_event", return_value=event):
            self.deliver_twice(reverse("stripe_webhook"), event)
        self.assertEqual(Payment.objects.filter(reference="in_test").count(), 1)
        self.user.refresh_from_db()
        self.assertEqual(self.user.membership_expires_at, self.expiry + product["data"]["timedelta"])

    def test_invoice_without_customer_cannot_credit_an_unlinked_user(self):
        create_approved_user("unlinked")
        invoice = {
            "id": "in_no_customer",
            "customer": None,
            "billing_reason": "subscription_cycle",
            "lines": {"data": [{"plan": {"id": PRODUCTS["club1_recurrent_yearly"]["stripe_id"]}}]},
        }
        event = {"type": "invoice.paid", "data": {"object": invoice}}

        with patch("payments.views.stripe.parse_stripe_webhook_event", return_value=event):
            response = self.client.post(reverse("stripe_webhook"), event, content_type="application/json")

        self.assertEqual(response.status_code, 409)
        self.assertFalse(Payment.objects.exists())
        self.notify.assert_not_called()

    def test_distinct_payments_for_same_user(self):
        product = PRODUCTS["club1"]
        payments = [Payment.create(ref, self.user, product) for ref in ("one", "two")]
        start = Barrier(2, timeout=10)

        original = product["activator"]

        def activate(product, payment, user):
            start.wait()  # Both callbacks have read the old expiry.
            return original(product, payment, user)

        def finish(payment):
            try:
                finish_payment(payment.reference, {})
            finally:
                connections.close_all()

        with patch.dict(product, activator=activate), ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(finish, payments))
        self.user.refresh_from_db()
        self.assertEqual(self.user.membership_expires_at, self.expiry + 2 * product["data"]["timedelta"])
        self.assertEqual(self.notify.call_count, 2)

    def test_failed_activation_can_be_retried(self):
        product = PRODUCTS["club1"]
        payment = Payment.create("cs_retry", self.user, product)

        original = product["activator"]

        def fail(product, payment, user):
            original(product, payment, user)
            raise RuntimeError("rollback")

        with patch.dict(product, activator=fail), self.assertRaises(RuntimeError):
            finish_payment(payment.reference, {})
        payment.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_STARTED)
        self.assertEqual(self.user.membership_expires_at, self.expiry)
        self.notify.assert_not_called()

        finish_payment(payment.reference, {})
        self.user.refresh_from_db()
        self.assertEqual(self.user.membership_expires_at, self.expiry + product["data"]["timedelta"])
        self.notify.assert_called_once()
