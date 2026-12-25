# Security Policy

This repository is an open-source portfolio project demonstrating backend engineering practices. It contains no production customer data or real secrets.

## Reporting a Vulnerability

If you spot a security issue in this codebase, please email **muhidinnasir48@gmail.com** rather than opening a public issue, with reproduction steps and the affected endpoint or file.

## Built-in Security Controls

- Argon2id password hashing
- Short-lived JWT access tokens with explicit claim requirements (`iss`, `aud`, `jti`, `exp`)
- Opaque refresh tokens stored as SHA-256 hashes with family revocation on reuse
- Public signup restricted to `customer` and `courier` roles
- Non-PII public tracking view
- Fail-fast startup validation in `staging` and `production` environments
- Non-root container image in `Dockerfile`
