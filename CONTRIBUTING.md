# Contributing

Contributions should preserve the security and tenant-isolation invariants
documented in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Development workflow

1. Create a focused branch from `main`.
2. Run `make demo` for the local synthetic environment.
3. Add tests for every behavior change.
4. Run `make check` while iterating.
5. Run `make check-full` before requesting review.
6. Describe security, schema, API, and migration effects in the pull request.

The frontend API types are maintained explicitly. When a portal dependency on
an endpoint changes, update the corresponding TypeScript type and the required
operation list in `frontend/scripts/check-api-contract.mjs`. The live
integration test checks that list against the backend OpenAPI document.

## Code expectations

- Keep authorization dependencies and organization predicates visible at each
  resource boundary.
- Routers own request-level transactions; use a focused service for behavior
  shared across routes or for an external provider boundary.
- Keep each mutation atomic. Do not add intermediate commits that can separate
  business state from its audit event.
- Public schemas must not accept privilege or organization fields implicitly.
- Do not log credentials, entitlement tokens, webhook payloads, reset tokens,
  invitation tokens, or personal data.
- Avoid claims about security or performance without a reproducible test.
- Keep documentation and user-facing text in English.

## Database changes

Schema changes require an Alembic migration, upgrade coverage from an empty
database, and an `alembic check` result without drift. Published migrations are
append-only.

## Security-sensitive changes

Changes to authentication, authorization, cryptography, billing, activation,
or audit behavior require:

- Negative tests for bypass and cross-organization access.
- A threat-model update when a trust boundary changes.
- Explicit review of log and error redaction.
- Confirmation that no new secret is required in browser code.

Potential vulnerabilities should be reported privately according to
[SECURITY.md](SECURITY.md), not submitted as an ordinary issue.
