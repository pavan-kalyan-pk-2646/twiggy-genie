"""One process serving the website, the API and /mcp."""
import pytest
from starlette.testclient import TestClient

from app.config import get_settings
from app.main import create_app


@pytest.fixture
def site(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<title>Twiggy</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("let a = 1;" * 200)
    (tmp_path.parent / "secret.txt").write_text("secret")
    monkeypatch.setattr(get_settings(), "web_dir", str(tmp_path))
    with TestClient(create_app()) as c:
        yield c


def test_every_page_address_opens_the_website(site):
    for path in ("/", "/menu", "/restaurants/R001"):
        r = site.get(path)
        assert r.status_code == 200 and "Twiggy" in r.text and r.headers["cache-control"] == "no-cache"
        assert "geolocation=(self)" in r.headers["permissions-policy"] and "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_files_are_cached_and_a_missing_one_is_not_a_page(site):
    r = site.get("/assets/app.js")
    assert "immutable" in r.headers["cache-control"] and r.headers["content-encoding"] == "gzip"
    assert site.get("/assets/gone.js").status_code == 404


def test_the_server_keeps_its_own_addresses(site):
    assert site.get("/health").json() == {"status": "ok"}
    assert site.get("/api/nothing-here").status_code == 404
    assert site.post("/mcp", json={}).status_code == 401 and site.get("/mcp").status_code == 401
    assert "json" in site.get("/.well-known/oauth-protected-resource/mcp").headers["content-type"]


def test_nothing_outside_the_folder_is_served(site):
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt", "/..%5csecret.txt"):
        assert "secret" not in site.get(path).text


def test_a_folder_without_a_website_stops_the_start(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "web_dir", str(tmp_path))
    with pytest.raises(RuntimeError, match="index.html"):
        create_app()
