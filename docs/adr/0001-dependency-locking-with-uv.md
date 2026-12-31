# ADR 0001: Python environment and lockfiles produced with uv

- Status: accepted (2026-12-30)
- Context: the specification requires reproducible lockfiles. Python 3.12, FastAPI/Pydantic and
  SQLAlchemy were mandated. The lockfile must be consumable by plain `pip` in CI and in the
  container image, where uv is not guaranteed to be present.
- Decision: virtual environments are created with `uv venv` and installed with
  `uv pip install --python .venv/bin/python -r requirements.lock.txt`. The lockfiles are generated
  with `uv pip compile pyproject.toml --extra dev --no-header --no-annotate` (full, including
  test and audit tooling) and the same command without `--extra dev` (production,
  `requirements.prod.lock.txt`). Both are plain `pip`-compatible pin lists, so CI and the image
  use `pip install -r <lockfile>`.
- Consequences: one resolver (uv's) for both locks keeps the shared pins identical (checked);
  pip-audit reads the same files; `uv` is a development-time tool only. There are no hashes in
  the lock (uv compile without `--generate-hashes`); the trade-off was accepted for legibility and
  is mitigated by the audit step in CI. Re-locking upgrades everything; to upgrade a single
  package, use `--upgrade-package <name>`.
