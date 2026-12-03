## Summary

Describe the user-visible or operator-visible outcome.

## Validation

- [ ] `make check` passes.
- [ ] `make check-full` passes when the change affects integration or browser behavior.
- [ ] Tests cover the changed behavior and relevant failure paths.
- [ ] Documentation matches the implemented contract.

## Security review

- [ ] Authorization remains enforced on the server.
- [ ] Cross-organization access has a negative test where applicable.
- [ ] Logs and errors do not expose credentials, tokens, personal data, or webhook payloads.
- [ ] Schema, migration, cryptography, billing, activation, and audit effects are described below.

Security and data-model notes:

<!-- State "None" when the change has no relevant effect. -->
