# ADR 0002: Refresh-Token Rotation with Family Reuse Detection

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

Mobile courier apps stay signed in for days over untrusted networks. Long-lived JWT access tokens are risky because they cannot be cheaply revoked.

## Decision

Issue short-lived JWT access tokens (15 minutes) paired with high-entropy opaque refresh tokens whose **SHA-256 hash** is stored in `refresh_tokens` with a `family_id`. Every refresh rotates the token and marks the previous row revoked. Presenting any already-revoked token revokes the entire family immediately.

## Trade-offs

- **Gain:** Compromised refresh tokens are detected on replay and cut off across the session family; raw tokens are never stored in the database.
- **Cost:** Mobile clients must serialize concurrent refresh requests (single-flight interceptor) so two parallel refreshes do not accidentally trigger reuse detection.
