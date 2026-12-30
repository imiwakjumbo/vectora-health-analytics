# Database

PostgreSQL 16 (any 15+ works). Schema owned by SQLAlchemy models (`backend/app/vectora/db/models.py`)
and created exclusively through Alembic migrations; tables are never created by the application
at run time.

## Schema (14 application tables + `alembic_version`)

| Table | Purpose | Key rules |
| --- | --- | --- |
| `source` | Registered publisher: licence, attribution, URLs, notes | `source_id` primary key |
| `nation` | The four UK nations and the UK | GSS code primary key |
| `geography` | Nations, upper-tier local authorities, districts, countries; `valid_from`/`valid_to` | indexed on type + nation; terminated codes keep their history |
| `geo_hierarchy` | Parent/child links per boundary vintage | |
| `indicator_version` | Versioned indicator definition (unit, value type, period range, definition, notes) | unique `(source_code, source_indicator_code, version)` |
| `source_snapshot` | One immutable raw capture: bytes sha256, request URL, retrieved at, HTTP status, content type, adapter version | unique `(source_id, raw_sha256, page_count)`; the same bytes never stored twice |
| `ingestion_run` | One row per run: status (`running`, `succeeded`, `partial`, `failed`), counts, content hash, raw hashes, quarantine reasons, error message | |
| `observation` | One value per indicator × snapshot × area × sex × age × category × period | unique `(snapshot_id, indicator_id, geo_code, sex, age_group, category_type, category, period_start_year, period_range_years)`; see constraints |
| `data_quality_finding` | Finding attached to a run: check code, severity, affected count, detail | |
| `coverage_stat` | Coverage per indicator × geography type × nation × period range | unique key |
| `analysis_run` | Persisted analytical result with provenance and result hash | GIN index on indicator ids |
| `forecast_run` | One forecast evaluation per series and code version | unique `(indicator_id, geo_code, series_key, code_version)`; decision constrained |
| `export_manifest` | Reproducibility record of each CSV export (query, rows, content hash) | |
| `app_metadata` | Schema-level metadata | |

Enumerations are real PostgreSQL types created explicitly by migration `0001`
(`geo_type`, `run_status`, `observation_status`, `severity`), so no `CREATE TYPE ... IF NOT EXISTS`
race or autocommit issue exists in Alembic's transaction.

### Constraints that enforce meaning

- `ck_obs_value_status`: a row is `observed` if and only if `value` is not null. Suppressed,
  missing and not-published rows cannot carry a value; an observed row cannot lack one.
- `ck_obs_ci95`, `ck_obs_ci998`: confidence limits are ordered when present.
- `ck_obs_count_nonneg`, `ck_obs_denominator_pos`: counts are non-negative, denominators positive.
- `ck_obs_period_order`, `ck_obs_range`: periods are ordered and at least one year long.
- `ck_snapshot_status`: retrieval status in `ok`, `partial`, `failed`.
- `ck_forecast_decision`: decision in `promoted`, `rejected`, `ineligible`.

## Roles and privileges

| Role | Used for | Privileges |
| --- | --- | --- |
| `vectora_owner` (owner of the schema objects) | `vectora migrate`, setup | DDL (through Alembic) |
| `vectora_app` (runtime) | API and CLI at run time (`VECTORA_DATABASE_URL`) | `SELECT, INSERT, UPDATE, DELETE` on the application tables, `USAGE` on schema and sequences; **no DDL** |

Migration `0002` grants the runtime role (name from `VECTORA_RUNTIME_ROLE`, default `vectora_app`)
and is skipped when the role does not exist, which keeps ephemeral CI databases simple. The test
suite asserts that the runtime role cannot create tables or alter them
(`test_runtime_role_is_least_privilege`).

## Migrations

```bash
cd backend
VECTORA_MIGRATION_DATABASE_URL=postgresql+psycopg://vectora_owner:<password>@host:5432/vectora \
  python -m vectora.cli migrate             # upgrade head
  python -m vectora.cli migrate --downgrade # one step back (--downgrade base: all)
```

| Revision | Change |
| --- | --- |
| `0001` | Enumerations and all application tables with their constraints and indexes |
| `0002` | Least-privilege grants to the runtime role |

The migration round trip (upgrade, downgrade to base, upgrade) is exercised by a test that
refuses to run on a database whose name does not contain `test`.

## Provenance model

- `observation.snapshot_id → source_snapshot`: every value traces to the exact bytes it was
  parsed from; `source_snapshot.raw_sha256` is the identity of those bytes.
- `observation.indicator_version` → `indicator_version`: a value always belongs to one
  definition version.
- `analysis_run.snapshot_refs_json`: the snapshots an analytical result was computed from;
  `result_sha256` allows detecting a changed result; identical re-runs supersede their earlier
  record instead of accumulating, so only a changed result (data, method or code) adds a row.
- `forecast_run`: eligibility, backtest folds, metrics, decision, leakage checks and the
  code version that produced them; one row per series and code version.
- `export_manifest`: the exact query, row count and content hash of every CSV export.

## Connection behaviour

- One engine per database URL, created lazily; pool size 5 with overflow 5, `pool_pre_ping`.
- Every connection sets `statement_timeout` (default 15 s) so a bounded query stays bounded.
- Queries cap the number of observation rows (50,000) and page sizes (500); the integration tests
  include hostile inputs to prove values are only ever bound as parameters.

## Local PostgreSQL without root

The development environment for this work used the pip package `pgserver` (PostgreSQL 16 binaries
run as an unprivileged user), which needs no system service; see `docs/adr/0002-local-postgres.md`.
For ordinary setups use any PostgreSQL 16 instance, the Docker compose stack or a managed service.
