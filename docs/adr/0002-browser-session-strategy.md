# ADR 0002: Keep access tokens in memory and rotate refresh cookies

- Status: Accepted
- Date: 2026-12-03

## Context

Persisting bearer tokens in browser storage increases the impact of a script
injection. Long-lived access tokens also delay revocation after a role,
membership, or password change.

## Decision

The browser receives a 15-minute access token in the response body and keeps it
only in memory. A seven-day refresh token is sent in an `HttpOnly`,
`SameSite=Strict` cookie. Deployed environments require the `Secure` attribute;
the loopback HTTP demo does not set it. The server stores the token hash and
rotates the credential on every refresh. Reuse of a superseded token revokes
the complete token family.

The access token identifies a refresh session and active organization. Current
membership and capabilities are loaded by the API for each request.

## Consequences

- Reloading the portal requires a refresh request.
- Refresh requests are serialized within one running portal instance. Separate
  browser tabs do not share access tokens or a cross-tab refresh lock.
- Production must use TLS and a single-origin or explicitly reviewed cookie
  deployment.
- Password reset and administrator revocation can terminate active sessions.
