# ADR 0005: generated API types from the committed OpenAPI schema

- Status: accepted (2026-12-30)
- Context: the backend contract is a committed OpenAPI 3.1 document; the frontend must not
  drift from it, and hand-written duplicate types are a known source of mismatch.
- Decision: `openapi-typescript` generates `src/api/schema.d.ts` from `data/schemas/openapi.json`
  at build time (the generated file is git-ignored; CI regenerates it). Route handlers that use
  `dict` responses (analytics) are typed by small hand-written interfaces in `src/api/types.ts`
  derived from the schema's documented shape, and the strict OpenAPI snapshot test on the backend
  guards the contract itself.
- Consequences: one source of truth for every typed response; the remaining hand-written types
  are limited to endpoints whose response model is deliberately open (analysis and forecast
  envelopes). A backend contract change requires regenerating the committed snapshot, which the
  backend CI job verifies.
