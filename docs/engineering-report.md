# VECTORA - Engineering Report

**Project**: VECTORA, UK public-health analytics application
**Scope**: phases B01 to B07 of the VECTORA production specification
**Repository**: `/home/z/projects/Software-Engineering-Profile/vectora-health-analytics` (local `main`,
18 commits including this report, 2026-12-31); public location `imiwakjumbo/vectora-health-analytics`
(GitHub account confirmed by the owner on 2026-12-31)
**Licence**: code MIT; data under OGL v3 and CC BY 4.0

Research and portfolio use only. Not clinical advice; correlation is not causation.

---

## 1. Outcome in one view

| Area | Status | Evidence |
| --- | --- | --- |
| Backend (FastAPI, SQLAlchemy, Alembic, Pandas/NumPy/scikit-learn) | complete and verified locally | 106 tests pass; ruff, ruff format and mypy clean; line coverage of `app/vectora` 93% |
| Frontend (React 19, TypeScript, Vite) with the three approved brand assets | complete and verified locally | 58 unit tests; ESLint, Prettier and tsc clean; production build |
| Accessibility (WCAG 2.2 A/AA) | verified | axe-core on 13 routes at 1280 px and 390 px: zero violations; 117 Playwright tests pass against the deployed build |
| Data integration (P0 England, P1 Wales and Scotland, P2 World Bank) | executed against the live sources on 2026-12-30 and repeated on 2026-12-31 with identical row counts and content hashes | 173,000 observations; two runs `partial` with every rejected row counted and recorded |
| Dependency and secret hygiene | clean | pip-audit: no known vulnerabilities in either lockfile; npm audit: 0; gitleaks over the full history (18 commits): no leaks (one reviewed allowlist entry) |
| Source backup with Git history | created and verified | `VECTORA_Complete_Source_With_Git_History.zip` (every tracked file plus the complete `.git` directory); extracted, `git fsck` clean, 18 commits, unit tests run from the extracted copy |
| CI workflow, container image, compose stack | authored and locally rehearsed | every workflow command executed locally; the workflow and the image have **not** run on GitHub / Docker infrastructure |
| GitHub publication | **not done: no credential available in the environment** | see section 5 |

Nothing in this report is claimed beyond what was executed in the delivery environment. Items
not executed are named as such.

---

## 2. What was built

**P0 England analytical depth.** Thirteen OHID Fingertips Public Health Outcomes Framework
indicators over the 153 current upper-tier local authorities (life expectancy, healthy life
expectancy, infant, preventable, cardiovascular and suicide mortality, alcohol admissions,
physical activity, smoking, air-pollution mortality, fuel poverty, employment, breast screening),
with confidence intervals, suppression, provisional and proxy flags preserved exactly as the
source publishes them; ONS mid-year population as demographic context; GSS code registers with
terminated codes kept and linked to their official successors; coverage and missingness
statistics; immutable raw snapshots with sha256; versioned indicator definitions; quarantine and
data-quality findings per run; CSV exports with reproducibility manifests.

**P1 four-nation coverage, source aware.** Scotland: Public Health Scotland council-area
population, alcohol-related hospital stays and cancer mortality. Wales: StatsWales
local-authority population and ONS estimates. Every series carries its source and nation; the API
publishes the fixed statement that England-only series are never presented as UK-wide, and the
interface repeats it. **Northern Ireland: register coverage only.** No verified programmatic
source exists (NISRA publishes Excel/PDF with no documented API); the gap is stated, not filled.

**P2 international context.** Four World Bank indicators for the UK and 21 comparators, served
from a separate endpoint and refused by the comparability gate whenever mixed with a UK local
series (409 `national_international_mixing`).

