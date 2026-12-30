"""Grant least-privilege DML rights to the runtime role.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-30

The API/CLI runtime role (VECTORA_RUNTIME_ROLE, default 'vectora_app') receives
only SELECT/INSERT/UPDATE/DELETE on application tables and USAGE on sequences.
It never receives DDL privileges; migrations run as the owner role. The grant
is skipped when the role does not exist (e.g. in ephemeral CI databases).
"""
from __future__ import annotations

import os

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None

APP_TABLES = [
    "source",
    "nation",
    "geography",
    "geo_hierarchy",
    "indicator_version",
    "source_snapshot",
    "ingestion_run",
    "observation",
    "data_quality_finding",
    "coverage_stat",
    "analysis_run",
    "forecast_run",
    "export_manifest",
    "app_metadata",
]


def _role() -> str:
    return os.environ.get("VECTORA_RUNTIME_ROLE", "vectora_app")


def _exists(bind, role: str) -> bool:
    return bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}).first() is not None


def upgrade() -> None:
    bind = op.get_bind()
    role = _role()
    if not _exists(bind, role):
        return
    for table in APP_TABLES:
        bind.execute(sa.text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO "{role}"'))
    bind.execute(sa.text(f'GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO "{role}"'))
    bind.execute(sa.text(f'GRANT USAGE ON SCHEMA public TO "{role}"'))


def downgrade() -> None:
    bind = op.get_bind()
    role = _role()
    if not _exists(bind, role):
        return
    for table in APP_TABLES:
        bind.execute(sa.text(f'REVOKE ALL ON TABLE "{table}" FROM "{role}"'))
    bind.execute(sa.text(f'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM "{role}"'))
