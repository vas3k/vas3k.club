# Payments and webhooks

## Records and products

`Payment` stores a provider reference, member, product code, amount, status and serialized data. `payments/products.py` maps product codes to activators. A membership product adds time to the later of the current expiry and now. It queues registration mail for accounts awaiting an intro and renewal mail otherwise. An invite product creates a redeemable invite and queues confirmation. Ticket sales have a [separate webhook](../community/participation.md).

## From checkout to activation

- The checkout view creates a provider session and a started payment. The browser return page displays the result. The verified callback drives fulfillment.
- Stripe checkout uses the session ID to finish the pending payment. Verify the raw body, signature and webhook secret with `parse_stripe_webhook_event`. Skip the initial subscription invoice because checkout handles activation. Renewals create successful payments keyed by invoice ID.
- YooKassa uses the provider payment ID. Preserve the IP allowlist and production test-event rejection. Fetch the payment from YooKassa on success and use the verified status, email and product code.
- Resolve the catalog product and invoke its activator with the payment and recipient. Keep payment success, entitlement activation and message delivery distinct when diagnosing a partial failure.

## Cancellation

Cancel Stripe subscriptions only via authenticated POST with CSRF. Match the Stripe customer to `request.me.stripe_id` before cancellation.

## Redelivery and checks

`Payment.finish` rejects a successful transition for an already finalized row. Its check and save are separate. Stripe renewals call `Payment.create` directly and `reference` has no uniqueness constraint. Check concurrent callbacks and failure after finalization before relying on a retry.

Mock providers and delivery. Verify invalid callbacks, duplicate deliveries, initial subscription versus renewal, and the resulting membership date or invite count. Keep raw provider payloads and customer contact details out of logs.
