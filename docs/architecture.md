# Architecture

VECTORA is a monorepo with one deployable unit and two development surfaces:

```
publisher APIs ──► source adapters ──► raw snapshots (sha256) ──► canonical records ──► validation
                                                                                │ quarantine + findings
                                                                                ▼
                                                               PostgreSQL (versioned observations)
                                                                                │
                    ┌───────────────────────────────────────────────────┤
                    ▼                                                   ▼
        analytical services (descriptive, trends,                    CSV exports (manifested,
        comparability gate, forecast evaluation)                      content-hashed)
                    │
                    ▼
        FastAPI  /api/v1/*  (OpenAPI 3.1, stable error envelope) ──► React/TypeScript SPA
                                                                    (or any other client)
```

## Repository layout

| Path | Contents |
| --- | --- |
| `backend/app/vectora/adapters/` | one adapter per publisher (Fingertips, ONS geography, ONS population, NHS Scotland, StatsWales, World Bank) plus the synthetic demo adapters; shared `base.py` (`RawCapture`, `CanonicalRecord`, `IndicatorMeta`, `request_raw`) |
| `backend/app/vectora/ingestion/` | `snapshots.py` (immutable captures), `loader.py` (upserts, versioning, superseding), `quality.py` (validation, quarantine, findings), `coverage.py`, `pipeline.py` (`run_ingestion`) |
| `backend/app/vectora/analytics/` | pure functions: `methods.py` (descriptive statistics, trend, association, errors, naive/drift forecasts) and `forecasting.py` (eligibility, rolling-origin backtest, promotion rule) |
| `backend/app/vectora/services/` | `queries.py` (bounded reads), `analytics_service.py` (results with provenance, persistence), `exports.py`, `batch.py` (offline CLI jobs) |
| `backend/app/vectora/api/` | `app.py` (factory, middleware, headers), `routes/*` (thin handlers), `errors.py`, `validation.py`, `static.py` (optional hosting of the built frontend) |
| `backend/app/vectora/db/` | SQLAlchemy models and session/engine management |
| `backend/alembic/` | migrations (explicit PostgreSQL enums, grants) |
| `backend/app/vectora/cli.py` | `migrate`, `ingest`, `demo-seed`, `analyze`, `status`, `openapi` |
| `frontend/src/` | React application: `pages/`, `components/`, `lib/` (API hook, URL state, formatting), `brand/`, `styles/` |

## Ingestion pipeline (`vectora.ingestion.pipeline.run_ingestion`)

One run per source. Every run is recorded as an `ingestion_run` whatever its outcome:

1. **Register**: source, indicator definitions (versioned; a changed definition opens a new
   version), nations and geographies are upserted.
2. **Fetch**: `adapter.fetch(client)` returns a list of `RawCapture`s. Each capture is stored
   verbatim under `data/raw/<SOURCE>/<dataset_ref>/<timestamp>.<ext>`; its sha256 identifies it.
   A capture whose bytes were already seen reuses the existing `source_snapshot` row (the
   evidence is immutable and never duplicated). A replay mode (`ingest --offline`) serves stored
   captures and fails closed rather than touching the network.
3. **Parse**: `adapter.parse(captures)` produces `CanonicalRecord`s (one per
   indicator × geography × period × sex/age/category).
4. **Validate and load**: rows are checked (geography known, period consistent, value and
   interval ordered, status valid). Invalid rows are quarantined (counted, with reasons, never
   loaded); valid rows are upserted with a composite natural key. When a capture's content
   changes, the previous snapshot's rows are superseded (versioned, not overwritten).
5. **Report**: coverage statistics are recomputed; data-quality findings are attached to the
   run. A run that read rows but quarantined some is `partial`; a run that loaded nothing is
   `failed`. A crash anywhere in a run rolls the whole run back (the previously published state
   is untouched) and the CLI reports the failure.

## Request lifecycle (API)

`request → request id + control-character/size guard → rate limit (analytics) → validation of
path/query parameters against shared patterns → service (bounded query, statement timeout) →
serialisation → security headers → response`

- Errors are raised as `ApiError(code, message, status, details)` and rendered by central handlers
  into one envelope: `{ "error": { "code", "message", "request_id", "details" } }`. Unhandled
  exceptions become a 500 envelope without a stack trace; the request id is logged.
- `X-Request-ID` is echoed (or generated) and the same id is logged.
- Every response carries `Content-Security-Policy`, `X-Content-Type-Options`, `Referrer-Policy`,
  `X-Robots-Tag` and a deliberate `Cache-Control` policy.
- Read endpoints never write. Analyses served by the API are persisted offline by the CLI
  (`vectora analyze`), so the public API stays read-only and reproducible.

## Frontend

- Vite + React 19 + React Router 7 (no server-side rendering; a static build that any host can
  serve). `openapi-typescript` generates the API types from the committed OpenAPI schema.
- URL search parameters are the page state (shareable links for every selection). `useApi` cancels
  superseded requests and never lets a stale response overwrite a newer one.
- Charts are SVG (`Recharts`) wrapped in a figure with a text summary and a collapsible data
  table, so no information is conveyed by colour or position alone.
- The API client unwraps the backend's error envelope and shows code and request id in an alert.

## Deployment modes

1. **Single process** (container): FastAPI serves `/api/v1/*` and, when `VECTORA_FRONTEND_DIST`
   is set, the built frontend from `frontend/dist` (`api/static.py`): hashed assets immutable,
   the HTML shell never cached, client-side routes return the shell to browsers, unknown API paths
   keep the JSON 404.
2. **Split**: the API behind a reverse proxy, the static build served by any web server or CDN.
   `VITE_API_DOCS_URL` / the same-origin `/api` prefix are the only coupling.

## Cross-cutting decisions

- **Provenance first**: every observation points at the raw snapshot it was parsed from; every
  analysis records method version, parameters, inputs' snapshot references and a result hash.
- **Honest missingness**: suppressed, missing and not-published values are states, not zeros,
  and are excluded from statistics rather than imputed.
- **Gated analytics**: associations and forecasts are refused (409) outside their documented
  eligibility rather than produced with caveats.
- **Synthetic demonstration data** flows through the same pipeline and is labelled at every layer
  (source name, indicator name, every value note, UI badges).
