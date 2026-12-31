# Changelog

All notable changes to VECTORA are recorded here. The format follows Keep a Changelog and the
versioning is semantic; while the project is below 1.0.0, minor versions carry breaking changes.

## [0.1.0] - 2026-12-31

First public release candidate. Research and portfolio use only; not clinical advice.

### Added
- England analytical depth: OHID Fingertips Public Health Outcomes Framework panel (13
  indicators, upper-tier local authorities) with confidence intervals, suppression, provisional
  and proxy flags preserved; ONS mid-year population as demographic context.
- Four-nation coverage that is source aware: NHS Scotland council-area series and StatsWales
  local-authority population; Northern Ireland recorded as a register-only gap.
- World Bank comparator panel kept separate from UK local series (comparability gate).
- Reproducible ingestion: immutable raw snapshots with sha256, versioned indicator definitions,
  quarantine, data-quality findings, coverage statistics and superseding of changed captures.
- Analytics with provenance: descriptive statistics (type 7 quartiles), ranked comparisons,
  trends with gaps preserved, exploratory associations behind a comparability gate, strictly
  gated one-year-ahead forecast evaluation with a naive baseline.
- FastAPI service (OpenAPI 3.1, stable error envelope, request ids, rate limits, security
  headers, CSV exports with manifests, optional hosting of the built frontend) and CLI
  (`migrate`, `ingest`, `demo-seed`, `analyze`, `status`, `openapi`, `manifest`).
- React 19 + TypeScript single-page application (Vite) with the three approved brand assets,
  WCAG 2.2 AA verified with axe-core on every route at desktop and mobile widths.
- Synthetic demonstration adapters (`demo-seed`) that run through the real pipeline.
- Container image, compose stack, GitHub Actions workflow, documentation set, release manifest.

### Changed
- Repository location: the GitHub account `imiwakjumbo` (confirmed by the owner; supersedes the
  account named in earlier drafts). The publication script defaults, the adapters' user agent and
  the documentation follow; `scripts/publish.sh` now also refuses to push over unrelated history.
  Published as a public repository at https://github.com/imiwakjumbo/vectora-health-analytics.
- Public-facing text describes the application as "UK public-health analytics" (README, API
  description and OpenAPI schema, package metadata, footer, About page).
- Release manifest regenerated from the ingestion run of 2026-12-31, which reproduced the run of
  2026-12-30 with identical row counts and content hashes.

### Fixed during this release
- API errors displayed as a generic code: the frontend client now unwraps the error envelope.
- Keyboard focus moved on first page load, hiding the skip link from the Tab order.
- Recharts wrote prohibited ARIA attributes onto SVG line elements and added an application
  role tab stop inside chart figures.
- Scrollable tables were not keyboard-scrollable when they overflowed.
- Identical analysis runs accumulated on every batch run.
- World Bank pagination guard only fired for non-first pages.
- 10 known Starlette advisories in the pinned FastAPI stack (upgraded to FastAPI 0.170.7 and
  Starlette 1.11.2).
- Continuous integration, found by the first runs on GitHub: generated API types are produced
  before lint and type-check, pip's cache is no longer disabled for `actions/setup-python`, the
  application package is on the import path of the backend jobs, the readiness test receives the
  runtime database URL, and the documented local setup installs the package itself. The workflow
  ran green in all four jobs on `ccd45d0` (run 52936724481).
- Publication script sent a bare array to the topics endpoint (rejected with 422).

### Known limitations
- Northern Ireland: no integrated health source (no documented programmatic source).
- Wales: population context only; no Welsh health-outcome series yet.
- The container image and the compose stack were not built or run (no container runtime in the
  delivery environment); the GitHub Actions workflow ran green on GitHub.
- Forecast view shows baseline/backtest evidence in tables; there is no observed-vs-predicted chart.
