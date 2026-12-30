# syntax=docker/dockerfile:1.7
# VECTORA: one image that runs the API and serves the built frontend.
#   build from the repository root:  docker build -f infrastructure/Dockerfile -t vectora-health-analytics .
# Stages: (1) build the frontend, (2) Python runtime with the production lockfile only.

FROM node:22-bookworm-slim AS frontend
WORKDIR /build/frontend
# the brand manifest is copied into the build by scripts/sync-brand-manifest.mjs
COPY frontend/package.json frontend/package-lock.json /build/frontend/
COPY data/docs/brand_asset_manifest.json /build/data/docs/brand_asset_manifest.json
COPY frontend/scripts/sync-brand-manifest.mjs /build/frontend/scripts/
RUN npm ci --no-audit --no-fund
COPY frontend/public /build/frontend/public
COPY frontend/src /build/frontend/src
COPY frontend/index.html /build/frontend/
COPY frontend/tsconfig.json frontend/tsconfig.app.json frontend/tsconfig.node.json /build/frontend/
COPY frontend/vite.config.ts /build/frontend/
COPY data/schemas/openapi.json /build/data/schemas/openapi.json
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/backend/app \
    VECTORA_FRONTEND_DIST=/app/frontend/dist \
    VECTORA_RAW_DATA_DIR=/app/data/raw \
    VECTORA_EXPORT_DIR=/app/data/exports \
    VECTORA_LOG_JSON=true
WORKDIR /app
RUN groupadd --system vectora && useradd --system --gid vectora --home-dir /app --shell /usr/sbin/nologin vectora

COPY backend/requirements.prod.lock.txt /app/requirements.prod.lock.txt
RUN pip install --no-cache-dir -r /app/requirements.prod.lock.txt

COPY backend/alembic.ini /app/backend/alembic.ini
COPY backend/alembic /app/backend/alembic
COPY backend/app /app/backend/app
COPY --from=frontend /build/frontend/dist /app/frontend/dist
COPY infrastructure/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh \
    && mkdir -p /app/data/raw /app/data/exports \
    && chown -R vectora:vectora /app
USER vectora
EXPOSE 8000
WORKDIR /app/backend
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"
ENTRYPOINT ["/app/entrypoint.sh"]
