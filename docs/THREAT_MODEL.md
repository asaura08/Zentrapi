# Threat model

## Scope

This model covers the Zentrapi API, browser portal, database state, Redis
protocol state, runtime signing keys, device activation protocol, and Stripe
integration. Host compromise, Stripe account takeover, malicious client
hardware, and volumetric denial of service beyond the application edge are
outside the application's direct control.

## Assets

- Authentication and refresh sessions.
- License activation credentials and signed entitlements.
- Authentication and entitlement signing keys.
- Organization membership, billing state, and device allocation.
- Stripe webhook authenticity and ordering.
- Audit evidence and personal data required for user accounts.

## Adversaries

- An unauthenticated internet client.
- An authenticated member attempting privilege escalation.
- A member attempting to access another organization.
- A license holder attempting to exceed device limits.
- A client replaying challenges, entitlements, refresh tokens, or webhooks.
- A script attempting credential stuffing or resource exhaustion.
- A contributor accidentally committing a secret or production artifact.

## Security invariants

1. Every tenant resource access is constrained by an organization context.
2. Membership and platform privileges cannot be changed through generic user
   update schemas.
3. Browser refresh tokens are never available to JavaScript or stored in clear
   text by the server.
4. Authentication and entitlement signing keys are separate and loaded only at
   runtime.
5. A device slot is allocated only after proof of the corresponding private key.
6. A challenge is purpose-bound, expires, and can be consumed once.
7. An expired, suspended, or revoked license cannot mint or refresh an
   entitlement.
8. A verified provider event with a given ID and payload affects billing state
   at most once.
9. Logs and audit metadata do not contain bearer credentials, full webhook
   bodies, activation secrets, or signed entitlements.

## Threats and controls

| Threat | Primary controls | Verification |
| --- | --- | --- |
| Cross-tenant IDOR | Membership dependency, organization predicates, `404` for foreign IDs | Role-boundary and cross-tenant API tests |
| Self-elevation | Narrow schemas, dedicated membership routes, bootstrap-only platform role | Negative role and API tests |
| Refresh-token theft or replay | Restricted cookie, hashed storage, rotation, family revocation | Rotation and reuse tests |
| Browser token extraction | Access token held only in memory, restrictive gateway CSP, Vue output escaping | Session and browser tests; gateway configuration review |
| Device-slot over-allocation | License row lock, device-limit check, unique activation constraint | Device-limit and duplicate-activation API tests |
| Activation replay | Redis one-time challenge and signed purpose-bound message | Replay, expiry, wrong-key, and purpose validation tests |
| Forged entitlement | Ed25519 signatures, audience and temporal claims, distinct key pair and key ID | Signature, wrong-key, and configuration tests |
| Webhook spoofing or replay | Provider signature verification, unique event ID, payload hash, ordered projection | Invalid, duplicate, reordered, mismatch, and retry tests |
| Rate-limit bypass | Redis-backed fixed windows and explicit trusted-proxy networks | Store, proxy identity, and HTTP-header tests |
| Secret disclosure | Ignored runtime generation, tracked-file policy, full-history secret scan | Public audit script and Gitleaks CI gate |
| Sensitive audit data | Action-specific field allowlist, type and length limits | Audit allowlist unit tests |
| Dependency or source vulnerability | Locked dependencies, dependency audits, CodeQL extended queries | CI dependency and CodeQL workflows |

## Known limitations

- A general-purpose operating system cannot provide trustworthy hardware
  identity. A copied device private key can impersonate that device.
- A short-lived entitlement can remain usable until expiry after server-side
  revocation unless the consuming product also performs online introspection.
- Application limits do not replace edge protection against large distributed
  traffic floods.
- Fixture billing validates the application state machine, not Stripe's service
  availability.
- Password recovery keeps response content uniform, but synchronous SMTP can
  still make response timing differ for an existing account. A production
  deployment should use a transactional outbox and worker when that signal is
  in scope.
- Billing projection and license issuance are independent. Subscription changes
  do not automatically grant or revoke a license.
- The application audit trail has no mutation API, but it is not an external,
  cryptographically immutable ledger and remains subject to database-operator
  access.

## Change review

Any change to a trust boundary, token claim, role capability, tenant query,
billing transition, activation message, or logged field requires an update to
this model and a negative test demonstrating the control.
