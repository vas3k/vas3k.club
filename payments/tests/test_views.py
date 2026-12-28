from datetime import datetime, timedelta
from collections import namedtuple
from types import SimpleNamespace
import os
import uuid

from django.conf import settings
from django.urls import reverse
from django.test import Client, TestCase
import json
import time
from unittest.mock import patch

from bs4 import BeautifulSoup
from stripe import InvalidRequestError, StripeError
from stripe.webhook import WebhookSignature

import authn.models.session

from payments.models import Payment
from payments.products import PRODUCTS
from debug.helpers import HelperClient
from debug.utils_for_tests import create_approved_user, login
from users.models.user import User


class TestMembershipExpiredView(TestCase):

    def test_membership_expires_future(self):
        # given
        new_user: User = User.objects.create(
            email="testemail@xx.com",
            membership_started_at=datetime.now() - timedelta(days=5),
            membership_expires_at=datetime.now() + timedelta(days=5),
            slug="ujlbu4"
        )
        client = HelperClient(user=new_user)
        client.authorise()

        # when
        response = client.get(reverse('membership_expired'))
        self.assertRedirects(response=response, expected_url=f'/user/{new_user.slug}/',
                             fetch_redirect_response=False)

    def test_membership_already_expired(self):
        # given
        new_user: User = User.objects.create(
            email="testemail@xx.com",
            membership_started_at=datetime.now() - timedelta(days=10),
            membership_expires_at=datetime.now() - timedelta(days=5),
            slug="ujlbu4"
        )
        client = HelperClient(user=new_user)
        client.authorise()

        # when
        response = client.get(reverse('membership_expired'))
        self.assertContains(response=response, text="Ваша клубная карта истекла", status_code=200)

    def test_user_unauthorized(self):
        # given
        client = HelperClient()
        self.assertFalse(client.is_authorised())

        # when
        response = client.get(reverse('membership_expired'))
        self.assertRedirects(response=response, expected_url=f'/', fetch_redirect_response=False)


class TestDoneView(TestCase):

    def setUp(self):
        self.client = HelperClient(user=None)

    def test_club_member(self):
        existed_user: User = User.objects.create(
            email="testemail@xx.com",
            membership_started_at=datetime.utcnow() - timedelta(days=5),
            membership_expires_at=datetime.utcnow() + timedelta(days=5),
            moderation_status=User.MODERATION_STATUS_APPROVED,
            slug="ujlbu4",
        )
        existed_payment: Payment = Payment.create(reference=f"random-reference-{uuid.uuid4()}",
                                                  user=existed_user,
                                                  product=PRODUCTS["club1"])

        response = self.client.get(reverse('done'), data={'reference': existed_payment.reference})
        self.assertContains(response=response, text="Ваша клубная карта продлена", status_code=200)

    def test_not_club_member(self):
        existed_user: User = User.objects.create(
            email="testemail@xx.com",
            membership_started_at=datetime.utcnow() - timedelta(days=5),
            membership_expires_at=datetime.utcnow() + timedelta(days=5),
            moderation_status=User.MODERATION_STATUS_INTRO,
            slug="ujlbu4",
        )
        existed_payment: Payment = Payment.create(reference=f"random-reference-{uuid.uuid4()}",
                                                  user=existed_user,
                                                  product=PRODUCTS["club1"])

        response = self.client.get(reverse('done'), data={'reference': existed_payment.reference})
        self.assertContains(response=response, text="Теперь у вас есть аккаунт в Клубе", status_code=200)

    def test_reference_not_found(self):
        response = self.client.get(reverse('done'), data={'reference': 'wrong-reference'})
        self.assertContains(response=response, text="Теперь у вас есть аккаунт в Клубе", status_code=200)


