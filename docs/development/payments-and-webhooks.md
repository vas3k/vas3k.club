# Payments and webhooks

## Records and products

`Payment` stores a provider reference, member, product code, amount, status and serialized data. `payments/products.py` maps product codes to activators. A membership product adds time to the later of the current expiry and now. It queues registration mail for accounts awaiting an intro and renewal mail otherwise. An invite product creates a redeemable invite and queues confirmation. Ticket sales have a [separate webhook](../community/participation.md).

## From checkout to activation

- The checkout view creates a provider session and a started payment. The browser return page displays the result. The verified callback drives fulfillment.
- Verify the raw Stripe body and signature with `parse_stripe_webhook_event`. Acknowledge unrelated signed events. Keep `customer.created` and `customer.updated` for customer mapping.
- For `checkout.session.completed` and `checkout.session.async_payment_succeeded`, fulfill only `paid` sessions using the session ID. Enable the latter event before accepting delayed payment methods.
- Only `invoice.paid` with `billing_reason=subscription_cycle` renews membership. Checkout handles the initial payment. The first invoice line’s `plan.id` must match a recurring product, including legacy plans. Check this field before upgrading the webhook API version.
- YooKassa uses the provider payment ID. Preserve the IP allowlist and production test-event rejection. Fetch the payment from YooKassa before taking locks. Require successful status, email metadata and a matching product. Credit the user linked to the pending payment even if their email changed.
- Resolve the catalog product and invoke its activator with the payment and recipient. Keep payment success, entitlement activation and message delivery distinct when diagnosing a partial failure.

## Customer portal

Only the owner sees the management controls. The authenticated, CSRF-protected portal POST reads the current member from the database. Create a short-lived Stripe portal session only for their stored customer ID when the verified Club email matches Stripe. Otherwise, or on a Stripe error, use the hosted login with a prefilled email. Never cache the session URL or accept a customer ID or return URL from the browser.

## Cancellation

Cancel Stripe subscriptions only via authenticated POST with CSRF. Match the Stripe customer to `request.me.stripe_id` before cancellation.

## Redelivery and checks

`Payment.reference` is unique. Migration 0006 keeps the earliest successful row (otherwise the oldest row) and prefixes historical duplicates with `duplicate-<payment UUID>-` (truncated to 256 characters total). It does not recalculate memberships. Rolling back the constraint leaves those names in place. Django rebuilds the reference indexes in the same transaction, briefly locking the payments table.

`payments.helpers.finish_payment` locks the pending row and activates it in the same transaction. Stripe renewals use `get_or_create` by invoice ID and only activate on creation. Lock the member before reading their expiry so two distinct payments both count. Queue emails after commit. A repeated success returns 200 without activating again. Admin-issued invites reject reused references, and Godmode links invites by payment UUID.

Mock providers and delivery. Verify invalid callbacks, duplicate deliveries, initial subscription versus renewal, and the resulting membership date or invite count. Keep raw provider payloads and customer contact details out of logs.
