# ADR 0004: ESLint 9 for the frontend lint configuration

- Status: accepted (2026-12-30; revisit when `eslint-plugin-jsx-a11y` declares ESLint 10 support)
- Context: the lint stack must cover React hooks rules, accessibility rules (jsx-a11y),
  type-aware TypeScript rules and import refresh boundaries. ESLint 10 was current, but
  `eslint-plugin-jsx-a11y` (6.10.2) declares a peer range that excludes it, so the install
  fails or warns under ESLint 10.
- Decision: pin ESLint 9.39.x with `@eslint/js` 9.39.x, `typescript-eslint` 8, `eslint-plugin-react-hooks`
  7 (`configs.flat.recommended`), `eslint-plugin-react-refresh`, `eslint-plugin-jsx-a11y` 6.10.2.
  A flat config (`defineConfig`) enables `recommendedTypeChecked` with the TypeScript project
  service for `src/**` and plain recommended rules for tests and end-to-end specs.
- Consequences: `react-hooks` v7's recommended set includes `set-state-in-effect`; components
  therefore never set state synchronously in effects (observers set state only from callbacks,
  and the route focus manager uses a ref for first-mount detection). The pin is deliberate and
  documented in `frontend/package.json`; lifting it requires a jsx-a11y release supporting
  ESLint 10.
