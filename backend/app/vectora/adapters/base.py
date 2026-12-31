"""Source adapter contracts.

An adapter has two responsibilities:
  1. `fetch`  -> immutable raw captures (bytes, headers, status, sha256, URL, timestamp)
  2. `parse`  -> CanonicalRecord rows (pure function of the bytes; no network)
Keeping them separate means parsing is unit-testable against recorded fixtures and
ingestion replays deterministically (same bytes -> same rows -> same hashes).
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from vectora.config import get_settings
from vectora.enums import ObservationStatus, RetrievalStatus

ADAPTER_USER_AGENT = (
    "vectora-health-analytics/0.1 (open-data research; https://github.com/imiwakjumbo/vectora-health-analytics)"
)


@dataclass(frozen=True)
class Period:
    start_year: int
    end_year: int
    label: str
    year_type: str  # calendar | financial | academic | other
    range_years: int  # 1 for single year, 3 for rolling 3-year window


@dataclass(frozen=True)
class CanonicalRecord:
    source_code: str
    source_indicator_code: str
    indicator_name: str
    geo_code: str
    geo_name: str
    nation_code: str
    period: Period
    sex: str
    age_group: str
    category_type: str = ""
    category: str = ""
    value: float | None = None
    lower_ci_95: float | None = None
    upper_ci_95: float | None = None
    lower_ci_998: float | None = None
    upper_ci_998: float | None = None
    count: float | None = None
    denominator: float | None = None
    status: ObservationStatus = ObservationStatus.observed
    value_note: str | None = None
    is_provisional: bool = False
    is_proxy: bool = False
    is_aggregated: bool = False
    has_caution_note: bool = False
    ci_missing: bool = False
    extra: dict[str, Any] = field(default_factory=dict)
    dataset_ref: str = ""  # capture this row was parsed from (set by the adapter)


@dataclass(frozen=True)
class IndicatorMeta:
    source_code: str
    source_indicator_code: str
    name: str
    short_name: str | None = None
    unit: str | None = None
    value_type: str | None = None
    definition: str | None = None
    denominator_note: str | None = None
    estimate_type: str | None = None
    year_type: str | None = None
    typical_period_range_years: int | None = None
    polarity: str | None = None
    ci_method: str | None = None
    domain: str | None = None
    topic: str | None = None
    nation_scope: str = "E92000001"
    comparability_note: str | None = None
    license_note: str | None = None
    data_source_note: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def indicator_id(self) -> str:
        return f"{self.source_code}:{self.source_indicator_code}"


@dataclass(frozen=True)
class RawCapture:
    dataset_ref: str
    request_url: str
    retrieved_at: datetime
    http_status: int | None  # None when the request failed before any response (e.g. network error)
    response_headers: dict[str, str]
    content: bytes
    adapter_version: str
    page_count: int = 1
    retrieval_status: RetrievalStatus = RetrievalStatus.ok
    error_message: str | None = None

    @property
    def raw_sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()

    @property
    def byte_size(self) -> int:
        return len(self.content)

    @property
    def content_type(self) -> str | None:
        return self.response_headers.get("content-type")


class SourceAdapter(Protocol):
    """What every source adapter exposes. Members are read-only: the registry, the loader
    and the pipeline only read them (a concrete adapter may use attributes or properties)."""

    @property
    def source_id(self) -> str: ...

    @property
    def code(self) -> str: ...

    @property
    def name(self) -> str: ...

    @property
    def publisher(self) -> str: ...

    @property
    def license_code(self) -> str: ...

    @property
    def license_url(self) -> str | None: ...

    @property
    def attribution_text(self) -> str: ...

    @property
    def terms_url(self) -> str | None: ...

    @property
    def homepage_url(self) -> str | None: ...

    @property
    def api_base_url(self) -> str | None: ...

    @property
    def adapter_version(self) -> str: ...

    @property
    def enabled(self) -> bool: ...

    @property
    def notes(self) -> str | None: ...

    def indicator_metadata(self, captures: list[RawCapture] | None = None) -> list[IndicatorMeta]: ...

    def fetch(self, client: ClientLike) -> list[RawCapture]: ...

    def parse(self, captures: list[RawCapture]) -> list[CanonicalRecord]: ...

    def geographies(self, captures: list[RawCapture] | None = None) -> list[dict[str, Any]]: ...


class HostAllowlistError(RuntimeError):
    """Raised when an adapter tries to contact a host outside the configured allowlist."""


def assert_allowed_host(url: str) -> None:
    host = urlparse(url).hostname or ""
    allowed = get_settings().allowed_host_list
    if host not in allowed:
        raise HostAllowlistError(f"host '{host}' is not in VECTORA_ALLOWED_HOSTS")


class AdapterHttpError(RuntimeError):
    pass


class ReplayClient:
    """Serves previously captured raw bytes from disk instead of the network.

    Used for reproducible re-parsing, tests and offline demos. The dataset_ref is the
    key because every adapter request carries a unique dataset_ref."""

    def __init__(self, raw_dir: str, source_id: str) -> None:
        from datetime import datetime
        from pathlib import Path

        self.captures: dict[str, RawCapture] = {}
        base = Path(raw_dir) / source_id
        if not base.exists():
            return
        for ref_dir in sorted(base.iterdir()):
            files = [f for f in ref_dir.iterdir() if f.is_file() and not f.name.endswith(".part")]
            if not files:
                continue
            f = max(files, key=lambda x: x.stat().st_mtime)
            ctype = {"csv": "text/csv", "json": "application/json", "bin": "application/octet-stream"}.get(
                f.suffix[1:], "application/octet-stream"
            )
            self.captures[ref_dir.name] = RawCapture(
                dataset_ref=ref_dir.name,
                request_url=f"replay://{source_id}/{ref_dir.name}",
                retrieved_at=datetime.fromtimestamp(f.stat().st_mtime, UTC),
                http_status=200,
                response_headers={"content-type": ctype},
                content=f.read_bytes(),
                adapter_version="replay",
            )

    def close(self) -> None:  # same surface as httpx.Client; nothing to release
        pass


# anything request_raw() accepts: the live client or the offline replay
ClientLike = httpx.Client | ReplayClient


class _ReplayResponse:
    def __init__(self, capture: RawCapture, url: str, params: dict[str, Any] | None = None) -> None:
        from urllib.parse import urlparse

        parsed = urlparse(url)
        self.status_code = capture.http_status or 200
        self.headers = dict(capture.response_headers)
        self.content = capture.content
        self.request = type("Req", (), {"url": f"{parsed.scheme}://{parsed.netloc}{parsed.path}"})()


def build_client(timeout: float = 120.0) -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(timeout, connect=15.0),
        headers={"User-Agent": ADAPTER_USER_AGENT, "Accept": "*/*"},
        follow_redirects=True,
    )


def request_raw(
    client: ClientLike,
    url: str,
    params: dict[str, Any] | None = None,
    dataset_ref: str = "",
    adapter_version: str = "0",
    page_count: int = 1,
    max_attempts: int = 4,
    expected_content_types: tuple[str, ...] = (),
) -> RawCapture:
    """GET with bounded exponential backoff; returns an immutable RawCapture.

    A non-2xx response after retries yields a RawCapture with retrieval_status='failed'
    (so the run is recorded) rather than raising; the caller decides how to handle it.
    """
    assert_allowed_host(url)
    if isinstance(client, ReplayClient):
        cached = client.captures.get(dataset_ref)
        if cached is None:
            # offline mode must never silently fall through to the network
            raise AdapterHttpError(f"no captured data for dataset_ref '{dataset_ref}' in replay mode")
        return cached
    backoff = 1.5
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        retrieved_at = datetime.now(UTC)
        try:
            resp = client.get(url, params=params)
            headers = {k.lower(): v for k, v in resp.headers.items()}
            if resp.status_code >= 200 and resp.status_code < 300:
                ctype = headers.get("content-type", "")
                if expected_content_types and not any(t in ctype for t in expected_content_types):
                    return RawCapture(
                        dataset_ref=dataset_ref,
                        request_url=resp.request.url.__str__(),
                        retrieved_at=retrieved_at,
                        http_status=resp.status_code,
                        response_headers=headers,
                        content=resp.content,
                        adapter_version=adapter_version,
                        page_count=page_count,
                        retrieval_status=RetrievalStatus.failed,
                        error_message=f"unexpected content-type '{ctype}'",
                    )
                return RawCapture(
                    dataset_ref=dataset_ref,
                    request_url=str(resp.request.url),
                    retrieved_at=retrieved_at,
                    http_status=resp.status_code,
                    response_headers=headers,
                    content=resp.content,
                    adapter_version=adapter_version,
                    page_count=page_count,
                )
            if resp.status_code in (429,) or resp.status_code >= 500:
                last_exc = AdapterHttpError(f"HTTP {resp.status_code}")
                if attempt < max_attempts:
                    time.sleep(backoff)
                    backoff *= 2
                continue
            # 4xx other than 429: do not retry
            return RawCapture(
                dataset_ref=dataset_ref,
                request_url=str(resp.request.url),
                retrieved_at=retrieved_at,
                http_status=resp.status_code,
                response_headers={k.lower(): v for k, v in resp.headers.items()},
                content=resp.content,
                adapter_version=adapter_version,
                page_count=page_count,
                retrieval_status=RetrievalStatus.failed,
                error_message=f"HTTP {resp.status_code}",
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < max_attempts:
                time.sleep(backoff)
                backoff *= 2
    return RawCapture(
        dataset_ref=dataset_ref,
        request_url=url,
        retrieved_at=datetime.now(UTC),
        http_status=None,
        response_headers={},
        content=b"",
        adapter_version=adapter_version,
        page_count=page_count,
        retrieval_status=RetrievalStatus.failed,
        error_message=f"{type(last_exc).__name__}: {last_exc}" if last_exc else "request failed",
    )


def new_snapshot_id() -> uuid.UUID:
    return uuid.uuid4()


def today() -> date:
    return datetime.now(UTC).date()
