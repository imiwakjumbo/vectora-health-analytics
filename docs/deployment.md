# Deployment

VECTORA runs as one process: FastAPI serves `/api/v1/*` and, when `VECTORA_FRONTEND_DIST` points
to a directory containing `index.html`, the built frontend as well. Any static host can serve the
same build instead (the application talks to the API only through the same-origin `/api`
prefix, or through a proxy).

## Option A: Docker Compose (single host)

```bash
cp .env.example .env            # set VECTORA_DB_SUPERUSER_PASSWORD, _OWNER_PASSWORD, _APP_PASSWORD
docker compose --env-file .env -f infrastructure/docker-compose.yml up --build --profile demo
```

Services (`infrastructure/docker-compose.yml`):

| Service | Purpose |
| --- | --- |
| `db` | PostgreSQL 16; the init script `infrastructure/postgres/init/01-vectora-roles.sh` creates the owner and app roles and the `vectora` database from the environment-supplied passwords |
| `migrate` | one-off Alembic upgrade to head, run as the owner role |
| `seed` (profile `demo`) | loads the SYNTHETIC demonstration data through the real pipeline |
| `ingest` (profile `ingest`) | one ingestion pass over the real public sources |
| `app` | the image; publishes `${VECTORA_PORT:-8000}`; waits for `migrate` (and the optional one-offs) to complete |

Logs are JSON lines (`VECTORA_LOG_JSON=true`). The image runs as an unprivileged user and has a
health check on `/api/v1/health`.

### Running a command in the image

```bash
docker compose --env-file .env -f infrastructure/docker-compose.yml run --rm migrate analyze
docker compose ... run --rm app demo-seed            # synthetic data; use `ingest` for real sources
```

`entrypoint.sh` treats the first argument as a command (`serve` is the default); anything else is
executed as given.

## Option B: split hosting

- Build: `cd frontend && npm ci && npm run build` (produces `frontend/dist`, a static SPA).
- Serve `frontend/dist` from any static host. Unknown client-side routes must return
  `index.html` (`/explore`, `/compare`, …); requests under `/api` must be proxied to the API.
- Cache: `/assets/*` are content-hashed (cache for a year, immutable); `index.html` must be
  revalidated (`Cache-Control: no-cache`).
- Headers: `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'
  'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none';
  frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, plus `X-Content-Type-Options: nosniff`.
- The dev server (`npm run dev`) proxies `/api` to `http://127.0.0.1:8000` (`VITE_API_PROXY` to
  change it).

## Environment variables (application)

| Variable | Required | Purpose |
| --- | --- | --- |
| `VECTORA_DATABASE_URL` | yes | runtime database (DML role) |
| `VECTORA_MIGRATION_DATABASE_URL` | for `migrate` | owner role (DDL) |
| `VECTORA_RAW_DATA_DIR` | for ingestion | directory for immutable raw captures (not in the image; mount a volume) |
| `VECTORA_EXPORT_DIR` | for exports | CSV export manifests directory |
| `VECTORA_FRONTEND_DIST` | optional | directory of the built frontend; when set with an `index.html`, the API serves it |
| `VECTORA_ENVIRONMENT` | no | `development`, `staging`, `production` (shown by `/api/v1/health`) |
| `VECTORA_LOG_LEVEL`, `VECTORA_LOG_JSON` | no | logging |
| `VECTORA_ADMIN_TOKEN` | no | enables the administrative endpoints when set (≥ 16 characters) |
| `VECTORA_CORS_ALLOWED_ORIGINS` | no | comma-separated browser origins allowed to call the API cross-origin |
| `VECTORA_ALLOWED_HOSTS` | no | outbound host allow-list for the adapters |
| `VECTORA_RUNTIME_ROLE` | during `migrate` | role that receives DML grants (default `vectora_app`) |
| `TRUST_PROXY`, `FORWARDED_ALLOW_IPS` | container | honour `X-Forwarded-*` behind a reverse proxy |

Never put real values in the repository: `.env` files are git-ignored; the `*.example` files
document every variable with placeholders. Rotate the database passwords and the admin token
through the environment only.

## Health and operations

- `GET /api/v1/health` (liveness) and `GET /api/v1/health/ready` (database reachability and data
  presence); the container health check uses the former.
- `python -m vectora.cli status` summarises sources, observation counts and last runs.
- Ingestion schedule (not included in the repository): run `ingest` then `analyze` periodically
  (for example nightly) through your scheduler; every run is recorded with its outcome.
- Backups: standard PostgreSQL tooling; raw captures under `VECTORA_RAW_DATA_DIR` are the
  evidence trail and should be backed up with the same care as the database.

## Status of this deployment configuration

Verified: the single-process serving mode was exercised end to end (the Playwright suite against
the API serving `frontend/dist`, no console errors or CSP refusals); the compose file parses and
both shell scripts pass syntax checks; every command the CI workflow runs was executed locally.
Not verified here: the Docker image build and `docker compose up` (no container runtime was
available in the development environment), and the GitHub Actions workflow itself, which first
runs on the initial push.

## Publishing to GitHub

The public repository is `imiwakjumbo/vectora-health-analytics` (default branch `main`).
`scripts/publish.sh` creates it when it does not exist and pushes `main` with a token that
authenticates as that owner (`GITHUB_OWNER` defaults to `imiwakjumbo`); it never force-pushes
and refuses when the remote holds history that is not part of this repository:

```bash
GITHUB_TOKEN=<token with repo scope for the owner> scripts/publish.sh            # creates (if missing) and pushes
PUBLISH_DRY_RUN=1 GITHUB_TOKEN=<token> scripts/publish.sh                         # checks identity and existence only
```

It refuses to run when the token does not authenticate as the intended owner, when the working
tree is dirty or when gitleaks reports a finding. The token is read from the environment only and
is never printed, stored in the repository or embedded in the remote URL. The repository
description and topics are set by the script; the push triggers the CI workflow
(`.github/workflows/ci.yml`).

The publication was performed this way on 2026-12-31: the repository was created as public and
the complete history pushed. The first CI run failed in four places (see
`docs/traceability.md`, REQ-11); after three focused commits the workflow ran green on GitHub
(run 52936724481, commit `ccd45d0`). The container image defined in this directory has not been
built (no container runtime was available in the delivery environment).
