# Contributing

VECTORA is a research and portfolio project. Contributions that improve reproducibility,
correctness, accessibility or documentation are welcome. Please keep these rules.

## Ground rules

- Do not commit secrets, private documents or restricted data sets. Credentials go in git-ignored
  `.env` files (see the `*.example` templates); gitleaks runs in CI over the full history.
- Do not publish raw extracts (`data/raw/` is git-ignored). Tests use small synthetic fixtures in
  the publisher's documented layout, labelled as synthetic.
- Use only the three approved brand assets; derivatives are produced by
  `scripts/derive_brand_assets.py` only (no redrawn, cropped or stretched variants).
- England-only series are never described as UK-wide; Scotland, Wales and Northern Ireland are
  labelled with their sources; World Bank series are never mixed with UK local series.
- Forecasts are promoted only by the pre-declared backtest rule; never hand-pick results.
- Research use only: no clinical advice, no causal claims, no fabricated values.

## Development flow

```bash
make setup                 # pinned backend + locked frontend dependencies
cp backend/.env.example backend/.env   # and fill in your local database URLs
make migrate && make demo  # migrations, then synthetic data in the demo database
make api                   # http://127.0.0.1:8000
make web                   # http://localhost:5173 (second terminal)
make lint                  # ruff, mypy, ESLint, Prettier check
make test                  # backend + frontend unit tests
make test-e2e              # Playwright against the deployed build
```

Databases: the pytest database (`VECTORA_TEST_DATABASE_URL`) must be empty and migrated; the
demo database (`VECTORA_DEMO_DATABASE_URL`) is separate. Integration tests skip when the URLs are
absent.

## Commit messages and review

- Conventional prefixes (`feat:`, `fix:`, `docs:`, `test:`, `build:`) with a subject that states
  the change; the body records what was verified and anything not verified.
- A pull request must pass CI (backend, frontend, end-to-end and secret scan jobs) and keep the
  OpenAPI snapshot in sync (`python -m vectora.cli openapi ../data/schemas/openapi.json`).
- When an analytical method changes, bump its method version and update `docs/methods.md`.
- When a committed contract changes, regenerate the frontend types (`npm run gen:api`) and the
  release manifest (`python -m vectora.cli manifest ../data/docs/release_manifest.json`).

## Accessibility checklist for UI changes

- Every chart keeps its text summary and data table; status is written, never colour alone.
- New text/background colour pairs must reach 4.5:1 (the unit tests read the stylesheets).
- Run `npx playwright test e2e/accessibility.spec.ts` (desktop and mobile) before requesting
  review.

## Reporting a security issue

Please do not open a public issue for a vulnerability. Record it privately with the maintainer
through the repository's security advisory page; include the request id shown in the error
message where applicable.
