# Traceability

Every requirement in the Stage A requirements specification (v1.0, requirement table `REQ-01` to `REQ-12`, test
plan `T-001` to `T-014`, analytics acceptance tests `A04-AT01` to `A04-AT07`, forecasting
principles `P01` to `P08`, experience requirements `UX-01` to `UX-09`) is listed below with
where it is implemented, which test proves it, and an honest status. "Partial" and "open" items
are repeated in the engineering report.

Status key: **met** (implemented and verified by an executed test), **partial** (implemented
with a stated limitation), **open** (needs a decision or an action outside this delivery).

## Functional requirements (REQ)

| Id | Requirement (specification) | Implementation | Proof | Status |
| --- | --- | --- | --- | --- |
| REQ-01 | Each published observation links to a source, indicator definition, dimensions, snapshot | `observation.snapshot_id`, `indicator_version` foreign keys, dimension columns; snapshot references in analyses and exports | `test_schema_objects_exist`, exports contract test (`snapshot_id`, `source_raw_sha256` columns) | met |
| REQ-02 | Adapters handle pagination, retries, schema drift, raw snapshot retention and idempotent loading | `request_raw` (bounded retries, content-type checks), chunked World Bank requests, immutable `source_snapshot`, natural-key upserts | `test_pipeline_loads_and_replay_is_idempotent`, `test_adapters_parse.py` | met |
| REQ-03 | Reject duplicate keys and incompatible units; preserve missingness | quarantine of duplicate keys, comparability gate, status columns and `ck_obs_value_status` | `test_quarantine_is_recorded…`, `test_missing_is_not_zero…`, contract test (409) | met |
| REQ-04 | Tested trend, distribution, coverage and comparable geography calculations | `analytics/methods.py`, `ingestion/coverage.py` | `test_methods.py` (known answers), coverage contract test | met |
| REQ-05 | Method, n, exclusions and non-causality warning for exploratory associations | `association_result` | `test_methods.py`, contract test (`association + 409 gate`) | met |
| REQ-06 | Forecast only eligible series with chronological evaluation and naive-baseline comparison | `analytics/forecasting.py`, `services/batch.py` | `test_methods.py` (leakage, regime change), contract test (forecast gating) | met |
| REQ-07 | Typed versioned REST responses, bounded queries, structured errors and safe validation | FastAPI models, `/api/v1`, `errors.py`, `validation.py`, statement timeout and row caps | contract suite, hostile-input tests | met |
| REQ-08 | Accessible explorer, comparison, provenance and methodology views with chart/table parity | `ExplorePage`, `ComparePage`, `DataCatalogPage`, `MethodsPage`, `ChartFrame` with data tables | `e2e/accessibility.spec.ts`, `e2e/app.spec.ts` | met |
| REQ-09 | Exports include snapshot, indicator, dimensions, filters, method and code version | `services/exports.py`: columns plus a persisted manifest | exports contract test | met |
| REQ-10 | No secrets in client or repository; no public writes; least privilege; dependency scanning | admin-gated writes only, runtime role DML only, pip-audit and npm audit in CI | `test_runtime_role_is_least_privilege`, admin gating tests, gitleaks (no leaks) | met |
| REQ-11 | CI unit/integration/contract/E2E/statistical tests with preserved evidence | `.github/workflows/ci.yml`; evidence under `docs/testing/` | GitHub Actions run 52936724481 on `ccd45d0` (2026-12-31): backend 106 tests, frontend 58 unit tests, 117 end-to-end tests against the deployed build, both dependency audits and the secret scan; all four jobs green | met |
| REQ-12 | Human approval and all data rights, safety and operational gates before public launch | the owner's instruction to publish publicly (2026-12-31) and the account decision; every gate is stated in the engineering report | public repository live at `imiwakjumbo/vectora-health-analytics`; CI green on GitHub | met (the container image remains unbuilt) |

