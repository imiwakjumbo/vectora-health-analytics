# ADR 0008: synthetic demonstration data through the real pipeline

- Status: accepted (2026-12-30)
- Context: end-to-end tests and screenshots need data on every page, but the tests must not
  depend on publisher APIs, and raw extracts must not be committed or published.
- Decision: `vectora demo-seed` runs two in-memory adapters (`DemoLocalAdapter`, a synthetic
  stand-in for UK local series, and `DemoWorldBankAdapter` for the international page) through the
  real ingestion pipeline into a database of their own (`vectora_demo`). Source ids, names,
  indicator names and every value note carry the word SYNTHETIC; the disabled sources never run
  in the regular ingestion order.
- Consequences: CI, the deployed end-to-end job and the screenshots all run without network
  access and without any real data. The demo database must stay separate from the pytest database
  and from any database holding real data. The UI labels the synthetic source everywhere it is
  named.
