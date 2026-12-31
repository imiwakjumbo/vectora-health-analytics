# VECTORA - Engineering Report

**Project**: VECTORA, UK public-health analytics application
**Scope**: phases B01 to B07 of the VECTORA production specification
**Repository**: published as a public repository at
`https://github.com/imiwakjumbo/vectora-health-analytics` (GitHub account confirmed by the owner on
2026-12-31); local `main`, 23 commits including this report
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
| Dependency and secret hygiene | clean | pip-audit: no known vulnerabilities in either lockfile; npm audit: 0; gitleaks over the complete history (repeated before every push): no leaks (one reviewed allowlist entry) |
| Source backup with Git history | created and verified | `VECTORA_Complete_Source_With_Git_History.zip` (every tracked file plus the complete `.git` directory of the final commit); extracted, `git fsck` clean, HEAD and commit count equal to the source repository, secret scan clean, unit tests run from the extracted copy |
| CI workflow | **executed on GitHub: green** | run 52936724481 on `ccd45d0`: backend, frontend, deployed end-to-end and secret-scan jobs all green after three focused fixes (section 5) |
| Container image, compose stack | authored, not built | no container runtime in the delivery environment; the compose file parses and the scripts pass syntax checks |
| GitHub publication | **done** | public repository created, complete history pushed, CI green; section 5 |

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
| `gitleaks detect` over the full history and the working tree (repeated before every push) | no leaks |
| Fresh-clone rehearsal of the backend job and the end-to-end job (new virtual environment, `PYTHONPATH` instead of the editable install, throw-away role and databases) | 106 passed and 117 passed; it found the readiness defect below before the corresponding CI run did |
| GitHub Actions on GitHub-hosted runners (run 52936724481, commit `ccd45d0`) | **all four jobs green**: backend 106 passed in 41.8 s with 93% coverage and both lockfiles audited; frontend lint, format, types, 58 unit tests, audit, build; 117 Playwright tests against the deployed build, no console errors; gitleaks clean |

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

Found by the first GitHub Actions runs, which only a fresh checkout can show (all fixed in focused
commits, details in section 5):

13. The git-ignored generated API types did not exist before the type-aware lint step
    (`45f6ddb`: `lint`, `typecheck` and `dev` generate them first).
14. `PIP_NO_CACHE_DIR=1` broke the pip-cache probe of `actions/setup-python` (`45f6ddb`).
15. The application package was not on the import path of the backend jobs, and the documented
    local setup never installed it (`21fdc7c`: `PYTHONPATH` in CI, editable install documented).
16. The readiness contract test had no reachable application database in CI (`ccd45d0`: the
    test step receives the runtime role's URL).
17. The publication script sent a bare array to the topics endpoint (422, ignored) (`afd07db`).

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

## 5. GitHub publication

**Owner's decision (2026-12-31).** The GitHub account is **`imiwakjumbo`** and the repository is
`vectora-health-analytics`, public. This supersedes the account named in the earlier instruction
(`mimijumbo`, a different user, id 308700334), for which the first credential could not act.
Every reference follows the owner's account: `scripts/publish.sh` (default `GITHUB_OWNER`), the
source adapters' user agent, `docs/deployment.md`, `docs/traceability.md` and this report.

**How the access limitation was resolved.** After the sandbox recycle no credential existed in
the environment (no variable, no store, no token file), and a device login started for the owner
expired unused after fifteen minutes. The owner then provided a token in the conversation. It was
written once to a mode-600 file outside every repository, passed to the publication script through
the environment only, deleted after the last GitHub call, and never appears in committed source,
Git history, logs, screenshots or this report. Because it travelled through the conversation, the
owner should revoke it.

**What was executed (2026-12-31, UTC).**

- `GET /user` with the credential: authenticated as `imiwakjumbo` (id 375378901), scopes
  `project, repo, workflow`; `GET /repos/imiwakjumbo/vectora-health-analytics`: 404 (not existing).
- `PUBLISH_DRY_RUN=1 GITHUB_OWNER=imiwakjumbo scripts/publish.sh`: gitleaks clean over 18 commits,
  "would create public repository".
- `GITHUB_OWNER=imiwakjumbo scripts/publish.sh` at 08:52: created the **public** repository (the
  script creates it only when the API answers 404), inspected the remote (empty) and pushed the
  complete history: `main -> main`, 18 commits.
- Later pushes of the CI fixes went through the same script: each one re-scanned the history,
  inspected both remote refs, found them contained in the local history and pushed a fast-forward
  only. No force-push exists in the script; nothing was overwritten.

**Verification after pushing.**

- Public reachability without signing in: `https://github.com/imiwakjumbo/vectora-health-analytics`
  answers 200; the API reports `private: false`, `visibility: public`, `default_branch: main`,
  with the description and 14 topics set.
- Commit preservation: the remote commit list equals the local history, SHA for SHA, oldest to
  newest; the original 16 commits are unchanged.
- README: both images (`frontend/public/brand/originals/...`) and every file link resolve on
  `raw.githubusercontent.com` without signing in; the `docs/adr/` directory link resolves on
  github.com.

**GitHub Actions.** The first run (on the initial push) failed; each failure was fixed with a
focused commit and the next run inspected:

| Run | Commit | Result |
| --- | --- | --- |
| 52934769855 | `b78e816` | frontend lint failed (generated API types missing in a fresh checkout); `setup-python` failed (pip cache disabled); secret scan green |
| 52935350800 | `afd07db` | frontend green; backend failed at the OpenAPI step (`No module named 'vectora'`) |
| 52936145733 | `21fdc7c` | backend failed in one test (`test_health_and_readiness`: no reachable application database) |
| **52936724481** | **`ccd45d0`** | **all four jobs green**: backend 106 passed, frontend 58 passed, 117 end-to-end tests passed, both audits and the secret scan clean |

A fresh-clone rehearsal of the same recipe (new virtual environment, import path instead of the
editable install, throw-away role and databases) passes locally and is what exposed the readiness
defect before the third run did. Each later push re-runs the workflow; the final green run is the
one on the last pushed commit.

**Not executed.** The container image and `docker compose up`: no container runtime was available
in the delivery environment. A publicly hosted deployment of VECTORA is outside this instruction.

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
| REQ-01..12 | 12 | 0 | 0 (REQ-11: CI ran green on GitHub; REQ-12: published on the owner's instruction, the container image remains unbuilt) |
| T-001..14 | 11 | 3 (T-010: source and snapshot version are beside each chart, not inside it; T-011: 200%/400% text zoom not automated; T-012: migration rollback tested, deployment rollback not drilled) | 0 |
| A04-AT01..07 | 7 | 0 | 0 |
| P01..08 | 8 | 0 | 0 |
| UX-01..09 | 6 | 3 (UX-01 as T-010; UX-05 as T-011; UX-06: forecast evidence is in tables, there is no observed-vs-predicted chart) | 0 |

---

## 10. Known limitations, stated plainly

- **Not executed**: the Docker image build and `docker compose up` (no container runtime in the
  delivery environment; the compose file parses and the scripts pass syntax checks); a formal or
  automated `security-review` pass (the tool could not run in this session;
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
- **Credential handling**: the publication token was pasted into the conversation by the owner
  after a device login expired; it was staged in a mode-600 file outside the repository, deleted
  after the last GitHub call, and should be revoked by the owner.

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

On GitHub: the workflow runs on every push and pull request; the evidence is under
<https://github.com/imiwakjumbo/vectora-health-analytics/actions>.

Evidence files: `docs/testing/` (coverage table, both Playwright logs, audit outputs),
`docs/brand/screenshots/`, `data/docs/release_manifest.json`.
