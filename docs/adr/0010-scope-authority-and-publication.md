# ADR 0010: scope authority and public release

- Status: accepted (2026-12-30; repository account confirmed by the owner 2026-12-31)
- Context: the production specification set a scope priority (England analytical depth first,
  then source-aware coverage of the other UK nations, then international benchmarks), required
  a public repository and ruled that later authoritative decisions take precedence over earlier
  drafts. The governing requirement set was A08 v1.1 plus the specification itself; the attached
  Stage A requirements document was version 1.0 (104 pages) and did not contain pages 105-107.
  The discrepancy was recorded rather than resolved by assumption.
- Decision: implement the specification's scope order. P0: England analytical depth (OHID
  Fingertips plus ONS context, comparisons, definitions, GSS identifiers, missingness,
  provenance, data quality). P1: four-nation coverage that is source aware and states that
  England-only series are never presented as UK-wide. P2: the World Bank panel kept for national
  comparison and never confused with UK local series. Forecasting only where documented
  eligibility and a chronological evaluation pass. The specification supersedes the earlier "no
  public release" rule, so the repository is public; AMR and workforce features are not mandatory
  for this release.
- Consequences: Northern Ireland is a recorded gap (no verified programmatic source); Welsh
  health-outcome series are not integrated (population context only); the specification's "first
  release" statement and the requirements-document version discrepancy are stated in the
  engineering report.
