<p align="center">
  <img src="frontend/public/brand/originals/Vectora_logo-1;1.png" alt="VECTORA" width="96" height="96">
</p>

![VECTORA - Engineering Intelligence from Health Data](<frontend/public/brand/originals/Vectora_banner-16;9.png>)

**VECTORA** is a UK public-health analytics application: England local-authority indicators
with national context for Wales and Scotland, coverage and missingness made explicit, exploratory
statistics with their methods on display, and forecasts published only when they beat a naive
baseline on a chronological backtest. Research and portfolio use only. Not clinical advice;
correlation is not causation.

> **Notice.** Research and portfolio use only. VECTORA is not clinical advice, not individual risk
> and not causal inference. Missing, suppressed and not-published values are distinct from zero and
> are never imputed. England-only series are never presented as UK-wide.

## Brand assets

The three approved VECTORA assets are used unaltered (byte-identical originals under
`frontend/public/brand/originals/`, aspect-preserving LANCZOS resizes as derivatives; nothing is
cropped, recoloured, stretched or redrawn). Full audit: [`docs/brand/README.md`](docs/brand/README.md).

| Asset (original) | Repository path | Used in |
| --- | --- | --- |
| Square logo `Vectora_logo-1;1.png` (1254 × 1254) | `frontend/public/brand/originals/Vectora_logo-1;1.png` | Primary identity: favicon set (32/180/192/512), web manifest icons, About page, the top of this README |
| Banner `Vectora_banner-16;9.png` (2172 × 724; natural 3:1) | `frontend/public/brand/originals/Vectora_banner-16;9.png` | Landing hero (`frontend/src/components/brand/Hero.tsx`, `object-fit: contain`), About page, this README |
| Transparent-background wordmark (2172 × 724) | `frontend/public/brand/originals/transparent_background_logo_the_same_vectoratm.png` | Header (`Header.tsx`) and footer (`Footer.tsx`) on milk surfaces only, About page |

Integration is proven automatically: `frontend/e2e/brand.spec.ts` (paths, natural ratios, surfaces,
hashes) and `frontend/scripts/screenshots.mjs` (evidence captures, console/network error check).
Palette: midnight navy `#03102b`, deep navy `#0b2a4a`, milk `#f6f1ea`, white.

## What is inside

- **England depth (OHID Fingertips Public Health Outcomes Framework panel)**: 13 indicators over 153
  current upper-tier local authorities, with confidence intervals, suppression, provisional and
  proxy flags preserved from the source, plus ONS mid-year population as demographic context.
- **Four-nation coverage, source aware**: Wales (StatsWales local-authority population, ONS
  estimates), Scotland (Public Health Scotland council-area series). Each series is labelled with
  its source and nation; "Do not present England-only data as UK-wide" is enforced in the UI text
  and in the API's coverage statement. **Northern Ireland: register coverage only.** No verified
  programmatic source was found (NISRA publishes Excel/PDF and exposes no documented API); it is
  recorded as a gap, not filled.
- **Data engineering**: immutable raw snapshots (sha256), versioned indicator definitions,
  quarantined invalid rows, per-run data-quality findings, coverage statistics and content hashes
  so any figure traces back to the bytes it came from.
- **Analytics**: rankings with quantiles (Hyndman & Fan type 7), multi-area trends with gaps
  preserved, exploratory associations behind a comparability gate, and one-year-ahead forecast
  evaluations with a pre-declared promotion rule.
- **Serving**: FastAPI (OpenAPI 3.1, stable error envelope, request ids, rate limiting, security
  headers) and a React/TypeScript single-page application with CSV exports; WCAG 2.2 AA verified
  with axe-core on every route at desktop and mobile widths.

## Verification status (2026-12-31)

Executed and verified in this repository:

