"""Security-adjacent unit tests: log redaction (T-014: no secrets in logs), admin
token placeholder guard, host allowlist."""

from __future__ import annotations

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
