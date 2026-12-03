# Zentrapi

Zentrapi is a multi-tenant control plane for software entitlements, signed
device activation, subscription lifecycle management, and auditable access
control.

This repository is a generalized public edition of a private system designed
and operated in production by the founder of MetaZenIT. Production customer
data, infrastructure details, credentials, domains, and commercial
configuration are not part of this edition.

## What it demonstrates

- Organization isolation enforced by authorization dependencies and
  tenant-scoped database queries.
- A fixed, reviewable role model for platform administrators, tenant
  administrators, license managers, auditors, and viewers.
- Short-lived access tokens with rotating refresh sessions.
- Ed25519 device proof before a signed entitlement is issued.
- Transactional device limits and license revocation.
- Stripe test-mode customer, checkout, portal, and webhook flows, with a
  deterministic fixture provider for local development and CI.
- An application audit trail whose detail fields are explicitly allowlisted.
- A typed Vue interface with an automated check against the API's required
  OpenAPI operations.

## Product tour

Every screen below is generated from the committed fictional Northstar data
set. No production account, customer, domain, or credential appears in these
images.

### Operational overview

![Zentrapi organization overview with license capacity and recent audit activity](docs/images/zentrapi-overview.png)

### License inventory

![Zentrapi searchable license inventory with device utilization and enforcement state](docs/images/zentrapi-licenses.png)

### Signed license and device allocation

![Zentrapi license detail with entitlement revision and synthetic device activations](docs/images/zentrapi-license-detail.png)

### Subscription projection

![Zentrapi billing view with an active synthetic subscription and provider portal action](docs/images/zentrapi-billing.png)

## Architecture

```mermaid
flowchart LR
    Browser[Vue portal] --> Gateway[Single-origin gateway]
    Device[Device client] --> Gateway
    Stripe[Stripe test mode] --> Gateway
    Gateway --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis)]
    API --> Mail[Mailpit in local demo]
    API --> Keys[Runtime signing keys]
```

The API owns authorization and tenant policy. The browser only uses
capabilities returned by the API to shape the interface; hiding a control is
never treated as authorization. PostgreSQL stores durable state, while Redis
holds distributed rate-limit state and short-lived activation challenges.

The detailed design is documented in
[Architecture](docs/ARCHITECTURE.md) and the
[Threat model](docs/THREAT_MODEL.md).

## Security model

- Access tokens are short-lived and remain in browser memory.
- Refresh tokens are rotated, stored as hashes, and delivered through an
  `HttpOnly`, `SameSite=Strict` cookie. Deployed environments also require the
  cookie's `Secure` attribute.
- Authentication and license entitlements use separate Ed25519 key pairs.
- License activation requires an opaque credential and a signature from a
  device-generated key.
- Cross-organization identifiers resolve as not found.
- Stripe events are verified, deduplicated, and applied in one database
  transaction.
- Production configuration fails closed without external keys, Redis, an HTTPS
  browser origin, encrypted SMTP transport, or billing-provider credentials.

See [SECURITY.md](SECURITY.md) for reporting instructions and supported
security expectations.

## Local demo

Requirements:

- Docker Engine with Docker Compose v2
- GNU Make
- OpenSSL

Start the complete synthetic environment:

```bash
make demo
```

The bootstrap command creates ignored development keys and credentials, starts
the stack, runs migrations, and loads deterministic data for the fictional
`Northstar Systems` organization. No external service or real customer data is
required. The command prints the local URL and locally generated demo
credentials.

The default billing provider replays deterministic fixtures. To exercise the
real integration, follow the isolated [Stripe test-mode guide](docs/STRIPE_TEST_MODE.md).
Do not use live-mode credentials with the reference stack.

Stop the environment and remove its generated state:

```bash
make demo-down
```

## Development

Run the fast validation loop:

```bash
make check
```

Run the release gate, including integration and browser tests:

```bash
make check-full
```

The frontend maintains explicit TypeScript API types. The full integration
check retrieves the running API's OpenAPI document and verifies that every
operation required by the portal is present.

## Repository map

```text
backend/     FastAPI application, migrations, focused services, and tests
frontend/    Vue portal, typed API boundary, and browser tests
docs/        Architecture, threat model, and design decisions
scripts/     Reproducible bootstrap, validation, and release helpers
```

## Deliberate limits

- The included deployment is a local reference stack, not a turnkey
  production platform.
- Device proof establishes possession of a software key. It is not hardware
  attestation and cannot establish the physical identity of a device.
- The fixture billing provider is for reproducible development. Production
  billing requires Stripe test validation followed by an independent rollout
  review.
- The project does not claim resistance to every denial-of-service technique;
  edge rate limiting and capacity controls remain deployment responsibilities.

## Provenance

The backend began from the MIT-licensed FastAPI Full Stack Template and was
subsequently redesigned around the entitlement domain. The frontend was
bootstrapped with `create-vue`. Upstream copyright and license notices are
retained in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

The public edition was prepared in a clean source history so that private
operational material remains outside this repository. Upstream attribution is
preserved in full.

## License

Original Zentrapi code is licensed under the
[Apache License 2.0](LICENSE). Third-party portions remain subject to their
respective notices and licenses.