Note on REQ-11: the workflow first ran on GitHub on the initial push (18 commits) and failed in
four places that local runs could not show: the git-ignored generated API types were missing in
the lint step, a pip-cache setting broke `actions/setup-python`, the application package was not
on the import path and the readiness test lacked a reachable application database. Focused
commits (`45f6ddb`, `21fdc7c`, `ccd45d0`) fixed them; a fresh-clone rehearsal of the same recipe
passes locally (106 and 117 tests).

## Test plan (T)

| Id | Requirement (specification) | Proof | Status |
| --- | --- | --- | --- |
| T-001 | Raw source snapshot provenance/hash is reproducible | raw sha256 stored per capture and per run, equal on replay; `ReplayClient` serves stored bytes | met |
| T-002 | Duplicate or malformed observations are rejected with reasons | `duplicate_key` quarantine with counts and reasons in the run record; unknown geographies quarantined | met |
| T-003 | Incompatible units/geographies are not compared | comparability gate reasons (`period_range_mismatch`, `nation_mismatch`, `national_international_mixing`) → 409 | met |
| T-004 | Descriptive statistics match independent reference fixtures | hand-computed known answers (median, quartiles type 7, SD) in `test_methods.py` | met |
| T-005 | Missingness and reporting coverage are computed correctly | coverage contract test (matrix and counts), `test_missing_is_not_zero…` | met |
| T-006 | Chronological split excludes future observations | backtest asserts each training window ends before its test year; leakage checks recorded per run | met |
| T-007 | Forecast baseline and error metrics are correct | known-answer tests for naive, drift, MAE, RMSE, sMAPE (zero handling) | met |
| T-008 | Read-only users cannot invoke protected writes | `403` when disabled, `401` without token, `200` with token on both administrative endpoints | met |
| T-009 | SQL/XSS and invalid filter inputs are safely handled | hostile values only bound as parameters; pattern validation and control-character refusal; no raw-HTML rendering point in the frontend | met |
| T-010 | Charts and exports include source, unit, period and snapshot | exports: yes (columns and manifest). Charts: indicator, area, year coverage and unit in the summary; **source and snapshot version are shown on the indicator card and in the data catalogue, not inside each chart** | partial |
| T-011 | Keyboard, contrast, zoom and chart alternatives are reviewed | keyboard paths (skip link, menu, scroll regions, data tables), automated contrast at every text/background pair and axe-core at 1280 px and 390 px; **200%/400% text zoom not automated** | partial |
| T-012 | Rollback restores a known good version and snapshot | Alembic downgrade/upgrade round trip tested; superseded snapshots kept and replayable; **no deployment rollback drill** | partial |
| T-013 | Release manifest matches published code and dataset hashes | `vectora manifest` → `data/docs/release_manifest.json` (contract, lockfile, brand and per-source content hashes), covered by a CLI test | met (manifest must be regenerated for each release) |
| T-014 | No secrets or personal data are shipped publicly | gitleaks over the full history: no leaks; only aggregate statistics | met |

## Analytics acceptance tests (A04-AT)

| Id | Requirement (specification) | Proof | Status |
| --- | --- | --- | --- |
| A04-AT01 | Known-answer fixture reproduces mean, median, SD and quantiles to declared tolerances | `test_methods.py` | met |
| A04-AT02 | Mismatched units, definitions or dimensions block comparisons with machine-readable reasons | gate result and 409 `details.reasons` | met |
| A04-AT03 | Missing-year trend plots preserve gaps; zero denominators never produce silent infinity | gaps listed per period; relative change is `null` when the first value is zero; 65+ share only with a positive total; sMAPE `null` for zero values | met |
| A04-AT04 | Temporal backtest never trains on the evaluated year or future observations; leakage is detected | per-fold window assertions recorded in `leakage_checks` | met |
| A04-AT05 | Naive baseline and candidate receive identical chronological test windows | both forecasters are fitted on the same training window in every fold | met |
| A04-AT06 | Every estimate includes n, units, snapshot/provenance and limitations | results carry `n`, method version, provenance snapshot references, warnings; unit from the indicator metadata | met |
| A04-AT07 | Synthetic fixtures are labelled; no fabricated real values, accuracy or clinical claims | demo source, indicators and notes labelled SYNTHETIC; documentation states results as measured (for example 61% of real series rejected) | met |

