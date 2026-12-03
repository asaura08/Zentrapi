# Changelog

All notable changes to Zentrapi are documented here. The project follows
Semantic Versioning once the first public release is tagged.

## Unreleased

### Added

- Multi-tenant entitlement and license control plane with a typed Vue portal.
- Fixed, auditable role model and server-side tenant isolation.
- Rotating browser sessions, password recovery, invitations, and SMTP delivery.
- Separate runtime Ed25519 keys for authentication and product entitlements.
- Purpose-bound device challenges, device proof, signed entitlements, and
  transactional device limits.
- Provider-neutral billing accounts with Stripe test-mode customer, checkout,
  portal, and ordered webhook projection flows.
- Deterministic billing fixtures and a synthetic Northstar Systems data set.
- Redis-backed rate limits for authentication and other sensitive operations.
- Audit detail allowlists and organization-scoped audit views.
- Reproducible Docker demo with PostgreSQL, Redis, Mailpit, and a single-origin
  gateway.
- Backend, frontend, browser, migration, API-contract, container, dependency,
  secret, and CodeQL validation workflows.

### Security

- Deployed configuration fails closed without external signing keys, Redis,
  HTTPS browser origin, encrypted SMTP transport, and provider credentials.
- Access tokens remain in browser memory; refresh credentials are hashed,
  rotated, and sent in restricted cookies.
- Authentication and entitlement signing keys must be distinct.
- The reference gateway applies a restrictive Content Security Policy and
  related browser security headers.
