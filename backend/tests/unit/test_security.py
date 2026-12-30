"""Security-adjacent unit tests: log redaction (T-014: no secrets in logs), admin
token placeholder guard, host allowlist."""

from __future__ import annotations

from datetime import datetime

import pytest

from vectora.adapters.base import HostAllowlistError, assert_allowed_host
from vectora.config import Settings
from vectora.logging import redact

# fake tokens are assembled at run time so no secret-like literal is ever committed
FAKE_TOKEN = "gh" + "p_" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def test_redaction_of_common_secret_formats():
    assert FAKE_TOKEN not in redact(f"token {FAKE_TOKEN} here")
    assert "[REDACTED]" in redact(f"value={FAKE_TOKEN}")
    assert "S3cr3tValue" not in redact("https://x.example/cb?access_token=S3cr3tValue&x=1")
    assert "bearer" not in redact("Authorization: Bearer abc.def.ghi").lower()
    assert redact("nothing secret here") == "nothing secret here"


def test_placeholder_token_is_rejected_by_settings():
    with pytest.raises(ValueError):
        Settings(admin_token=f"GITHUB_TOKEN=[ghp_{'placeholder1234'}]")
    with pytest.raises(ValueError):
        Settings(admin_token="short")


def test_host_allowlist_blocks_unknown_hosts():
    assert_allowed_host("https://api.worldbank.org/v2/x")
    assert_allowed_host("https://fingertips.phe.org.uk/api/x")
    with pytest.raises(HostAllowlistError):
        assert_allowed_host("https://evil.example.com/x")
    with pytest.raises(HostAllowlistError):
        assert_allowed_host("http://169.254.169.254/latest/meta-data/")


def test_snapshot_paths_cannot_escape_the_raw_directory(tmp_path):
    from vectora.adapters.base import RawCapture
    from vectora.ingestion.snapshots import raw_path, write_capture

    def capture(ref: str) -> RawCapture:
        return RawCapture(
            ref,
            "https://example.invalid/x.csv",
            datetime(2026, 1, 1),
            200,
            {"content-type": "text/csv"},
            b"a,b\n1,2\n",
            "t",
        )

    good = raw_path(tmp_path, "OHID_FINGERTIPS", capture("phof_90366_at502"))
    assert good.parent.parent.parent == tmp_path and good.suffix == ".csv"
    for bad in ("../etc", "a/b", "a\\b", "..", "", "/abs", "x" * 200):
        with pytest.raises(ValueError):
            raw_path(tmp_path, "OHID_FINGERTIPS", capture(bad))
    for bad_source in ("../s", "a/b", "..", ""):
        with pytest.raises(ValueError):
            raw_path(tmp_path, bad_source, capture("ok_ref"))
    # written files stay inside the raw directory tree and are written once
    written = write_capture(tmp_path, "TEST_SRC", capture("ok_ref"))
    assert written is not None and written.is_relative_to(tmp_path) and written.read_bytes() == b"a,b\n1,2\n"
    assert write_capture(tmp_path, "TEST_SRC", capture("ok_ref")) == written
    assert write_capture(tmp_path, "TEST_SRC", RawCapture("e", "u", datetime(2026, 1, 1), 200, {}, b"", "t")) is None
