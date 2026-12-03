# Stripe test mode

Zentrapi includes a Stripe provider for validating customer, subscription
checkout, billing portal, and webhook projection flows. This guide is limited
to Stripe test mode and the loopback-bound local reference stack.

Never place live-mode keys in this environment. Runtime values belong only in
the ignored `.env` file and must not be copied into issues, screenshots, shell
history, or commits.

## Prerequisites

- The repository's normal Docker, Compose, Make, and OpenSSL requirements.
- A Stripe account with test mode enabled.
- Stripe CLI authenticated to that test account.
- One recurring test-mode Price. Keep its `price_...` identifier available.
- Test-mode Billing Portal settings configured if you want to exercise the
  portal session flow.

## Start from isolated state

Do not switch an existing fixture database in place. Fixture and Stripe billing
accounts intentionally cannot be mixed for one organization.

```bash
make demo-down
make bootstrap
```

`make demo-down` removes the local Compose volumes, generated `.env`, and
runtime keys. `make bootstrap` then creates fresh ignored local material.

## Forward signed webhooks

In a separate terminal, start the Stripe CLI listener:

```bash
stripe listen \
  --forward-to http://127.0.0.1:8080/api/v1/billing/webhooks/stripe
```

Keep the listener running. Copy the `whsec_...` signing secret it prints; the
API uses that value to verify the exact request body. It is expected that early
forward attempts fail until the local stack starts.

## Configure the provider

Edit the generated `.env` and set only test-mode values:

```dotenv
ZENTRAPI_BILLING_PROVIDER=stripe
ZENTRAPI_STRIPE_SECRET_KEY=sk_test_REPLACE_LOCALLY
ZENTRAPI_STRIPE_WEBHOOK_SECRET=whsec_REPLACE_LOCALLY
```

Leave `.env` untracked. The fixture webhook secret may remain present; it is
unused while the Stripe provider is selected.

Start the stack:

```bash
make demo
```

The command prints the synthetic administrator credentials. Sign in at
`http://127.0.0.1:8080`.

## Connect a plan and run checkout

1. Open **Plans** and edit a synthetic plan.
2. Set **Stripe price ID** to the recurring test-mode `price_...` value.
3. Open **Billing**, select that plan, and continue to Stripe Checkout.
4. Complete checkout with Stripe test data.
5. Return to Zentrapi and refresh Billing after the CLI has forwarded the
   subscription events.

Zentrapi creates or reuses one provider customer per organization. Checkout
and portal requests use server-derived idempotency keys. The webhook endpoint
verifies Stripe's signature, validates organization/customer/plan metadata,
deduplicates event IDs and payload hashes, and refuses older events to replace
newer subscription state.

The billing projection does not create, revoke, or update licenses. License
issuance remains an explicit administrator action.

## Exercise the billing portal

After checkout has created the billing account, use **Manage billing** on the
Billing page. Stripe hosts the portal and returns the browser to the configured
local origin. If Stripe rejects portal creation, verify that the test-mode
Billing Portal configuration is active for the same account as the API key.

## Verify and clean up

- The Billing page should show the projected subscription status and period.
- The Audit page should contain checkout and portal creation events without
  customer IDs, URLs, webhook bodies, or credentials.
- The Stripe CLI should report successful webhook forwarding.
- `docker compose logs backend` should not contain a raw webhook body or key.

Remove all local state when finished:

```bash
make demo-down
```

The reference stack is not a production deployment. Live-mode rollout requires
an independent review of TLS termination, secrets management, database and
Redis durability, observability, webhook delivery operations, backups, and
edge traffic controls.
