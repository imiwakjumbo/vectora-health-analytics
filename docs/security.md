# Security posture

VECTORA is a read-only public analytics service for research and portfolio use. The posture
below is threat-informed for that scope: it is not a penetration-test report and no formal
security review has been performed. An automated `security-review` pass could not be run in
the delivery environment (the tool requires a repository-root session that was not available),
so the code was reviewed manually against the items below; most of them are enforced by tests.

## What is protected

| Asset | Measure | Evidence |
| --- | --- | --- |
| GitHub credential | never read by code; CI uses GitHub's short-lived token; local credentials live only in git-ignored `.env` files | gitleaks over the full history: no leaks; `.gitignore` excludes `.env*` (`.env.example` excepted) |
| Database credentials | environment only (`VECTORA_*`); no connection string appears in source, logs or the OpenAPI document | contract test asserts no `postgresql+psycopg`/`password`/`ghp_`/`Bearer` string in the schema; local example files carry placeholders only |
| Admin endpoints | disabled unless `VECTORA_ADMIN_TOKEN` (≥ 16 characters, no placeholders) is set; compared in constant time (`hmac.compare_digest`) | `test_security.py`, contract tests (403 → 401 → ok) |
| Runtime database role | DML only; no DDL | migration `0002`, integration test |
| Outbound requests | host allow-list (`VECTORA_ALLOWED_HOSTS`) enforced before every fetch (SSRF and typo defence); one User-Agent string; bounded timeouts | `test_security.py` |
| Offline replay | fails closed when a capture is missing instead of falling through to the network | integration test |

## HTTP surface

- **Headers on every response** (including errors raised in middleware): `Content-Security-Policy`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`,
  `X-Robots-Tag: noindex`, a deliberate `Cache-Control`.
  - API JSON: `default-src 'none'; frame-ancestors 'none'; base-uri 'none'`.
  - Interactive docs (`/api/v1/docs`): scripts and styles from jsDelivr only.
  - Deployed application shell: `default-src 'self'; script-src 'self'; style-src 'self'
    'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src
    'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'` (the build has no inline
    script; inline style attributes are used by the chart library).
- **Request ids**: `X-Request-ID` echoed or generated, logged and returned; never trusted for
  authorisation.
- **Input validation**: path and query parameters validated against shared patterns
  (`validation.py`); control characters in query values refused (422); URLs over 2,000
  characters refused (414); page sizes and periods bounded; unknown geographies refused before a
  query runs (`require_known_geographies`).
- **SQL**: SQLAlchemy Core/ORM everywhere, bound parameters only, validated GSS codes; the
  hostile-input tests send injection payloads as values and check they never match or execute.
- **Resource use**: statement timeout per connection; 50,000-row cap per observation query;
  rate limit 60 requests/minute per client on analytics endpoints (429); large exports gated.
- **Errors**: one envelope, no stack traces, no internals; 500 responses still carry all headers.
- **CORS**: allow-list from configuration (default: the dev server origin only); GET/OPTIONS only.
- **Caching**: errors and non-GET responses `no-store`.

## Frontend

- Static React build, no third-party scripts, fonts or trackers; every asset is first-party and
  served with `nosniff` and a CSP that forbids inline scripts.
- No analytics, no cookies, no storage of personal data; selections live in the URL only.
- External links carry the licence context; nothing is fetched from third parties at run time
  except the API itself (same origin in the deployed mode).

## Supply chain

- Backend: every dependency pinned in `backend/requirements.lock.txt` (and the production-only
  `requirements.prod.lock.txt`); `pip-audit` in CI reports no known vulnerabilities (a Starlette
  advisory set was closed by upgrading FastAPI/Starlette before publication).
- Frontend: `npm ci` from the committed lockfile; `npm audit` 0 vulnerabilities; ESLint 9 with
  type-aware rules (an ESLint 9 pin is recorded in `docs/adr/0004-eslint-9.md`).
- Lockfiles are regenerated with `uv pip compile pyproject.toml --extra dev --no-header
  --no-annotate` (full) and without `--extra dev` (production).
- Secret scanning: gitleaks (default rules) over the full history on every push. One reviewed
  exception exists in `.gitleaks.toml`: `data/docs/release_manifest.json`, whose sha256 digests
  of committed files trigger the generic rule while being identifiers, not credentials.

## Data and privacy

- No personal data: all series are published aggregate statistics at local-authority level or
  coarser. Small numbers are already suppressed by the publishers; VECTORA preserves the
  suppression and never reconstructs withheld values.
- Raw extracts are not published; synthetic demonstration data is labelled at every layer.
- Every API response carries `X-Robots-Tag: noindex` and the HTML shell a `noindex` meta tag.

## Deployment

- Container runs as an unprivileged user; health check; no secrets in the image (environment at
  run time).
- `TRUST_PROXY=1` only when behind a reverse proxy that sets `X-Forwarded-*`; otherwise the
  proxy headers are ignored.
- Administrative endpoints remain disabled by default in the compose stack.

## Known limits

- The rate limiter is per-process (in memory); with several workers or instances the limit
  applies per worker. Put a shared limiter in front if needed.
- The statement timeout and row caps bound cost per query but not a sustained flood; a reverse
  proxy or CDN rate limit is recommended for public exposure.
- No formal penetration test, dependency pinning of container base images by digest, or
  key-rotation procedure is in place; these are recommended before any production use beyond
  the portfolio scope of this project.
