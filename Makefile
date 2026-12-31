# VECTORA development tasks. Run `make help` to list them.
# Database credentials are read from backend/.env (see backend/.env.example); never from code.

PYTHON ?= python3.12
VENV := backend/.venv
PY := cd backend && set -a && . ./.env && set +a && .venv/bin/python
PY_DEMO := cd backend && set -a && . ./.env && set +a && VECTORA_DATABASE_URL="$$VECTORA_DEMO_DATABASE_URL" .venv/bin/python
PY_NOENV := cd backend && .venv/bin/python
NPM := cd frontend && npm

.DEFAULT_GOAL := help
.PHONY: help setup migrate demo ingest analyze api web test test-backend test-frontend test-e2e \
        lint typecheck format build screenshots clean

help:
	@echo "VECTORA tasks"
	@echo "  make setup         install pinned backend + locked frontend dependencies"
	@echo "  make migrate       apply Alembic migrations (owner role from backend/.env)"
	@echo "  make demo          load SYNTHETIC demo data through the real pipeline (demo database)"
	@echo "  make ingest        run ingestion for every real source (needs network)"
	@echo "  make analyze       recompute coverage, persist headline analyses and forecast evaluations"
	@echo "  make api           run the API on :8000 (serves frontend/dist when built)"
	@echo "  make web           run the frontend dev server on :5173 (API proxied to :8000)"
	@echo "  make test          all backend + frontend unit tests"
	@echo "  make test-e2e      Playwright against a demo-seeded API serving frontend/dist"
	@echo "  make lint          ruff + mypy + ESLint + Prettier check"
	@echo "  make typecheck     mypy + tsc"
	@echo "  make format        ruff format + Prettier write"
	@echo "  make build         production build of the frontend (regenerates the API types)"
	@echo "  make screenshots   evidence screenshots of the build served by :8000"

setup:
	test -d $(VENV) || (cd backend && $(PYTHON) -m venv .venv)
	$(PY_NOENV) -m pip install -r requirements.lock.txt
	$(PY_NOENV) -m pip install --no-deps -e .   # the application package itself (editable install)
	$(NPM) ci

migrate:
	$(PY) -m vectora.cli migrate

# the demo seed never targets the configured application database: it needs a database of its own
demo:
	$(PY_DEMO) -m vectora.cli demo-seed

ingest:
	$(PY) -m vectora.cli ingest

analyze:
	$(PY) -m vectora.cli analyze

api:
	$(PY) -m uvicorn vectora.api.app:create_app --factory --host 127.0.0.1 --port 8000 --reload

web:
	$(NPM) run dev

test: test-backend test-frontend

test-backend:
	$(PY) -m pytest

test-frontend:
	$(NPM) test

test-e2e: build demo
	cd backend && set -a && . ./.env && set +a && \
	  VECTORA_DATABASE_URL="$$VECTORA_DEMO_DATABASE_URL" VECTORA_FRONTEND_DIST=../frontend/dist \
	    .venv/bin/uvicorn vectora.api.app:create_app --factory --host 127.0.0.1 --port 8000 & \
	pid=$$!; \
	for _ in $$(seq 1 30); do curl -fsS http://127.0.0.1:8000/api/v1/health && break; sleep 1; done; echo; \
	( cd frontend && E2E_NO_WEBSERVER=1 E2E_BASE_URL=http://127.0.0.1:8000 npx playwright test ); \
	status=$$?; kill $$pid || true; exit $$status

lint:
	$(PY_NOENV) -m ruff check app tests
	$(PY_NOENV) -m ruff format --check app tests
	$(PY_NOENV) -m mypy
	$(NPM) run lint
	$(NPM) run format:check

typecheck:
	$(PY_NOENV) -m mypy
	$(NPM) run typecheck

format:
	$(PY_NOENV) -m ruff format app tests
	$(NPM) run format

build:
	$(NPM) run build

screenshots: build
	cd frontend && node scripts/screenshots.mjs http://127.0.0.1:8000 screenshots

clean:
	rm -rf backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache backend/coverage.xml \
	       frontend/dist frontend/test-results frontend/playwright-report
