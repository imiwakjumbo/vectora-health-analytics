# ADR 0009: identical analysis runs supersede their earlier record

- Status: accepted (2026-12-31)
- Context: every offline batch (`vectora analyze`, `demo-seed`) persisted its headline analyses
  as new `analysis_run` rows even when inputs, method, code and result were unchanged, so the
  table grew on every scheduled run (a development database had accumulated 484 rows for 22
  analyses).
- Decision: before inserting, `_persist` deletes rows with the same analysis type, method
  version, code version, parameters and result hash. Only a changed result (new data, method or
  code version) adds a history row. Ingestion-run findings are not deduplicated: they are
  per-run audit records and stay attached to their run.
- Consequences: re-running a batch is idempotent for identical data; the provenance of changed
  results is preserved; the CLI test asserts that a second `demo-seed` leaves all row counts
  unchanged.
