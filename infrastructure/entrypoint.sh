#!/bin/sh
# Container entry point.
#   serve (default)   run the API (and the built frontend when VECTORA_FRONTEND_DIST is set)
#   migrate|demo-seed|ingest|analyze|status|openapi   the matching CLI command
#   anything else is executed as given (e.g. `sh` for a debugging shell)
set -eu

cmd="${1:-serve}"

case "$cmd" in
  serve)
    shift || true
    proxy=""
    if [ "${TRUST_PROXY:-0}" = "1" ]; then
      # behind a reverse proxy: honour X-Forwarded-* from FORWARDED_ALLOW_IPS (default: any)
      proxy="--proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-*}"
    fi
    # shellcheck disable=SC2086  # $proxy splits into separate uvicorn flags by design
    exec uvicorn vectora.api.app:create_app --factory --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}" $proxy "$@"
    ;;
  migrate|demo-seed|ingest|analyze|status|openapi)
    exec python -m vectora.cli "$@"
    ;;
  *)
    exec "$@"
    ;;
esac
