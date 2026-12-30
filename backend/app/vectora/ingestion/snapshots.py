"""Immutable raw snapshot storage.

Bytes are written once under <raw_dir>/<source>/<dataset_ref>/<sha256>.<ext> and
never modified. The same content re-fetched resolves to the same path and the same
sha256, so re-running ingestion is idempotent (no duplicate observations).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vectora.adapters.base import RawCapture
from vectora.db.models import SourceSnapshot

_EXT_BY_TYPE = {
    "text/csv": "csv",
    "application/json": "json",
    "text/plain": "csv",
    "application/octet-stream": "bin",
    "binary/octet-stream": "csv",
}


def _ext(capture: RawCapture) -> str:
    ctype = (capture.content_type or "").split(";")[0].strip().lower()
    return _EXT_BY_TYPE.get(ctype, capture.request_url.split("?")[0].rsplit(".", 1)[-1][:5] or "bin")


_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9._-]{1,120}$")
_SAFE_EXT = re.compile(r"^[a-z0-9]{1,5}$")


def _segment(value: str) -> str:
    """Identifiers become directory names: a separator or '..' could escape the raw directory."""
    if not _SAFE_SEGMENT.match(value) or value in {".", ".."}:
        raise ValueError(f"unsafe snapshot path segment: {value!r}")
    return value


def raw_path(raw_dir: Path, source_id: str, capture: RawCapture) -> Path:
    ext = _ext(capture)
    if not _SAFE_EXT.match(ext):
        ext = "bin"
    return raw_dir / _segment(source_id) / _segment(capture.dataset_ref) / f"{capture.raw_sha256}.{ext}"


def write_capture(raw_dir: Path, source_id: str, capture: RawCapture) -> Path | None:
    if not capture.content:
        return None
    path = raw_path(raw_dir, source_id, capture)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path
    tmp = path.with_suffix(".part")
    tmp.write_bytes(capture.content)
    tmp.replace(path)
    return path


def register_snapshots(
    session: Session, source_id: str, captures: list[RawCapture], raw_dir: Path
) -> list[SourceSnapshot]:
    """Insert snapshot rows; identical (source, sha256, page_count) content reuses the
    existing row so replays point at the same immutable evidence."""
    out: list[SourceSnapshot] = []
    for cap in captures:
        path = write_capture(raw_dir, source_id, cap)
        existing = None
        if cap.raw_sha256:
            existing = session.execute(
                select(SourceSnapshot).where(
                    SourceSnapshot.source_id == source_id,
                    SourceSnapshot.raw_sha256 == cap.raw_sha256,
                    SourceSnapshot.page_count == cap.page_count,
                )
            ).scalar_one_or_none()
        if existing is not None:
            out.append(existing)
            continue
        snap = SourceSnapshot(
            source_id=source_id,
            dataset_ref=cap.dataset_ref,
            request_url=cap.request_url,
            retrieved_at=cap.retrieved_at,
            http_status=cap.http_status,
            response_headers_json=_select_headers(cap.response_headers),
            raw_sha256=cap.raw_sha256 or None,
            byte_size=cap.byte_size,
            content_type=cap.content_type,
            raw_path=str(path) if path else None,
            adapter_version=cap.adapter_version,
            page_count=cap.page_count,
            retrieval_status=cap.retrieval_status.value,
            error_message=cap.error_message,
        )
        session.add(snap)
        session.flush()
        out.append(snap)
    return out


_HEADER_ALLOW = (
    "content-type",
    "content-length",
    "last-modified",
    "etag",
    "date",
    "x-amz-meta-lastmodified",
)


def _select_headers(headers: dict[str, str]) -> dict[str, Any]:
    return {k: v for k, v in headers.items() if k.lower() in _HEADER_ALLOW}


def content_hash(rows: list[dict[str, Any]]) -> str:
    """Stable hash over the canonical rows so identical imports yield identical hashes."""
    h = hashlib.sha256()
    for r in sorted(repr(sorted(r.items())) for r in rows):
        h.update(r.encode("utf-8"))
    return h.hexdigest()
