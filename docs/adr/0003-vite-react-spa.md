# ADR 0003: Vite + React single-page application, no server-side rendering

- Status: accepted (2026-12-30)
- Context: TypeScript and React were mandated. The application is a read-only analytics
  front end over a JSON API with no authenticated or per-user content, no SEO requirement
  (responses are `noindex`) and no Node.js runtime available in the chosen deployment shape.
- Decision: Vite 8 (Rolldown) with React 19 and React Router 7 as a static single-page
  application. Client-side routes are lazy-loaded chunks; the URL search parameters are the page
  state. The build is served either by the API process or any static host.
- Consequences: no server runtime to patch, simple caching (hashed assets immutable, shell
  revalidated). The costs: a bundle for charting (about 390 kB raw for Recharts, 111 kB
  gzipped) and no server rendering, which is acceptable for a research tool that is not
  indexed. Vite 8's Rolldown builder does not support the `manualChunks` object form; route-level
  lazy loading is used instead.
