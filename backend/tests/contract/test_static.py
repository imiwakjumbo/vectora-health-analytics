"""Deployed-frontend serving (VECTORA_FRONTEND_DIST): static files, the shell for client-side
routes, JSON 404 for unknown API paths, cache and CSP headers, and path-traversal safety."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from vectora.api.static import frontend_root, resolve_static
from vectora.config import reset_settings_cache

HTML = "<!doctype html><html><head><title>VECTORA shell</title></head><body>shell</body></html>"


@pytest.fixture
def dist(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "brand").mkdir()
    (tmp_path / "index.html").write_text(HTML)
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log('build')")
    (tmp_path / "assets" / "index-xyz789.css").write_text("body{}")
    (tmp_path / "brand" / "mark.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "site.webmanifest").write_text('{"name": "VECTORA"}')
    (tmp_path / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    return tmp_path


@pytest.fixture
def static_client(monkeypatch, dist):
    monkeypatch.setenv("VECTORA_FRONTEND_DIST", str(dist))
    reset_settings_cache()
    from vectora.api.app import create_app

    client = TestClient(create_app())
    yield client
    reset_settings_cache()


def test_index_is_served_to_browsers_with_the_app_csp_and_never_cached(static_client):
    res = static_client.get("/", headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
    assert res.status_code == 200 and "VECTORA shell" in res.text
    assert res.headers["content-type"].startswith("text/html")
    csp = res.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "unsafe-eval" not in csp and "cdn.jsdelivr.net" not in csp
    assert res.headers["cache-control"] == "no-cache"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-request-id"]


def test_api_clients_still_get_the_service_record_from_root(static_client):
    res = static_client.get("/", headers={"Accept": "application/json"})
    assert res.status_code == 200
    assert res.json()["name"] == "VECTORA"
    assert res.headers["content-security-policy"].startswith("default-src 'none'")


def test_client_side_routes_load_the_shell_for_browsers_only(static_client):
    for route in ("/explore", "/compare?nation=E92000001", "/no-such-page"):
        html = static_client.get(route, headers={"Accept": "text/html"})
        assert html.status_code == 200 and "VECTORA shell" in html.text, route
        assert html.headers["cache-control"] == "no-cache"
    json = static_client.get("/explore", headers={"Accept": "application/json"})
    assert json.status_code == 404
    assert json.json()["error"]["code"] == "NOT_FOUND"


def test_unknown_api_paths_receive_the_json_envelope_never_the_shell(static_client):
    res = static_client.get("/api/v1/nope", headers={"Accept": "text/html"})
    assert res.status_code == 404
    assert res.headers["content-type"].startswith("application/json")
    assert res.json()["error"]["code"] == "NOT_FOUND"
    assert res.headers["cache-control"] == "no-store"


def test_build_assets_are_typed_and_hashed_assets_are_immutable(static_client):
    js = static_client.get("/assets/app-abc123.js")
    assert js.status_code == 200 and js.text == "console.log('build')"
    assert js.headers["content-type"].startswith("text/javascript")
    assert js.headers["cache-control"] == "public, max-age=31536000, immutable"
    css = static_client.get("/assets/index-xyz789.css")
    assert css.headers["content-type"].startswith("text/css")
    manifest = static_client.get("/site.webmanifest")
    assert manifest.headers["content-type"] == "application/manifest+json"
    mark = static_client.get("/brand/mark.png")
    assert mark.headers["content-type"] == "image/png"
    assert mark.headers["cache-control"] == "public, max-age=300"
    robots = static_client.get("/robots.txt")
    assert robots.status_code == 200 and "Disallow" in robots.text


def test_openapi_docs_are_unaffected_by_the_catch_all(static_client):
    docs = static_client.get("/api/v1/docs")
    assert docs.status_code == 200
    assert "cdn.jsdelivr.net" in docs.headers["content-security-policy"]
    spec = static_client.get("/api/v1/openapi.json").json()
    assert "/" not in spec["paths"] and spec["paths"]["/api/v1/health"]


def test_only_files_inside_the_frontend_directory_are_served(dist, tmp_path_factory):
    root = frontend_root(str(dist))
    assert root == dist.resolve()
    assert resolve_static(root, "/assets/app-abc123.js") == (dist / "assets" / "app-abc123.js").resolve()
    assert resolve_static(root, "/") == (dist / "index.html").resolve()
    assert resolve_static(root, "/missing.js") is None
    assert resolve_static(root, "/assets") is None  # a directory is not a file
    assert resolve_static(root, "/../pyproject.toml") is None
    assert resolve_static(root, "/assets/../../../etc/passwd") is None
    assert resolve_static(root, "/%2e%2e/pyproject.toml") is None  # no decoding happens here
    outside = tmp_path_factory.mktemp("outside") / "secret.txt"
    outside.write_text("nope")
    link = dist / "escape.txt"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    assert resolve_static(root, "/escape.txt") is None  # resolves outside the root


def test_without_a_built_frontend_the_api_behaves_as_before(monkeypatch, tmp_path):
    assert frontend_root(None) is None
    assert frontend_root(str(tmp_path / "nowhere")) is None  # missing directory
    empty = tmp_path / "empty"
    empty.mkdir()
    assert frontend_root(str(empty)) is None  # no index.html
    monkeypatch.setenv("VECTORA_FRONTEND_DIST", str(empty))
    reset_settings_cache()
    from vectora.api.app import create_app

    client = TestClient(create_app())
    assert client.get("/", headers={"Accept": "text/html"}).json()["name"] == "VECTORA"
    assert client.get("/explore", headers={"Accept": "text/html"}).status_code == 404
    reset_settings_cache()
