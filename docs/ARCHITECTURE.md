# Architecture

## Purpose

Zentrapi controls who may use a licensed product, which entitlements apply,
and how many devices may be active. It also projects billing-provider
subscription state for an organization. Billing and license issuance are
deliberately separate workflows in the current implementation.

Durable business state lives in PostgreSQL. Redis holds short-lived protocol
and rate-limit state. Authorization and tenant policy remain inside the API.

## Components

| Component | Responsibility |
| --- | --- |
| Gateway | Serves one browser origin, forwards `/api` requests, and applies browser security headers in the reference stack. |
| Vue portal | Presents server-authorized operations and keeps access tokens in memory. |
| FastAPI service | Validates input, enforces policy, owns transactions, and exposes OpenAPI. |
| PostgreSQL | Stores organizations, memberships, catalog, licenses, sessions, billing state, and audit events. |
| Redis | Stores distributed rate limits and one-time activation challenges. |
| Mailpit | Captures invitation and reset messages in the local demo only. |
| Runtime keys | Sign authentication tokens and license entitlements with separate key pairs. |

## Domain model

- A `User` may belong to multiple `Organization` records through a
  `Membership` with one fixed role.
- A `Product` has one or more `Plan` records. A plan defines entitlements and a
  device limit.
- A `License` belongs to one organization and product and is issued explicitly
  through the license API. The data model permits an optional subscription
  reference, but webhook processing does not issue, revoke, or modify licenses.
- A `DeviceActivation` binds a license slot to an Ed25519 public key.
- A `BillingAccount` maps an organization to one provider customer. A
  `Subscription` records the projected provider state.
- A `WebhookEvent` makes provider processing idempotent.
- `RefreshSession`, `Invitation`, and `PasswordReset` store token hashes, never
  bearer values.
- `AuditEvent` records application evidence. The API exposes creation and
  read paths, but no mutation or deletion endpoint.

Public identifiers use UUIDs. Identifier entropy is defense in depth, not an
authorization control.

## Request boundaries

FastAPI dependencies authenticate the session, resolve the active membership,
and enforce a required capability. Routers validate transport input and own
most resource queries and database transactions. Focused services contain
shared authentication, billing-provider, email, and audit behavior. The code
does not introduce a repository abstraction: tenant boundaries are visible in
the query predicates and are covered by negative API tests.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant D as PostgreSQL
    participant R as Redis

    B->>A: Request with short-lived access token
    A->>D: Load session, user, and active membership
    A->>A: Resolve role and required capability
    A->>D: Query resource constrained by organization
    A->>D: Apply mutation and append audit event
    A-->>B: Typed response
```

An identifier owned by another organization resolves to `404`. The response
does not disclose whether the resource exists.

Platform catalog and organization administration use separate platform-admin
dependencies. Role changes protect the last active tenant administrator by
locking the organization while the invariant is checked.

## Authentication and authorization

Access tokens contain identity, session, organization, issuer, audience, and
expiry claims. They do not contain a durable permission snapshot. Every request
loads current session and membership state before resolving the fixed
role-to-capability map.

The browser stores the access token only in memory. A rotating refresh token is
delivered in a restricted cookie and persisted only as a hash. Reuse of an old
refresh token revokes its token family.

## Device activation

1. A license holder submits an opaque activation credential and a device public
   key.
2. The API stores a short-lived, purpose-bound challenge in Redis.
3. The device signs the challenge.
4. The API consumes the challenge atomically and verifies the signature.
5. A database transaction locks the license, checks state and expiry, and
   allocates a slot.
6. The API returns a short-lived entitlement signed by the license key pair.

The entitlement carries a key identifier, license revision, audience, product,
device key fingerprint, entitlements, and temporal claims. Revocation increments
the license revision. Device proof does not claim hardware attestation.

## Billing lifecycle

Billing is represented behind a provider interface. The fixture provider gives
the local demo deterministic behavior; the Stripe provider creates test-mode
checkout and portal sessions and verifies webhooks.

Creating checkout, customer, and portal sessions uses derived idempotency keys.
The API also records a pending checkout so a conflicting checkout cannot be
started for the same organization during its validity window.

Provider event IDs are unique per provider. A verified event is claimed with a
row lock, applied to the billing account or subscription projection, and marked
successful in the same database transaction. A replay with the same payload is
acknowledged without applying the transition again; reuse of an event ID with a
different payload is rejected. Older provider events cannot overwrite newer
subscription state. Events whose organization, customer, or plan metadata do
not match are retained as failed processing evidence.

Subscription events do not change license state. This avoids silently granting
or revoking product access from an incomplete commerce event; an explicit
application workflow would be required to connect the two.

## Transactional email

Invitations and password resets are delivered through SMTP. The local Compose
stack routes them to Mailpit. Deployed environments require an SMTP host and
either STARTTLS or implicit TLS. Password recovery returns the same status and
body when an account is absent or delivery fails. SMTP delivery is synchronous
in this edition, so deployments that require uniform response timing should
move delivery to a transactional outbox and worker.

## Rate limiting and browser boundary

Sensitive POST routes for login, password recovery, invitations, device
activation, and billing webhooks use fixed-window Redis limits. Client address
forwarding is honored only when the direct peer belongs to a configured trusted
proxy network. Deployed environments fail closed if Redis is unavailable.

The reference gateway applies a restrictive Content Security Policy,
frame-ancestor denial, MIME sniffing protection, and referrer restrictions.
Equivalent headers must be preserved by any replacement production gateway.

## Audit data

Audited mutations append their event within the same application transaction.
Covered operations include login and organization switching, password reset,
invitation acceptance, membership and catalog changes, license and activation
changes, profile updates, and billing session creation. Event details pass
through an action-specific allowlist with length and type limits. Tokens,
webhook bodies, activation credentials, and invitation or reset values are not
accepted as audit details.

## Deployment model

The included Compose stack is a local reference environment bound to loopback
by default. PostgreSQL and Redis have no host ports, and application containers
drop Linux capabilities and use read-only filesystems where practical.

Production operators must supply external secrets, durable backups, TLS
termination, observability, database and Redis hardening, image provenance,
and edge traffic controls. The local Compose file is not a production
deployment specification.

Liveness checks only process health. Readiness checks database and Redis
availability without calling Stripe or returning internal exceptions.
