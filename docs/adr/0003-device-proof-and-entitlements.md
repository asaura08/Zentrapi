# ADR 0003: Require Ed25519 device proof for activation

- Status: Accepted
- Date: 2026-12-03

## Context

A caller-provided device string is not proof of device possession and can be
replayed to occupy or replace license slots. Sequential license identifiers and
tokens in URLs also create avoidable disclosure risks.

## Decision

Each client generates an Ed25519 key pair. Activation starts with an opaque
license credential and public device key, followed by a five-minute challenge.
The device signs a purpose-bound message; Redis consumes the challenge once.

After verification, a database transaction locks the license and allocates a
device slot. The returned entitlement is signed by a separate Ed25519 key pair,
expires after 24 hours, identifies the device key fingerprint, and carries a
license revision and key identifier.

Refresh and device-initiated deactivation require a new signed challenge.
Tenant administrators may revoke an activation through the authenticated
control plane.

## Consequences

- A reference client must securely retain its device private key.
- Device key theft permits impersonation until the activation is revoked.
- Products that need immediate revocation must perform online introspection;
  otherwise revocation takes effect when the entitlement expires.
- Signing-key rotation requires an operator-managed rollover; this repository
  publishes the active public key but does not automate a multi-key overlap.
