# QA audit trail

## Phase 0 — Project report

- React 19, TanStack Start/Router, Vite 8, Tailwind 4; npm/package-lock.json.
- FastAPI/Psycopg PostgreSQL backend with pytest (40 existing tests).
- Frontend entries: src/router.tsx, src/routes/__root.tsx, src/server.ts.
- Routes: /, /settings, /setup, /calls, /calls/$callId, /appointments.
- No authentication or checkout flow exists. Provider configuration is the only
  write form. Calls/appointments are read-only views; no create/delete UI exists.
- Development: npm run dev (default 5173). Native main.py: dashboard 3000/API 8000.
- README.md, SETUP.md, AGENTS.md and existing verification documentation read.
- No pre-existing Git repository. Initialized a local repository for requested
  iteration commits; no remote or published history was changed.

## Phase 1 — Test tooling

- Added @playwright/test as explicitly requested; @axe-core/playwright is required
  for the requested automated accessibility audits. No other dependencies added.
- Browser tests will exercise the real dashboard with explicit, deterministic
  API contract fixtures. These fixtures do not validate the absent business API.
  Real backend gaps will be reported separately; no production-ready claim may
  be inferred from a passing frontend suite.

## Phase 2 — Static baseline

- npm run build: passed, existing vite-tsconfig-paths native-resolution warning.
- npm run typecheck: passed.
- npm run lint: zero errors, eight warnings: seven mixed component/helper exports
  and one unstable useMemo dependency in provider setup.
- Python has no configured linter; ruff is not installed. Existing pytest remains
  the backend check; do not add a linter dependency just for an unused tool.
- No TODO/FIXME matches in application sources.
- Suspect bugs: browser-only settings read during SSR hydration; no URL validation;
  provider credentials remain in the form after save; demo save claims a provider
  is ready for calls; page search accepts fractions/Infinity; duration formatting
  can yield 0:60; filtering only the loaded page can give misleading results.
- Production blockers already documented: absent dashboard business endpoints,
  no admin authentication, AI/recording/booking pipeline incomplete, real Twilio
  audio gate not passed, Docker unverified. Live credentials will not be invented.
