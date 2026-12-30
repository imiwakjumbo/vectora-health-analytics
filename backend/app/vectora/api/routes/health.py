"""Health (liveness) and readiness. Readiness exposes only coarse diagnostics
(database reachable, data present) - never credentials or internals."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vectora import __version__
from vectora.api.app import SessionDep
from vectora.config import get_settings
from vectora.db.models import ForecastRun, Geography, IngestionRun, Observation, Source
from vectora.db.session import ping
from vectora.schemas.api import Health, Readiness

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health, operation_id="health")
def health() -> Health:
    return Health(status="ok", version=__version__, environment=get_settings().environment)


@router.get("/health/ready", response_model=Readiness, operation_id="readiness", summary="Readiness (DB + data)")
def readiness(session: Session = SessionDep) -> Readiness:
    settings = get_settings()
    db = ping(settings.database_url)
    checks: dict[str, Any] = {"database_reachable": bool(db.get("ok"))}
    status: Literal["ok", "degraded"] = "ok"
    if db.get("ok"):
        try:
            checks["observations"] = int(session.execute(select(func.count()).select_from(Observation)).scalar_one())
            checks["geographies"] = int(session.execute(select(func.count()).select_from(Geography)).scalar_one())
            checks["sources"] = int(session.execute(select(func.count()).select_from(Source)).scalar_one())
            checks["latest_ingestion_run"] = str(
                session.execute(select(func.max(IngestionRun.started_at))).scalar_one() or "none"
            )
            checks["forecast_runs"] = int(session.execute(select(func.count()).select_from(ForecastRun)).scalar_one())
            if checks["observations"] == 0 or checks["geographies"] == 0:
                status = "degraded"
        except Exception as exc:
            checks["database_query_error"] = type(exc).__name__
            status = "degraded"
    else:
        checks["database_error"] = db.get("error")
        status = "degraded"
    return Readiness(
        status=status,
        version=__version__,
        environment=settings.environment,
        database={"ok": bool(db.get("ok")), "version": db.get("version")},
        checks=checks,
    )
