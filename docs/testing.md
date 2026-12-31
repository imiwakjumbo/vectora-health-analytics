# Testing

All data in the tests is synthetic. Test identifiers follow the GSS code shape so that
validation paths are exercised; nothing real is loaded and no network call is made unless a
live test is explicitly enabled.

## Suites

| Suite | Where | Needs | Count | What it proves |
| --- | --- | --- | --- | --- |
| Backend unit | `backend/tests/unit/` | nothing | 48 | statistical methods (known answers, edge cases, regime-change backtest), Fingertips CSV parsing, validation and quality checks, host allow-list and admin-token rules, every source adapter's parsing and fetch logic against synthetic fixtures in each publisher's layout, the OpenAPI export |
| Backend database integration | `backend/tests/integration/` | PostgreSQL (`VECTORA_TEST_DATABASE_URL`, `VECTORA_DEMO_DATABASE_URL`) | 21 | idempotent replay, superseding, versioning, quarantine, terminated history, schema constraints, failed captures, crash rollback, schema objects, hostile inputs, least-privilege role, migration round trip, the CLI end to end (`demo-seed` twice, `status`, `analyze`, `openapi`) |
| Backend API contract | `backend/tests/contract/` | PostgreSQL | 37 | every endpoint's shape, envelope, headers, request ids, pagination, nation labelling, statistics, 409 gate, rate limit, forecast gating, admin gating, exports and manifests, static hosting, strict OpenAPI snapshot equality |
| Frontend unit (Vitest) | `frontend/src/**/*.test.{ts,tsx}` | nothing | 58 | URL serialisation, error envelope handling, formatting, contrast of every text/background pair in the stylesheets (WCAG AA), brand components (paths, ratios, landmarks), error/loading/empty states, table sorting |
| End-to-end (Playwright) | `frontend/e2e/` | a demo-seeded API and the production build | 117 passed (1 mobile-only test skipped on desktop) | `accessibility.spec.ts`: axe-core WCAG 2.2 A/AA on 13 routes at 1280 px and 390 px, landmarks, skip link, image names; `brand.spec.ts`: the three approved assets; `app.spec.ts`: behaviour on every page |
| Live (opt-in) | markers `live` | `VECTORA_LIVE_TESTS=1` and network | 0 in CI | reserved for publisher checks; never part of CI |

The backend total is **106 tests** (48 + 21 + 37).

## How to run

```bash
# everything
make test                    # backend (unit + integration + contract) + frontend unit
make test-e2e                # build, demo-seed the demo database, API on :8000, Playwright

# backend only (database URLs from backend/.env; without them database tests skip)
cd backend && set -a && . ./.env && set +a && .venv/bin/pytest
.venv/bin/pytest --cov=app/vectora --cov-report=term-missing

# frontend only
cd frontend && npm test && npm run lint && npm run typecheck && npm run build
E2E_NO_WEBSERVER=1 E2E_BASE_URL=http://127.0.0.1:8000 npx playwright test

# against the preview instead of the deployed mode (npm run preview does the same: the IPv4
# loopback is bound explicitly because the Playwright configuration polls 127.0.0.1)
npx vite preview --host 127.0.0.1 --port 4173 &   # proxied to the API
E2E_NO_WEBSERVER=1 E2E_PORT=4173 npx playwright test
```

Four database URLs matter: `VECTORA_DATABASE_URL` (the application's own database; the readiness
contract test requires it to be reachable), `VECTORA_TEST_DATABASE_URL` (owner; the pytest
database, which must start empty), `VECTORA_TEST_RUNTIME_DATABASE_URL` (least-privilege role on
the same database) and `VECTORA_DEMO_DATABASE_URL` (a second, migrated database for the CLI test
and the end-to-end suite). Integration tests skip when their URL is absent; CI provides all
four.

## Evidence recorded for the publication (2026-12-31; re-run after the account and wording corrections)

| File | Content |
| --- | --- |
| `pytest-coverage.txt` | 106 tests, line coverage of `app/vectora` 93% |
| `playwright-e2e-log.txt` | 117 passed against `vite preview` |
| `playwright-e2e-deployed-build-log.txt` | 117 passed against the deployed build (API serving `frontend/dist`, CSP enforced), no console errors, no 5xx in the server log |
| `pip-audit.txt` | no known vulnerabilities in either lockfile (and the Starlette advisories that were closed) |
| `npm-audit.txt` | 0 vulnerabilities |

Secret scanning: gitleaks 8.30.1 over the complete history and the working tree found no leaks; the
CI job `secrets` repeats it on every push.

GitHub Actions ran the workflow on GitHub for the first time on the initial push. The first runs
failed in four places that only a fresh checkout shows: the git-ignored generated API types were
missing in the lint step (`45f6ddb`), a disabled pip cache broke `actions/setup-python` (same
commit), the application package was not on the import path (`21fdc7c`) and the readiness test had
no reachable application database (`ccd45d0`). Run 52936724481 on `ccd45d0` was green in all four
jobs: backend 106 passed in 41.8 s with 93% coverage and both lockfiles audited clean; frontend
lint, format, types, 58 unit tests, audit and build; 117 Playwright tests passed against the
deployed build (1 mobile-only test skipped on the desktop project) with no console errors, failed
requests or 4xx/5xx responses; gitleaks clean over the full history.

## What the end-to-end suite checks

- **Accessibility (13 routes × desktop and mobile)**: zero axe-core violations for
  `wcag2a, wcag2aa, wcag21a, wcag21aa, wcag22aa`; one `main`, one `banner`, one `contentinfo`,
  one `Primary` navigation, a single `h1` inside `main`; Tab reaches the skip link and
  activating it focuses `main`; every image has an accessible name or is decorative.
- **Brand**: the three originals served as PNG; favicon set; wordmark in header and footer on a
  milk surface at 3 : 1; banner in the hero at 1600 × 533, `object-fit: contain`; About page
  shows hashes and "Loaded: … (w × h)".
- **Behaviour**: headline counts and coverage statement, ranking chart with data table and area
  link to trends, multi-area trends with a preserved gap, ranked table with status badges and
  CSV links, association statistics with the non-causal warning, forecast decisions with fold
  table and gated language, coverage grid with text alternatives, synthetic World Bank
  separation notice, data catalogue tabs (sources, runs, snapshots, findings, analyses), methods
  and exports pages, an API error surfacing code and request id, 404 page, mobile menu,
  status written in data tables (never colour alone).

## Defects the tests found and fixed

- Recharts 3 wrote `aria-label` onto SVG `<line>` elements (prohibited ARIA) and added a
  `role="application"` tab stop inside each chart figure.
- API errors displayed as a generic `HTTP_ERROR`: the client did not unwrap the backend envelope.
- Keyboard focus was moved on first page load, so Tab skipped the skip link.
- The ghost button on the navy hero used navy text (contrast below AA on a gradient).
- Scrollable tables were not keyboard-scrollable when they overflowed.
- Every batch run inserted another set of identical `analysis_run` rows (unbounded growth).
- The World Bank pagination guard only fired for non-first pages.
- 10 known Starlette advisories in the pinned FastAPI stack (closed by upgrading).

## Honest limits

- Coverage is line coverage of `app/vectora`; frontend coverage is not measured numerically
  (the e2e suite exercises every page).
- The Playwright browsers run from their downloaded builds; operating-system dependencies were
  not installed in the development environment (the browser launches without them).
- The live tests are not run in CI; publisher APIs are exercised only by the recorded ingestion
  runs and the adapter fixtures reproduce their documented layouts, not every quirk.
