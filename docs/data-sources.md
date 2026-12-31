# Data sources, coverage and licences

All figures below are from the ingestion run of 2026-12-30 recorded in the development
database (`vectora status`); the run was repeated on 2026-12-31 with identical row counts and
content hashes. Re-running `vectora ingest` refreshes them and keeps every earlier capture as
evidence. Raw extracts live outside git in `data/raw/` (~193 MB) and are **not published**:
release gate D3 of the specification forbids publishing raw extracts without clearance, and
they remain reproducible from the publisher APIs through the recorded adapters and capture hashes.

## Sources

### OHID Fingertips (England, primary analytical source)

- **Publisher**: Office for Health Improvement & Disparities (OHID), UK Health Security Agency
  platform. **Licence**: OGL v3. `fingertips.phe.org.uk` (ArcGIS REST, profile 19 "Public
  Health Outcomes Framework", area type 502 "Counties & UAs (from Apr 2023)").
- **Panel** (`data/indicators/england_phof_panel.json`, 13 Public Health Outcomes Framework
  indicators, each with its inclusion note): 90366 life expectancy at birth (1- and 3-year
  periods 2001 to 2025); 90362 healthy life expectancy; 92196 infant mortality; 93721 preventable
  mortality; 40401 under-75 cardiovascular mortality (with provisional flags); 41001 suicide
  (disclosure-control suppression); 93764 alcohol-related admissions (financial years); 93015
  physical activity; 92443 smoking (several age breakdowns); 93861 mortality attributable to
  particulate air pollution (no confidence intervals published); 93759 fuel poverty (LILEE);
  92313 employment (NOMIS/APS); 22001 breast cancer screening coverage.
- **Selection rule**: an indicator entered the panel only after a live coverage probe showed
  upper-tier local-authority data (at least 151 of the 153 areas with values), multiple periods
  and a verified unit and value type. Indicators without upper-tier data at area type 502 (for
  example vaccination coverage) were excluded.
- **Loaded**: 108,607 observations over 153 current upper-tier local authorities, 2001 to 2025
  (1-year and 3-year periods; 48,210 rows are 3-year windows). **Quarantined**: 1,113 rows with
  a duplicate natural key (the source repeats a value across category rows); 37,560 within-area
  decile breakdown rows of indicator 90366 (and similar breakdown rows of the other indicators)
  were skipped as out of the P0 scope and counted in the findings (`category_rows_skipped`).
- **Preserved states**: 1,090 suppressed values, 1,519 provisional values, 1,756 proxy values
  (each flagged, never zeroed or imputed); four notes of the form "value excludes contribution
  from areas with suppressed values" (indicator 92313) are kept as unmapped warnings.

### ONS Open Geography Portal (geography spine, no observations)

- **Publisher**: Office for National Statistics. **Licence**: OGL v3.
- **Products** (verified live 2026-12-30): County and Unitary Authority (December 2026) Names and
  Codes; Local Authority Districts (December 2026); Countries (December 2026); Code History
  Database (June 2026).
- **Register**: 413 geography rows: 7 nation-level rows (England, Wales, Scotland, Northern
  Ireland, United Kingdom, plus "Great Britain" and "England and Wales" from the Countries
  register, registered under the UK and never used as analytical units); 218 current
  upper-tier local authorities (England 153, Scotland 32, Wales 22, Northern Ireland 11);
  164 non-metropolitan districts; 2 terminated upper-tier codes; 22 World Bank comparator
  countries.
- **Terminated codes**: upper-tier codes terminated since April 2023 (the OHID structure date)
  are kept with `valid_to` and an official successor from the Code History Database (for
  example E08000016 Barnsley and E08000019 Sheffield, replaced on 1 April 2025 by E08000038 and
  E08000039 under the Barnsley and Sheffield (Boundary Changes) Order 2024). Source series keyed
  on the old codes are therefore never lost or silently remapped.

### ONS mid-year population estimates (demographic context, England and Wales)

- **Publisher**: Office for National Statistics. **Licence**: OGL v3. `https://api.beta.ons.gov.uk/v1`
  (beta API, no key).
- **Edition**: `mid-year-pop-est`, `mid-2022-england-wales` version 3 (2011 to 2023 despite its
  name). **Scotland and Northern Ireland are not in this edition**; their estimates come from
  their own statistical agencies and are not substituted.
- **Loaded**: 29,744 observations for two indicators (resident population by age band; derived
  share aged 65 and over). **Quarantined**: 169 rows whose geography code is outside the current
  register (recorded as `unknown_geography`).
- **Methodological rule**: population is used only as demographic context; it is never used as a
  denominator for a source indicator's own rate.

### NHS Scotland open data (Scotland)

- **Publisher**: Public Health Scotland (NHS Scotland open data platform, CKAN). **Licence**:
  OGL v3. `https://www.opendata.nhs.scot/api/3/action/package_show`.
- **Datasets** (council-area level, 32 council areas): population estimates (1981 to 2025),
  alcohol-related hospital stays (EASR, financial years), cancer mortality (EASR with 95%
  confidence intervals, 2000 to 2024).
- **Loaded**: 21,984 observations, 4 indicators. Resource URLs are resolved through the CKAN
  metadata at fetch time because PHS renames files on update.
- **Comparability**: Scottish definitions and standard populations differ from OHID's English
  indicators; the series are Scotland-only and never pooled into UK-wide ranks.

### StatsWales (Wales)

- **Publisher**: Welsh Government. **Licence**: OGL v3. `https://api.stats.gov.wales/v1`.
- **Dataset**: population estimates by local authority, year, sex and age; source CSV keys areas
  by English name, resolved to GSS codes through the ONS register (exact match, 22 of 22).
- **Loaded**: 10,465 observations, 2 indicators (1991 to 2025). 148,272 non-Welsh comparator
  rows in the same dataset (UK nations, English regions) are excluded and counted
  (`excluded_comparator_areas`).
- **Known limitation**: this is the one Welsh source integrated in this release; it supplies
  population context only. No Welsh health-outcome series is integrated yet.

### World Bank Indicators (international context, kept separate)

- **Publisher**: The World Bank, World Development Indicators API v2. **Licence**: CC BY 4.0
  (no implied World Bank endorsement; no World Bank logo used).
- **Loaded**: 2,200 observations, 4 indicators (life expectancy at birth, under-5 mortality,
  current health expenditure as % of GDP, total population) for the United Kingdom and 21
  comparator countries (mostly European plus Australia, New Zealand, Republic of Korea and
  Singapore), 2000 to 2024.
- **Separation**: these are national measurements and are never combined with UK
  local-authority series; the comparability gate returns `national_international_mixing` and
  the API refuses the association (409).

### Northern Ireland (gap, not filled)

No verified programmatic source is integrated. NISRA publishes Excel/PDF files and its data
portal exposes no documented API. The 11 Northern Irish local authorities are in the geography
register and appear in coverage tables as "register coverage only"; no observations are shown
for them. This is recorded in the API (`GET /api/v1/uk-coverage`) and in the interface rather
than filled with estimated values.

## What the API says about coverage

`GET /api/v1/uk-coverage` returns the current upper-tier area counts per nation, observed rows
per nation, the sources behind each nation and the fixed statement "England-only series are
never presented as UK-wide." In the run above: England 153 areas with OHID Fingertips and ONS
population series; Wales 22 areas with ONS and StatsWales series; Scotland 32 council areas
(NHS Scotland council-area series, no national rows); Northern Ireland 11 areas, no series.

## Reproducibility and change control

- Every capture is stored verbatim with its sha256 and the adapter version; a change in a
  publisher's content opens a new snapshot and supersedes the previous rows (nothing is
  overwritten), so a figure can always be traced to the bytes it came from.
- A changed indicator definition opens a new indicator version; mixing versions in one series
  makes it ineligible for forecasting.
- Pull-quotable volumes above are point-in-time; re-running ingestion may change them. The
  quality findings attached to every run are the authoritative record of what was skipped,
  quarantined or flagged.

## Publish / not publish

| Published | Not published |
| --- | --- |
| Source metadata, licences, attribution, indicator definitions | Raw API responses and downloads (`data/raw/`) |
| Small synthetic fixtures in the tests | Export CSVs (`data/exports/`, generated on demand) |
| Counts and coverage statistics in the documentation | Any data set lacking clearance for redistribution |

Source data remain under the publishers' licences (OGL v3, CC BY 4.0); the code is MIT.