**Conditional forecasting.** One-year-ahead evaluation with a pre-declared rule: eligibility
(at least 12 annual observations, no gaps, one definition version, annual periods only),
expanding-window rolling-origin backtest, naive baseline against a drift candidate, promotion only
when the candidate beats the baseline on MAE both on the aggregate window and in most folds, no
prediction intervals (no validated calibration method). In the development database 7,014 series
were evaluated: 1,128 promoted (16%), 4,275 rejected (61%), 1,611 ineligible (23%). Rejected and
ineligible evaluations are published next to the promoted ones.

**Synthetic demonstration mode.** `vectora demo-seed` loads clearly labelled synthetic data
through the real pipeline; it powered CI-style end-to-end runs and every screenshot without
contacting a publisher.

---

## 3. Verification evidence (executed on 2026-12-31 after the account and wording corrections)

The sandbox that hosted the first delivery was recycled before the publication step: its
temporary PostgreSQL cluster and the stored GitHub credential were gone, while the repository,
its 16 commits, the virtual environments, `node_modules` and the raw captures (190 MB) survived.
The databases were recreated, migrated and seeded; the real-data database was rebuilt by a new
live ingestion run (section 6) and every check below was then executed again. The original 16
commits were not modified.

| Command | Result |
| --- | --- |
| `ruff check app tests`; `ruff format --check app tests` | all checks passed; 60 files already formatted |
| `mypy` (`app/vectora`) | no issues in 46 source files |
| `pytest` (unit 48, database integration 21, API contract 37) | **106 passed** (32 s); coverage table in `docs/testing/pytest-coverage.txt` |
| `python -m vectora.cli openapi` (regenerated `data/schemas/openapi.json`) | 33 paths, OpenAPI 3.1.0; the committed snapshot is the live contract |
| `python -m vectora.cli manifest` (regenerated `data/docs/release_manifest.json`) | OpenAPI digest and run timestamps updated; every data content hash equals the one recorded on 2026-12-30 |
| `pip-audit -r requirements.lock.txt --no-deps`; same for `requirements.prod.lock.txt` | no known vulnerabilities (`docs/testing/pip-audit.txt`) |
| `npm run lint`; `npm run format:check`; `npm run typecheck` | clean |
| `npm test` (Vitest) | **58 passed** |
| `npm run build` | built (`frontend/dist`) |
| `npm audit --audit-level=high` | 0 vulnerabilities (`docs/testing/npm-audit.txt`) |
| `npx playwright test` against the deployed build (API serving `frontend/dist`, demo-seeded) | **117 passed, 0 failed** (1 mobile-only test skipped on the desktop project); no 5xx in the server log; `docs/testing/playwright-e2e-deployed-build-log.txt` |
| same suite against `vite preview` proxied to the API | **117 passed, 0 failed**; `docs/testing/playwright-e2e-log.txt` |
| `node scripts/screenshots.mjs` against the deployed build | 8 evidence screenshots regenerated; no console errors, failed requests or 4xx/5xx responses |
| `gitleaks detect` over the full history and the working tree | no leaks |
| CI recipe rehearsal: ephemeral role and database, migrate, full suite in a clean environment | 106 passed (executed on 2026-12-31 before the corrections and not repeated; every local command the workflow runs was executed again, as listed above) |

Defects found by these checks and fixed before publication (first pass, 2026-12-31):

1. Recharts 3 wrote `aria-label` onto SVG `<line>` elements and added a `role="application"` tab
   stop inside chart figures (axe: prohibited ARIA usage).
2. The frontend showed every API error as `HTTP_ERROR`: the client did not unwrap the backend
   error envelope.
3. Focus was moved on first page load, so Tab never reached the skip link.
4. The ghost button on the navy hero used navy text (illegible on the gradient; axe cannot
   evaluate gradient backgrounds, so this was found by looking).
5. KPI hint text and table sub-text at 4.1:1 contrast (below AA).
6. Scrollable tables could not be scrolled by keyboard when they overflowed.
7. Every offline batch run inserted another set of identical analysis-run rows (484 had
   accumulated in a development database).
