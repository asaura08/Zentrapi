# Security policy

## Supported versions

Security fixes are applied to the latest published release and the default
branch. Older releases are not maintained unless a release note says otherwise.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting feature for this repository. Do
not open a public issue, discussion, or pull request containing exploit details,
credentials, personal data, or a working proof of concept.

Include:

- The affected revision or release.
- The component and endpoint involved.
- Preconditions and a minimal reproduction.
- Expected and observed behavior.
- The potential impact and any safe mitigation already tested.

Reports are acknowledged after they are reviewed. Remediation and disclosure
timelines depend on severity, exploitability, and release complexity. Please do
not access systems or data that you do not own or have explicit permission to
test.

## Security boundaries

Zentrapi is responsible for:

- Application authentication and session rotation.
- Organization isolation and role enforcement.
- License activation, signed entitlements, and revocation state.
- Verification and idempotent processing of billing webhooks.
- Action-specific audit detail allowlists and an audit API without mutation or
  deletion operations.

Operators remain responsible for:

- TLS termination, edge filtering, backups, monitoring, and incident response.
- Secret provisioning and key rotation.
- Database, Redis, container host, and network hardening.
- Stripe account controls and production webhook configuration.
- Reviewing retention requirements for audit and personal data.

## Handling secrets

The repository must never contain runtime keys, credentials, `.env` files,
production exports, webhook payloads, database dumps, or real customer data.
Development keys are generated locally under ignored runtime state. A value
committed to Git must be treated as disclosed even if the repository was
private or the commit was later removed.
