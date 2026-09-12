# Changelog / decisions

Admin dashboard for an external AI voice IVR backend. Decisions made without asking:

- **Base API URL** is editable at runtime (Settings), stored in `localStorage`
  (`ivr_api_base_url`), seeded from `VITE_IVR_API_URL` if provided.
- **Demo data mode** (Settings toggle) serves mock responses that match the documented
  contract exactly, so every screen can be verified before the backend is live. Excel
  export always requires the real backend.
- **Active provider**: the contract only documents `POST /api/settings/provider`. The app
  tries `GET /api/settings/provider` and falls back to a locally cached provider id after
  a successful save.
- **Provider credential fields** are always read from `GET /api/providers` — nothing is
  hardcoded per provider. Fields are masked when marked `secret`/`type: password`, or when
  the field name contains token/secret/password/key.
- **Overview metrics** are derived from page 1 of `/api/calls` and `/api/appointments`
  since the contract exposes no stats endpoint.
- **Filters** (date range, outcome) live in the URL and are applied to the current page of
  server results; pagination follows the backend's `page` parameter.
- **Response shape tolerance**: list endpoints accept either `{items,page,total_pages,total}`
  or a bare array.
