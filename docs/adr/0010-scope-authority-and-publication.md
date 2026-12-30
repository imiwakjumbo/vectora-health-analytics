# ADR 0010: scope authority and public release

- Status: accepted (2026-12-30)
- Context: the instruction ordered reading the dossier's UK-first and public-repository amendment
  before the rest and applying later authoritative decisions over earlier drafts. In the
  materials available to this work, the governing document set was A08 v1.1 (which the
  instruction's brief makes authoritative) plus the brief itself; the attached dossier PDF was
  version 1.0 (104 pages) and did not contain pages 105-107. The discrepancy was recorded rather
  than resolved by assumption.
- Decision: implement the brief's scope order. P0: England analytical depth (OHID Fingertips
  plus ONS context, comparisons, definitions, GSS identifiers, missingness, provenance, data
  quality). P1: four-nation coverage that is source aware and states that England-only series
  are never presented as UK-wide. P2: the World Bank panel kept for national comparison and
  never confused with UK local series. Forecasting only where documented eligibility and a
  chronological evaluation pass. The brief supersedes the earlier "no public release" rule, so
  the repository is public; AMR and workforce features are not mandatory for this release.
- Consequences: Northern Ireland is a recorded gap (no verified programmatic source); Welsh
  health-outcome series are not integrated (population context only); the instruction's
  "first release" statement and the dossier version discrepancy are stated in the engineering
  report.