## Forecasting principles (P)

| Id | Principle (specification) | Implementation |
| --- | --- | --- |
| P01 | Horizon fixed before modelling: one year | `horizon = 1`; nothing longer claimed |
| P02 | Naive baseline; drift only with adequate training support | naive (LOCF) vs drift; `min_train = 6` |
| P03 | Expanding-window rolling-origin backtests; training strictly precedes each test year | `forecasting.backtest` |
| P04 | MAE, RMSE, optional sMAPE with its zero limitations; test count and year range reported | metrics per fold and aggregate with `n` and windows |
| P05 | No leakage: anything fitted uses training folds only | naive and drift are fitted per fold; no imputation, scaling or feature selection exists |
| P06 | Intervals only with a validated, calibrated method; otherwise point forecasts with a statement | no intervals; `interval_note` says why |
| P07 | Promote only if the candidate beats the naive baseline on pre-declared evaluation and is stable | MAE on the aggregate window **and** majority of folds |
| P08 | Report exclusions and failed experiments | every evaluation persisted with its decision; rejected and ineligible counts published (KPI tiles, CSV) |

## Experience requirements (UX)

| Id | Requirement (specification) | Proof | Status |
| --- | --- | --- | --- |
| UX-01 | Each chart exposes indicator, unit, source, geography, year coverage and snapshot version | indicator, geography, year coverage and unit are in each chart summary; source and snapshot version are next to the chart on the indicator card and in the data catalogue | partial |
| UX-02 | Incompatible comparisons are prevented with explanatory messages | 409 with reasons rendered as the error state | met |
| UX-03 | Missing, stale, empty and error states have explicit labels and accessible recovery paths | loading (`role="status"`), error (`role="alert"` with code and request id, retry), empty states with guidance; "last run" shown per source | met |
| UX-04 | Keyboard navigation covers navigation, filters, export actions and chart alternatives | skip link, disclosure menu, focusable scroll regions, data tables, e2e keyboard tests | met |
| UX-05 | Contrast, focus, text resizing and responsive layouts tested against WCAG 2.2 | axe-core zero violations at 1280 px and 390 px, unit contrast tests; text resizing at 200%/400% not automated | partial |
| UX-06 | Forecast view distinguishes observed from predicted and shows baseline/backtest evidence | fold table (actual, naive, drift, errors), rule text and point forecasts; **there is no observed-vs-predicted chart** | partial |
| UX-07 | Exported charts and tables include a reproducibility manifest and methodology reference | manifests per export, Methods page link and exports page | met |
| UX-08 | Only the three approved brand roles are used; the square source file is verified before publication | brand audit and automated tests; archive assets byte-identical to the committed originals | met |
| UX-09 | Dashboard claims map to validated A02-A04 definitions and A05 API contracts | every page consumes the typed API; the Methods page states the definitions | met |

## Gates and the owner's decisions

- **REQ-12 (public launch)** requires human approval: data rights (all sources are OGL v3 or CC BY 4.0
  public statistics; no raw extract is published), safety (non-clinical statement everywhere) and
  operational readiness (CI runs green on GitHub: run 52936724481; the container image has not
  been built in this environment).
- **Publication target**: the repository is public at
  `https://github.com/imiwakjumbo/vectora-health-analytics` (created 2026-12-31 under the
  account confirmed by the owner; it supersedes the account named earlier). Every commit of the
  local history is on the remote; the publication record is in the engineering report.