| Check | Result | Evidence |
| --- | --- | --- |
| Backend tests (unit, PostgreSQL integration, API contract, CLI) | 106 passed | `docs/testing/pytest-coverage.txt` (line coverage of `app/vectora` 93%) |
| Backend lint / format / types | ruff, mypy clean | CI |
| Frontend unit tests (Vitest) | 58 passed | CI |
| End-to-end (Playwright): axe WCAG 2.2 A/AA on 13 routes, brand assets, behaviour, desktop + mobile | 117 passed, 0 violations | `docs/testing/playwright-e2e-log.txt` |
| The same suite against the deployed build (API serving `frontend/dist`) | 117 passed, no console errors or CSP refusals | `docs/testing/playwright-e2e-deployed-build-log.txt` |
| Dependency audits | pip-audit: no known vulnerabilities; npm audit: 0 | `docs/testing/pip-audit.txt`, `docs/testing/npm-audit.txt` |
| Secret scan (gitleaks, full history) | no leaks | CI job `secrets` |
| GitHub Actions workflow (backend, frontend, deployed end-to-end, secret scan) | all four jobs green | [run 52936724481](https://github.com/imiwakjumbo/vectora-health-analytics/actions/runs/52936724481) on commit `ccd45d0` |

The workflow (`.github/workflows/ci.yml`) runs these checks on every push to `main` and on pull
requests; the run linked above is the first green run after the initial push. The container image
is defined but has not been built (no container runtime was available).

## Data sources and licences

| Source | Scope | Licence | Rows ingested (runs of 2026-12-30 and 2026-12-31, identical) |
| --- | --- | --- | --- |
| OHID Fingertips (UK Health Security Agency / Office for Health Improvement & Disparities) | England upper-tier local authorities, 13 PHOF indicators | OGL v3 | 108,607 (1,113 duplicate rows quarantined) |
| ONS Open Geography Portal | GSS code registers and Code History Database | OGL v3 | 413 geographies (no observations) |
| ONS API, mid-year population estimates | England and Wales | OGL v3 | 29,744 (169 rows for codes outside the register quarantined) |
| NHS Scotland open data (Public Health Scotland) | 32 council areas | OGL v3 | 21,984 |
| StatsWales (Welsh Government) | 22 local authorities and Wales | OGL v3 | 10,465 |
| World Bank Indicators | National comparators (separate from UK local series) | CC BY 4.0 | 2,200 |

Raw extracts are kept outside git (`data/raw/`) and are not published without clearance. Source
details, known limitations and the Northern Ireland gap: [`docs/data-sources.md`](docs/data-sources.md).

**Attribution.** Contains public sector information licensed under the Open Government Licence
v3.0 (OHID Fingertips, Office for National Statistics, NHS Scotland, StatsWales / Welsh
Government) and World Bank data licensed under CC BY 4.0 (no implied World Bank endorsement; no
World Bank logo used). No implied UK government endorsement. Boundary changes (for example
Barnsley and Sheffield, 1 April 2025) are retained with their codes and official successors.

## Getting started

```bash
git clone https://github.com/imiwakjumbo/vectora-health-analytics.git
cd vectora-health-analytics
```

### With Docker (production-like)

```bash
cp .env.example .env            # set the three database passwords
docker compose --env-file .env -f infrastructure/docker-compose.yml up --build --profile demo
# application, API and docs: http://localhost:8000  (API docs at /api/v1/docs)
```

`--profile demo` loads clearly labelled SYNTHETIC data through the real pipeline so every page has
content without contacting any publisher. `--profile ingest` instead runs one ingestion pass over
the real public sources (takes several minutes and stores ~190 MB of raw snapshots).

### Local development

Requirements: Python 3.12, Node.js 22+, PostgreSQL 16 (any instance; see
[`docs/deployment.md`](docs/deployment.md) for roles and a no-root option).

```bash
# backend
cd backend
python -m venv .venv && . .venv/bin/activate     # or: uv venv
pip install -r requirements.lock.txt
pip install --no-deps -e .                       # the application package itself (editable)
cp .env.example .env                             # point the URLs at your database
python -m vectora.cli migrate                    # Alembic migrations (owner role)
python -m vectora.cli demo-seed                  # synthetic data; use `ingest` for real sources
uvicorn vectora.api.app:create_app --factory --reload --port 8000

# frontend (second terminal)
cd frontend
npm ci
npm run dev                                      # http://localhost:5173 (API proxied to :8000)
```

Common commands: `make test` (all suites), `make lint`, `make build`, `make demo` (see `Makefile`).

## Documentation

| Document | Contents |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | System structure, data flow, request lifecycle |
| [`docs/data-sources.md`](docs/data-sources.md) | Sources, licences, coverage, limitations, Northern Ireland gap |
| [`docs/methods.md`](docs/methods.md) | Descriptive statistics, comparability gate, trend statistics, forecast rule |
| [`docs/api.md`](docs/api.md) | Endpoints, envelope, errors, pagination, rate limits, admin endpoints |
| [`docs/database.md`](docs/database.md) | Schema, roles, migrations, snapshots and provenance |
| [`docs/security.md`](docs/security.md) | Threat-informed posture, headers, input handling, secret handling |
| [`docs/testing.md`](docs/testing.md) | Test suites, how to run them, evidence logs, coverage |
| [`docs/deployment.md`](docs/deployment.md) | Container, compose, environment, static hosting options |
| [`docs/brand/README.md`](docs/brand/README.md) | Brand asset audit: paths, components, hashes, screenshots |
| [`docs/traceability.md`](docs/traceability.md) | Requirements to implementation to tests |
| [`docs/adr/`](docs/adr/) | Architecture decision records |
| [`CHANGELOG.md`](CHANGELOG.md) | Release history |

## Repository layout

```
backend/          FastAPI application, SQLAlchemy models, Alembic migrations, source adapters,
                  ingestion pipeline, analytics, CLI (Python 3.12)
frontend/         React 19 + TypeScript single-page application (Vite), unit and e2e tests
data/             indicator panel definition, OpenAPI schema, brand manifest; raw/ and exports/
                  are kept out of git
infrastructure/   Dockerfile, docker-compose.yml, PostgreSQL init script, entrypoint
scripts/          brand asset derivatives
docs/             documentation and evidence
.github/workflows/ci.yml
```

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Code is MIT licensed; data remain under their source
licences.

## Licence

MIT (see [`LICENSE`](LICENSE)). Third-party data are used under the licences named above.
