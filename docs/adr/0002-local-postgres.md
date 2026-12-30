# ADR 0002: PostgreSQL without root for development (pgserver)

- Status: accepted (2026-12-30)
- Context: the development sandbox is unprivileged: no systemd, no package installation, no
  Docker. The application needs PostgreSQL 15+ for its enumerations, JSONB and GIN indexes.
- Decision: use the pip package `pgserver`, which ships PostgreSQL 16 binaries and runs them as
  the current user from a data directory under `/tmp`. Two roles are created in that cluster
  (`vectora_owner` for DDL and migrations, `vectora_app` for DML) exactly as in any other
  environment; three databases are used: `vectora` (development data), `vectora_test` (pytest,
  kept empty) and `vectora_demo` (synthetic data for the CLI test and end-to-end runs).
- Consequences: the development experience is reproduced by the Docker compose stack, which
  uses the official `postgres:16` image and the same two roles. The pgserver cluster is not a
  deployment target: it exists only to develop and verify without root. Separating `vectora_test`
  from `vectora_demo` was required: the integration tests assert absolute counts and must start
  from an empty database.
