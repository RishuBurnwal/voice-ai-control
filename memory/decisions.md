# DECISIONS

## 2026-10-18 — Preserve dirty baseline

- The repository already contains extensive uncommitted changes on `master`.
- I did not create a branch, reset files, or commit anything during bootstrap.
- Reason: preserve the user's current work and keep the connected branch stable until the
  user explicitly approves a branch/commit operation.

## 2026-10-18 — Use code-only graph fallback

- Full semantic extraction was attempted and rejected by the configured Gemini backend with
  an invalid-key response.
- A local code-only extraction was used to produce a usable graph without exposing secrets
  or inventing semantic relationships.
