# ADR 0007: the API process can serve the built frontend (optional)

- Status: accepted (2026-12-31)
- Context: a single deployable unit was needed for the container image and for verifying the
  production build end to end, while keeping the frontend hostable separately.
- Decision: `VECTORA_FRONTEND_DIST` makes FastAPI serve `frontend/dist`: only regular files
  inside that directory, hashed `/assets/` immutable, the HTML shell never cached, a CSP for the
  shell fitted to the build, client-side routes returning the shell to browsers and the API's
  JSON 404 for unknown `/api` paths.
- Consequences: one image and one port for a portfolio deployment; the same build can still be
  put behind a CDN. The static handler is small and explicit (path resolution stays inside the
  directory; symlink escapes are rejected) rather than a bare static mount.
