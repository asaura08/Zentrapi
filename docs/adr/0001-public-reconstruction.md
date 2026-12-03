# ADR 0001: Reconstruct the public edition from a clean history

- Status: Accepted
- Date: 2026-12-03

## Context

The private system contains operational history, deployment-specific material,
and compatibility decisions that are not part of a reusable public product.
Changing that repository's visibility would also make it difficult to present
a minimal schema and a complete upstream attribution package.

## Decision

The public edition is built in a new repository history. Only reviewed domain
behavior is carried forward. The schema starts from one canonical migration and
all data is synthetic.

The Apache-2.0 license covers original Zentrapi code. Required MIT notices for
the FastAPI Full Stack Template and the CC0 provenance of `create-vue` are
retained separately.

## Consequences

- The operational repository remains a private historical archive.
- The public history records the public edition rather than private operations.
- Compatibility with the private deployment database is intentionally not
  provided.
- Provenance remains explicit even though private history is not published.