@patch('payments.views.stripe.stripe')
class TestPayView(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.existed_user: User = User.objects.create(
            email="testemail@xx.com",
            membership_started_at=datetime.now() - timedelta(days=5),
            membership_expires_at=datetime.now() + timedelta(days=5),
            slug="ujlbu4"
        )

    def setUp(self):
        self.client = HelperClient(user=self.existed_user)

    def test_positive_new_user(self, mocked_stripe):
        # given
        product_code = "club1"
        email = f"new-user-{uuid.uuid4()}@email.com"
        StripeSession = namedtuple('Session', "id url")
        session = StripeSession(id=f"{uuid.uuid4()}", url="https://checkout.stripe.com/c/pay/test-session")
        mocked_stripe.checkout.Session.create.return_value = session

        # when
        response = self.client.get(reverse("pay"),
                                   data={
                                       "product_code": product_code,
                                       # "is_recurrent": PRODUCTS[product_code]["recurrent"],
                                       "email": email
                                   })

        # check
        self.assertTrue(User.objects.filter(email=email).exists(), )
        created_user: User = User.objects.get(email=email)
        self.assertEqual(created_user.email, email)
        self.assertEqual(created_user.membership_platform_type, User.MEMBERSHIP_PLATFORM_DIRECT)
        self.assertEqual(created_user.full_name, email.replace("@email.com", ""))
        self.assertAlmostEqual(created_user.membership_started_at, datetime.utcnow(), delta=timedelta(seconds=5))
        self.assertAlmostEqual(created_user.membership_expires_at, datetime.utcnow(), delta=timedelta(seconds=5))
        self.assertEqual(created_user.moderation_status, User.MODERATION_STATUS_INTRO)

        self.assertTrue(Payment.get(reference=session.id))
        self.assertContains(response, f'href="{session.url}"')
        self.assertContains(response=response, text="Платим 💰", status_code=200)

    def test_positive_existed_authorised_user(self, mocked_stripe):
        # given
        product_code = "club1"
        StripeSession = namedtuple('Session', "id url")
        session = StripeSession(id=f"{uuid.uuid4()}", url="https://checkout.stripe.com/c/pay/test-session")
        mocked_stripe.checkout.Session.create.return_value = session
        self.client.authorise()

        # when
        response = self.client.get(reverse("pay"),
                                   data={
                                       "product_code": product_code,
                                   })

        # check
        self.assertTrue(User.objects.filter(email=self.existed_user.email).exists(), )
        user_after: User = User.objects.get(email=self.existed_user.email)
        self.assertEqual(user_after.membership_platform_type, self.existed_user.membership_platform_type)
        self.assertEqual(user_after.full_name, self.existed_user.full_name)
        self.assertEqual(user_after.membership_started_at, self.existed_user.membership_started_at)
        self.assertAlmostEqual(user_after.membership_expires_at, self.existed_user.membership_expires_at)
        self.assertEqual(user_after.moderation_status, self.existed_user.moderation_status)

        self.assertTrue(Payment.get(reference=session.id))
        self.assertContains(response, f'href="{session.url}"')
        self.assertContains(response=response, text="Платим 💰", status_code=200)

    def test_negative_new_user_with_broken_email(self, mocked_stripe):
        # given
        product_code = "club1"
        broken_email = f"email-invalid"

        # when
        response = self.client.get(reverse("pay"),
                                   data={
                                       "product_code": product_code,
                                       "email": broken_email
                                   })

        # check
        self.assertFalse(User.objects.filter(email=broken_email).exists(), )
        self.assertContains(response=response, text="Плохой e-mail адрес", status_code=200)

    def test_product_not_found(self, mocked_stripe):
        product_code = "unexisted-product-code"

        # when
        response = self.client.get(reverse("pay"),
                                   data={
                                       "product_code": product_code,
                                   })

        # check
        self.assertContains(response=response, text="Не выбран пакет", status_code=200)


@patch("payments.views.stripe.stripe")
class TestSubscriptionViews(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = create_approved_user(
            "subscriber", email="subscriber@xx.com", stripe_id="cus_owner",
            membership_platform_type=User.MEMBERSHIP_PLATFORM_DIRECT,
        )

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        login(self.client, self.user)
        self.url = reverse("stop_subscription", args=["sub_own"])
        self.subscription = {
            "id": "sub_own",
            "current_period_end": int(self.user.membership_expires_at.timestamp()),
            "plan": {"amount": 2500, "interval": "year"},
        }

        with patch("users.views.settings.stripe.Subscription.list", return_value={"data": [self.subscription]}):
            page = self.client.get(reverse("edit_payments", args=[self.user.slug]))

        self.portal = reverse("stripe_portal")
        self.assertContains(page, self.portal)
        self.assertContains(page, "€25 в год")
        form = BeautifulSoup(page.content, "html.parser").select_one(f'form[method="post"][action="{self.url}"]')
        self.token = form.select_one('[name="csrfmiddlewaretoken"]')["value"]

    def test_portal_uses_authenticated_member(self, mocked_stripe):
        mocked_stripe.Customer.retrieve.return_value = {"email": self.user.email}
        mocked_stripe.billing_portal.Session.create.return_value.url = "https://billing.stripe.com/session/test"

        response = self.client.post(self.portal, {"csrfmiddlewaretoken": self.token, "customer": "cus_other"})

        mocked_stripe.Customer.retrieve.assert_called_once_with("cus_owner")
        mocked_stripe.billing_portal.Session.create.assert_called_once_with(
            customer="cus_owner", return_url=settings.APP_HOST + reverse("edit_payments", args=[self.user.slug]),
        )
        self.assertRedirects(response, "https://billing.stripe.com/session/test", fetch_redirect_response=False)

    def test_portal_requires_post_and_csrf(self, mocked_stripe):
        self.assertEqual(self.client.get(self.portal).status_code, 405)
        self.assertEqual(self.client.post(self.portal).status_code, 403)
        Client().post(self.portal)
        mocked_stripe.Customer.retrieve.assert_not_called()
        mocked_stripe.billing_portal.Session.create.assert_not_called()

    def test_portal_falls_back_to_email_login(self, mocked_stripe):
        mocked_stripe.Customer.retrieve.side_effect = [{"email": "other@example.org"}, StripeError("unavailable")]
        login_url = settings.STRIPE_CUSTOMER_PORTAL_URL + "?prefilled_email=subscriber%40xx.com"

        for verified, customer in [(True, "cus_owner"), (True, "cus_owner"), (False, "cus_owner"), (True, None)]:
            User.objects.filter(pk=self.user.pk).update(is_email_verified=verified, stripe_id=customer)
            response = self.client.post(self.portal, {"csrfmiddlewaretoken": self.token})
            self.assertRedirects(response, login_url, fetch_redirect_response=False)

        self.assertEqual(mocked_stripe.Customer.retrieve.call_count, 2)
        mocked_stripe.billing_portal.Session.create.assert_not_called()

    def test_moderator_cannot_manage_another_members_subscriptions(self, mocked_stripe):
        moderator = create_approved_user("subscription_mod", roles=[User.ROLE_MODERATOR])
        login(self.client, moderator)

        with patch("users.views.settings.stripe.Subscription.list", return_value={"data": [self.subscription]}):
            page = self.client.get(reverse("edit_payments", args=[self.user.slug]))

        self.assertContains(page, "€25 в год")
        self.assertNotContains(page, self.portal)
        self.assertNotContains(page, self.url)

    def test_cancellation_and_stripe_outage(self, mocked_stripe):
        url = reverse("edit_payments", args=[self.user.slug])
        ending = {**self.subscription, "cancel_at_period_end": True}

        with patch("users.views.settings.stripe.Subscription.list", return_value={"data": [ending]}):
            page = self.client.get(url)

        self.assertContains(page, "Действует до")
        self.assertNotContains(page, self.url)

        with patch("users.views.settings.stripe.Subscription.list", side_effect=StripeError("unavailable")):
            page = self.client.get(url)

        self.assertContains(page, "Не удалось загрузить подписки")
        self.assertNotContains(page, "Автопродление отключено")
        self.assertContains(page, self.portal)

    def test_rejects_get_and_missing_csrf_before_calling_stripe(self, mocked_stripe):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        mocked_stripe.Subscription.retrieve.assert_not_called()
        mocked_stripe.Subscription.cancel.assert_not_called()

    def test_cancels_own_subscription(self, mocked_stripe):
        mocked_stripe.Subscription.retrieve.return_value = SimpleNamespace(
            status="active",
            customer=self.user.stripe_id,
        )

        response = self.client.post(self.url, {"csrfmiddlewaretoken": self.token})

        mocked_stripe.Subscription.cancel.assert_called_once_with("sub_own")
        self.assertContains(response, "Автопополнение отключено", status_code=200)

    def test_cancel_failure_offers_portal_with_csrf(self, mocked_stripe):
        mocked_stripe.Subscription.retrieve.return_value = SimpleNamespace(status="active", customer=self.user.stripe_id)
        mocked_stripe.Subscription.cancel.side_effect = InvalidRequestError("Cannot cancel", "subscription")

        response = self.client.post(self.url, {"csrfmiddlewaretoken": self.token})

        self.assertNotContains(response, settings.STRIPE_CUSTOMER_PORTAL_URL)
        form = BeautifulSoup(response.content, "html.parser").select_one(f'form[method="post"][action="{self.portal}"]')
        self.assertTrue(form.select_one('[name="csrfmiddlewaretoken"]')["value"])

    def test_rejects_foreign_customer_id(self, mocked_stripe):
        mocked_stripe.Subscription.retrieve.return_value = SimpleNamespace(
            status="active",
            customer="cus_someone_else",
        )

        url = reverse("stop_subscription", args=["sub_foreign"])
        response = self.client.post(url, {"csrfmiddlewaretoken": self.token})

        mocked_stripe.Subscription.cancel.assert_not_called()
        self.assertContains(response, "Подписка не найдена", status_code=200)


class TestStripeWebhookView(TestCase):

    def setUp(self):
        self.client = HelperClient()

        self.existed_user: User = User.objects.create(
            email="testemail@xx.com",
            membership_started_at=datetime.now() - timedelta(days=5),
            membership_expires_at=datetime.now() + timedelta(days=5),
            slug="ujlbu4"
        )

    @staticmethod
    def read_json_event(event_file_name):
        current_dir = os.path.dirname(os.path.abspath(__file__))
        file_path = os.path.join(current_dir, f'./_stubs/{event_file_name}.json')
        with open(file_path, 'r') as f:
            json_event = json.load(f)

        return json_event

    def test_event_checkout_session_completed_positive(self):
        # links:
        #   https://stripe.com/docs/webhooks/signatures
        #   https://stripe.com/docs/api/events/object

        # given
        product = PRODUCTS["club1"]
        opened_payment: Payment = Payment.create(reference=f"random-reference-{uuid.uuid4()}",
                                                 user=self.existed_user,
                                                 product=product)

        strip_secret = "stripe_secret"
        with self.settings(STRIPE_WEBHOOK_SECRET=strip_secret):
            json_event = self.read_json_event('checkout.session.completed')
            json_event['data']['object']['id'] = opened_payment.reference

            timestamp = int(time.time())
            signed_payload = f"{timestamp}.{json.dumps(json_event)}"
            computed_signature = WebhookSignature._compute_signature(signed_payload, strip_secret)

            # when
            header = {'HTTP_STRIPE_SIGNATURE': f't={timestamp},v1={computed_signature}'}
            response = self.client.post(reverse("stripe_webhook"), data=json_event,
                                        content_type='application/json', **header)

            # then
            self.assertEqual(response.status_code, 200)
            # subscription prolongated
            user = User.objects.get(id=self.existed_user.id)
            self.assertAlmostEqual(user.membership_expires_at,
                                    self.existed_user.membership_expires_at + product['data']['timedelta'],
                                    delta=timedelta(seconds=10))

    def test_event_checkout_session_completed_negative_payment_not_found(self):
        # given
        strip_secret = "stripe_secret"
        with self.settings(STRIPE_WEBHOOK_SECRET=strip_secret):
            json_event = self.read_json_event('checkout.session.completed')
            json_event['data']['object']['id'] = "some-payment-reference-not-existed"  # not existed payment reference

            timestamp = int(time.time())
            signed_payload = f"{timestamp}.{json.dumps(json_event)}"
            computed_signature = WebhookSignature._compute_signature(signed_payload, strip_secret)

            # when
            header = {'HTTP_STRIPE_SIGNATURE': f't={timestamp},v1={computed_signature}'}
            response = self.client.post(reverse("stripe_webhook"), data=json_event,
                                        content_type='application/json', **header)

            # then
            self.assertEqual(response.status_code, 409)  # conflict due to payment not found (let it try latter)
            # subscription expiration not prolongated
            user = User.objects.get(id=self.existed_user.id)
            self.assertEqual(user.membership_expires_at, self.existed_user.membership_expires_at)

    def test_event_invoice_paid_with_billing_reason_subscription_create_positive(self):
        # links:
        #   https://stripe.com/docs/webhooks/signatures
        #   https://stripe.com/docs/api/events/object

        # given
        strip_secret = "stripe_secret"
        with self.settings(STRIPE_WEBHOOK_SECRET=strip_secret):
            json_event = self.read_json_event('invoice.paid')
            json_event['data']['object']['id'] = f'payment-id-{uuid.uuid4()}'
            json_event['data']['object']['billing_reason'] = "subscription_create"

            timestamp = int(time.time())
            signed_payload = f"{timestamp}.{json.dumps(json_event)}"
            computed_signature = WebhookSignature._compute_signature(signed_payload, strip_secret)

            # when
            header = {'HTTP_STRIPE_SIGNATURE': f't={timestamp},v1={computed_signature}'}
            response = self.client.post(reverse("stripe_webhook"), data=json_event,
                                        content_type='application/json', **header)

            # then
            self.assertEqual(response.status_code, 200)
            # subscription not prolonging, cause it assumes it has already done in `checkout.session.completed` event
            user = User.objects.get(id=self.existed_user.id)
            self.assertEqual(user.membership_expires_at, self.existed_user.membership_expires_at)

    def test_event_invoice_paid_with_billing_reason_subscription_cycle_positive(self):
        # given
        strip_secret = "stripe_secret"
        with self.settings(STRIPE_WEBHOOK_SECRET=strip_secret):
            self.existed_user.stripe_id = f'stripe-id-{uuid.uuid4()}'
            self.existed_user.save()

            json_event = self.read_json_event('invoice.paid')
            json_event['data']['object']['id'] = f'payment-id-{uuid.uuid4()}'
            json_event['data']['object']['billing_reason'] = "subscription_cycle"
            json_event['data']['object']['customer'] = self.existed_user.stripe_id
            product = PRODUCTS['club1_recurrent_yearly']
            json_event['data']['object']['lines']["data"][0]["plan"]["id"] = product['stripe_id']

            timestamp = int(time.time())
            signed_payload = f"{timestamp}.{json.dumps(json_event)}"
            computed_signature = WebhookSignature._compute_signature(signed_payload, strip_secret)

            # when
            header = {'HTTP_STRIPE_SIGNATURE': f't={timestamp},v1={computed_signature}'}
            response = self.client.post(reverse("stripe_webhook"), data=json_event,
                                        content_type='application/json', **header)

            # then
            # subscription prolonged
            self.assertEqual(response.status_code, 200)
            # subscription prolonged
            user = User.objects.get(id=self.existed_user.id)
            self.assertAlmostEqual(user.membership_expires_at,
                                    self.existed_user.membership_expires_at + product['data']['timedelta'],
                                    delta=timedelta(seconds=10))

    def test_event_invoice_paid_negative_user_not_found(self):
        # given
        strip_secret = "stripe_secret"
        with self.settings(STRIPE_WEBHOOK_SECRET=strip_secret):
            strip_secret = "stripe_secret"
            with self.settings(STRIPE_WEBHOOK_SECRET=strip_secret):
                self.existed_user.stripe_id = f'stripe-id-{uuid.uuid4()}'
                self.existed_user.save()

                json_event = self.read_json_event('invoice.paid')
                json_event['data']['object']['id'] = f'payment-id-{uuid.uuid4()}'
                json_event['data']['object']['billing_reason'] = "subscription_cycle"
                json_event['data']['object']['customer'] = "not-existed-user"

                timestamp = int(time.time())
                signed_payload = f"{timestamp}.{json.dumps(json_event)}"
                computed_signature = WebhookSignature._compute_signature(signed_payload, strip_secret)

                # when
                header = {'HTTP_STRIPE_SIGNATURE': f't={timestamp},v1={computed_signature}'}
                response = self.client.post(reverse("stripe_webhook"), data=json_event,
                                            content_type='application/json', **header)

                # then
                self.assertEqual(response.status_code, 409)  # conflict due to payment not found (let it try latter)
                # subscription expiration not prolonged
                user = User.objects.get(id=self.existed_user.id)
                self.assertEqual(user.membership_expires_at, self.existed_user.membership_expires_at)

    def test_event_customer_updated_positive(self):
        strip_secret = "stripe_secret"
        with self.settings(STRIPE_WEBHOOK_SECRET=strip_secret):
            self.assertEqual(self.existed_user.stripe_id, None)

            json_event = self.read_json_event('customer.updated')
            json_event['data']['object']['email'] = self.existed_user.email

            timestamp = int(time.time())
            signed_payload = f"{timestamp}.{json.dumps(json_event)}"
            computed_signature = WebhookSignature._compute_signature(signed_payload, strip_secret)

            # when
            header = {'HTTP_STRIPE_SIGNATURE': f't={timestamp},v1={computed_signature}'}
            response = self.client.post(reverse("stripe_webhook"), data=json_event,
                                        content_type='application/json', **header)

            # then
            self.assertEqual(response.status_code, 200)
            # subscription not prolonging, cause it assumes it has already done in `checkout.session.completed` event
            user = User.objects.get(id=self.existed_user.id)
            self.assertEqual(user.stripe_id, json_event['data']['object']['id'])
            self.assertEqual(user.membership_expires_at, self.existed_user.membership_expires_at)

    def test_negative_no_payload(self):
        header = {'HTTP_STRIPE_SIGNATURE': 'xxx'}
        response = self.client.post(reverse("stripe_webhook"), content_type='application/json', **header)

        self.assertEqual(response.status_code, 400)

    def test_negative_no_signature(self):
        response = self.client.post(reverse("stripe_webhook"), data={"xxx": 1}, content_type='application/json')

        self.assertEqual(response.status_code, 400)

    def test_negative_invalid_signature(self):
        header = {'HTTP_STRIPE_SIGNATURE': 'invalid-signature'}
        with self.settings(STRIPE_WEBHOOK_SECRET="stripe_secret"):
            response = self.client.post(reverse("stripe_webhook"), data={"xxx": 1}, content_type='application/json',
                                        **header)

            self.assertEqual(response.status_code, 400)


class TestCheckoutEmailValidation(TestCase):
    def test_malformed_email_cannot_create_user_or_payment(self):
        malformed = "a@b.com'"

        with patch("payments.views.stripe.stripe") as stripe, patch(
            "payments.views.yookassa.YookassaPayment.create",
        ) as yookassa:
            for route in ("pay", "rubles"):
                with self.subTest(route=route):
                    response = self.client.get(reverse(route), {"email": malformed, "product_code": "club1"})
                    self.assertEqual(response.status_code, 200)
                    self.assertFalse(User.objects.filter(email=malformed).exists())

        stripe.checkout.Session.create.assert_not_called()
        yookassa.assert_not_called()