8. The World Bank pagination guard ignored a multi-page first response.
9. Ten known Starlette advisories in the pinned FastAPI stack (closed by FastAPI 0.170.7 /
   Starlette 1.11.2; the only contract change was FastAPI's own validation-error schema).
10. Five source adapters and the CLI had no automated tests (0% coverage) although their live
    ingestion had been verified; they now have parser/fetch tests against synthetic fixtures in
    each publisher's layout and an end-to-end CLI test.
11. The release manifest's sha256 digests tripped gitleaks' generic rule (false positive): keys
    renamed and one reviewed allowlist entry added.

Found in the re-verification pass (2026-12-31) and fixed:

12. `vite preview` bound itself to whichever loopback address `localhost` resolves to first,
    which is `::1` on hosts with IPv6 preferred, while the Playwright configuration polls
    `127.0.0.1`; the preview server now binds to the IPv4 loopback explicitly.

---

## 4. Brand integration evidence

The three original assets are used exactly as supplied. The PNGs in the supplied archive
(`Vectora-Full-Documents.zip`) were verified byte-identical to the committed originals (same
sha256). No replacement logo, alternative wordmark or additional branding concept was created;
derivatives are aspect-preserving LANCZOS resizes only; nothing is stretched, cropped or
recoloured.

| Asset | sha256 (prefix) | Repository paths | Frontend components | README section |
| --- | --- | --- | --- | --- |
| Square `Vectora_logo-1;1.png`, 1254 × 1254 | `098010fe1c5b0378` | `frontend/public/brand/originals/Vectora_logo-1;1.png`; derivatives `vectora-square-{32,180,192,512}.png` | `frontend/index.html` (favicon 32/192/512, Apple touch icon 180), `frontend/public/site.webmanifest`, `src/components/brand/Mark.tsx` (`Mark`, `SquareMark`), `src/pages/AboutPage.tsx` | top of page (96 × 96, ratio preserved) |
| Banner `Vectora_banner-16;9.png`, 2172 × 724, natural ratio 3:1 | `764509f53a57346` | `frontend/public/brand/originals/Vectora_banner-16;9.png`; derivative `vectora-banner-1600.png` (1600 × 533) | `src/components/brand/Hero.tsx` (landing hero, `object-fit: contain`, `width=2172 height=724`), `AboutPage.tsx` | hero image under the title |
| Transparent wordmark `transparent_background_logo_the_same_vectoratm.png`, 2172 × 724 | `0200a12e8adcb177` | `frontend/public/brand/originals/transparent_background_logo_the_same_vectoratm.png`; derivative `vectora-wordmark-900.png` (900 × 300) | `src/components/brand/Header.tsx` and `Footer.tsx` on milk surfaces only, `AboutPage.tsx` | - |

Note on the banner: its file name says 16;9 but its pixels are 2172 × 724 (3:1); the application
keeps that natural ratio rather than forcing 16:9. The transparent wordmark has midnight-navy
lettering and is placed only on light surfaces.

Automated proof (`frontend/e2e/brand.spec.ts`, desktop and mobile, against the deployed build,
re-executed in the pass recorded in section 3): originals served as `image/png` with HTTP 200;
favicon set order; wordmark at a 3:1 rendered ratio on a `246,241,234` surface in header and
footer; banner with natural size 1600 × 533 and `object-fit: contain`; About page shows the three
originals, the manifest hash prefixes (`098010fe1c5b0378`, `764509f53a57346`,
`0200a12e8adcb177`) and "Loaded: ... (w × h)" lines. All asset references resolve in the
deployed build: the screenshot run recorded no failed request. Palette: midnight navy `#03102b`,
deep navy `#0b2a4a`, milk `#f6f1ea`, white.

Screenshots (regenerated from the deployed build with the final wording, synthetic demo data; in
`docs/brand/screenshots/`): `header-wordmark-1280.png`, `hero-banner-1280.png`,
`footer-wordmark-1280.png`, `about-original-assets-1280.png`, `home-1280-full.png`,
`mobile-home-390.png`, `mobile-menu-390.png`, `about-page-1280-full.png`.
Full audit: `docs/brand/README.md`.

---

## 5. GitHub publication: exact access limitation

**Owner's decision (2026-12-31).** The GitHub account is **`imiwakjumbo`** and the repository is
`vectora-health-analytics`, public. This supersedes the account named in the earlier instruction
(`mimijumbo`, a different user, id 308700334), for which the previous credential could not act.
Every reference now follows the owner's account: `scripts/publish.sh` (default `GITHUB_OWNER`),
the source adapters' user agent, `docs/deployment.md`, `docs/traceability.md` and this report.

**What was executed in this session.**

- `https://github.com/imiwakjumbo` answers 200 and `https://github.com/imiwakjumbo/vectora-health-analytics`
  answers **404** without signing in: the account exists, the repository does not exist yet.
- **No GitHub credential exists in the environment.** There is no `GITHUB_TOKEN` / `GH_TOKEN`
  variable, no credential helper, no CLI login and no token file: the mode-600 file that held the
  first credential was stored under the home directory of the recycled sandbox and is gone.
  `PUBLISH_DRY_RUN=1 GITHUB_OWNER=imiwakjumbo scripts/publish.sh` stops at
  `GITHUB_TOKEN must be set`. Without authentication the GitHub API cannot create a repository
  and nothing can be pushed.
- Consequently **no repository was created and no commit was pushed** in this session. No GitHub
  operation is claimed. The GitHub Actions workflow has therefore not run.

**What is ready for the publication step.**

- The repository is push-ready: clean working tree on `main`, 18 meaningful commits, no secrets in
  history, no raw extracts or private documents tracked (largest tracked files are the approved
  brand PNGs).
- A complete backup with history was created from this state before any publication:
  `VECTORA_Complete_Source_With_Git_History.zip` (all tracked files plus the complete `.git`
  directory; no `backend/.env`, no virtual environment, no `node_modules`, no raw captures). It was
  extracted and verified: `git fsck --full` clean, 18 commits, HEAD equal to the source repository,
  clean status, secret scan clean, and the backend unit tests pass from the extracted copy.
- `scripts/publish.sh` was inspected and hardened before any execution: it requires the token in
  the environment and never prints, stores or embeds it (it reaches git through a one-shot
  credential helper; the remote URL is the plain `https://github.com/imiwakjumbo/vectora-health-analytics.git`);
  it refuses when the authenticated identity is not `GITHUB_OWNER`, when the tree is dirty or
  when gitleaks reports a finding; it creates the repository as public only when the API answers
  404; when the repository exists it inspects every remote ref and refuses (exit 3) if any is
  not part of this history, so an unrelated repository is never pushed over and no force-push
  exists in the script. Description and topics are set to:

  > VECTORA: UK public-health analytics. England local-authority indicators (OHID Fingertips),
  > source-aware Wales and Scotland coverage, World Bank context, coverage and missingness,
  > strictly gated forecasting. FastAPI, React, PostgreSQL.

- The workflow's external references were verified to exist: the action tags `checkout@v5`,
  `setup-python@v5`, `setup-node@v5`, `upload-artifact@v5`, `download-artifact@v5` resolve, and
  the container tag `ghcr.io/gitleaks/gitleaks:v8.30.1` has a published manifest.

**Action required from the owner.** Provide a token that authenticates as `imiwakjumbo` with the
`repo` scope (classic token) or the equivalent fine-grained permissions, made available to the
session as `GITHUB_TOKEN` or as a mode-600 file outside the repository; then
`GITHUB_OWNER=imiwakjumbo scripts/publish.sh` performs the publication and the checks that follow
it (public reachability, README images and links, commit preservation, GitHub Actions run).

The credential never appears in committed source, Git history, logs, screenshots or this report.

---

## 6. Data integration status (live runs of 2026-12-30 and 2026-12-31)

| Source | Rows loaded | Run status | Notes |
| --- | --- | --- | --- |
| OHID Fingertips (13 indicators) | 108,607 | partial | 1,113 rows quarantined as duplicate natural keys; 1,090 suppressed, 1,519 provisional and 1,756 proxy values preserved as flags; 37,560 within-area decile breakdown rows of indicator 90366 (and other indicators' breakdown rows) skipped and counted as out of P0 scope |
| ONS geography registers | 413 geographies | succeeded | 218 current upper-tier areas (England 153, Scotland 32, Wales 22, NI 11), 164 districts, 2 terminated codes with official successors |
| ONS mid-year population | 29,744 | partial | 169 rows for codes outside the register quarantined; Scotland and NI are not in this API edition (recorded limitation) |
| NHS Scotland | 21,984 | succeeded | 4 indicators, council areas; resource URLs resolved at fetch time |
| StatsWales | 10,465 | succeeded | 148,272 non-Welsh comparator rows excluded and counted; population context only |
| World Bank | 2,200 | succeeded | 4 indicators, 22 countries |

Both runs produced identical row counts and identical content hashes per source
(`data/docs/release_manifest.json`). The second run was a complete live ingestion into an empty,
freshly migrated database: an attempted `--offline` replay of the saved captures first reported
"no captured data" for most sources and quarantined everything, so that failed replay was
discarded together with the database before the live run. The forecast batch reproduced the same
7,014 evaluations with the same decisions (1,128 promoted, 4,275 rejected, 1,611 ineligible).
The headline batch persisted 197 trends and 21 comparisons and logged two warnings for
`OHID_FINGERTIPS:92443` (smoking, published as age and sex breakdowns only): no observations exist
for the all-England area key `E92000001`, so that one headline trend is skipped rather than
invented.

A `partial` status means some rows were quarantined; nothing was silently loaded or dropped and
every run records its counts, content hash and raw-capture hashes (`vectora status`,
`GET /api/v1/sources/{id}/runs`, `data/docs/release_manifest.json`). Raw extracts (190 MB) stay
outside git; they are reproducible through the recorded adapters and are not published without
clearance (gate D3).

Coverage statement returned by the API: England 153 areas (OHID Fingertips, ONS), Wales 22
(ONS, StatsWales), Scotland 32 council areas (NHS Scotland), Northern Ireland 11 areas, no
series.

---

## 7. Specification discrepancy and authority applied

The production specification ordered reading pages 105-107 (the amendment on scope priority and
the public repository) first, then the full specification, applying later authoritative decisions
over earlier drafts. In the materials available to this delivery, the requirements document
`Stage_A_Complete_Master_Dossier_v1.0.pdf` has 104 pages; pages 105-107 are not present in the
archive or the PDF. The specification itself states the amendment (public repository; England
analytical depth first, then source-aware UK-nation coverage, then international benchmarks) and
makes A08 v1.1 authoritative; the work followed that scope order and A08's rule set, and the
requirement and test identifiers used for traceability (REQ-01..12, T-001..014, A04-AT01..07,
P01..08, UX-01..09) were taken verbatim from the Stage A document. The discrepancy is recorded in
`docs/adr/0010-scope-authority-and-publication.md`; if the v1.1 pages contain anything that
conflicts with what was built, the owner should point to it.

---

## 8. Decisions on tools (no stack replacement; additions recorded)

The mandated stack was kept: FastAPI/Pydantic, SQLAlchemy + PostgreSQL 16 + Alembic,
Pandas/NumPy/scikit-learn, pytest; TypeScript/React with Vitest and Playwright; ESLint, Prettier,
OpenAPI documentation; CI workflow; reproducible lockfiles. Additions and pins, each with an ADR
under `docs/adr/`:

- `uv` to create environments and compile two pip-compatible lockfiles (full and production-only).
- `pgserver` (PostgreSQL binaries as a pip package) for unprivileged local development only.
- FastAPI 0.170.7 / Starlette 1.11.2 (security upgrade); `opentelemetry-api` arrives as a FastAPI
  dependency; `httpx2` added to the dev extra because Starlette's test client deprecates `httpx`.
- Vite 8 + React Router 7 static single-page application (ADR 0003).
- ESLint 9 pinned because `eslint-plugin-jsx-a11y` does not yet support ESLint 10 (ADR 0004).
- `openapi-typescript` generates the frontend types from the committed schema (ADR 0005).
- Recharts for charts with its built-in accessibility layer disabled in favour of per-chart text
  summaries and data tables (ADR 0006).
- Optional hosting of the built frontend from the API process (ADR 0007) and synthetic demo
  adapters (ADR 0008); identical analysis runs supersede their earlier records (ADR 0009).

---

## 9. Traceability summary

Full matrix in `docs/traceability.md`.

| Set | Met | Partial | Open |
| --- | --- | --- | --- |
| REQ-01..12 | 10 | 1 (REQ-11: CI authored and rehearsed locally, not yet run by GitHub) | 1 (REQ-12: public launch needs the owner's approval and the publication step) |
| T-001..14 | 11 | 3 (T-010: source and snapshot version are beside each chart, not inside it; T-011: 200%/400% text zoom not automated; T-012: migration rollback tested, deployment rollback not drilled) | 0 |
| A04-AT01..07 | 7 | 0 | 0 |
| P01..08 | 8 | 0 | 0 |
| UX-01..09 | 6 | 3 (UX-01 as T-010; UX-05 as T-011; UX-06: forecast evidence is in tables, there is no observed-vs-predicted chart) | 0 |

---

## 10. Known limitations, stated plainly

- **Not executed**: the GitHub Actions workflow (the repository has not been pushed; the workflow
  first runs on the initial push); the Docker image build and `docker compose up` (no container
  runtime in the delivery environment; the compose file parses and the scripts pass syntax
  checks); a formal or automated `security-review` pass (the tool could not run in this session;
  a manual review of the request path, static serving, authentication, outbound requests, secret
  handling and injection points was done and is documented in `docs/security.md`).
- **Scope**: Northern Ireland has no integrated health source; Wales has population context only
  (no Welsh health-outcome series yet); the ONS population edition excludes Scotland and NI;
  two ingestion runs are `partial` by design of the quarantine rules.
- **Forecasting**: 61% of real series were rejected and 23% never eligible; promoted forecasts are
  statistical extrapolations without prediction intervals, not official projections.
- **Frontend**: text resizing at 200%/400% zoom and a forecast chart are not implemented; the
  Playwright browsers ran without the operating-system dependency packages (the browser launches
  without them on this host; CI installs them).
- **Operations**: the rate limiter is per process; no penetration test, base-image digest pinning
  or key-rotation procedure exists; these are recommended before any production use beyond the
  portfolio scope.
- **Requirements document**: pages 105-107 of the amendment were not available in the supplied
  archive (section 7).
- **Container checks**: untested in every delivery environment so far (no runtime available).

---

## 11. Reproducing the verification

```bash
cd vectora-health-analytics
cp backend/.env.example backend/.env            # point the database URLs at your PostgreSQL 16
python -m vectora.cli migrate && python -m vectora.cli demo-seed   # demo database: demo-seed only
make lint && make test                          # ruff, mypy, ESLint, Prettier; 106 + 58 tests
make test-e2e                                   # build, demo-seed the demo database, 117 Playwright tests
python -m vectora.cli manifest data/docs/release_manifest.json   # release manifest
GITHUB_OWNER=imiwakjumbo scripts/publish.sh     # publication; needs GITHUB_TOKEN in the environment
```

Evidence files: `docs/testing/` (coverage table, both Playwright logs, audit outputs),
`docs/brand/screenshots/`, `data/docs/release_manifest.json`.
