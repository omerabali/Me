"""Panel içeriği, dosyalar, mesajlar ve README kaynağı. Ortam test_github_sync ile aynı (geçici SQLite)."""
import asyncio
import hashlib

import httpx
import pytest
from fastapi.testclient import TestClient

from test_github_sync import Base, FakeGitHub, engine, gs, settings
from app.main import app

PDF = b"%PDF-1.4 test"


@pytest.fixture
def c(monkeypatch):
    async def reset():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()
    asyncio.run(reset())
    monkeypatch.setattr(settings, "ADMIN_PASSWORD_SALT", "t-salt")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD_SHA256", hashlib.sha256(b"t-salt" + b"t-pass").hexdigest())
    monkeypatch.setattr(gs, "start_if_due", lambda: None)
    with TestClient(app) as client:
        yield client


def login(c):
    r = c.post("/api/admin/auth/login", json={"password": "t-pass"})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def test_everything_needs_the_admin(c):
    for method, url in [
        ("GET", "/api/admin/content"), ("PUT", "/api/admin/content/hero"), ("DELETE", "/api/admin/content/hero"),
        ("PUT", "/api/admin/github-settings"), ("POST", "/api/admin/files"), ("GET", "/api/admin/messages"),
        ("PUT", "/api/admin/messages/1"), ("DELETE", "/api/admin/messages/1"),
        ("GET", "/api/admin/projects/github-sync"), ("POST", "/api/admin/projects/github-sync"), ("PUT", "/api/admin/projects/1/readme-source"),
    ]:
        assert c.request(method, url, json={} if method == "PUT" else None).status_code == 401, (method, url)
    login(c)
    assert c.put("/api/admin/content/hero", json={"a": 1}).status_code == 403  # CSRF başlığı yok
    assert c.post("/api/admin/files", content=PDF).status_code == 403


def test_content_save_and_reset(c):
    h = login(c)
    assert c.get("/api/content").json() == {}
    assert c.put("/api/admin/content/hero", json={"fields": {"x": "ş"}}, headers=h).status_code == 200
    assert c.get("/api/content").json() == {"hero": {"fields": {"x": "ş"}}}
    assert c.put("/api/admin/content/github", json={"auto": False}, headers=h).status_code == 404
    assert c.put("/api/admin/content/hero", json={"x": "a" * 300_001}, headers=h).status_code == 413
    c.put("/api/admin/github-settings", json={"auto": False, "new_repos": "draft"}, headers=h)
    assert c.get("/api/admin/content").json()["github"] == {"auto": False, "new_repos": "draft"}
    assert "github" not in c.get("/api/content").json()
    c.delete("/api/admin/content/hero", headers=h)
    assert c.get("/api/content").json() == {}


def test_files(c):
    h = login(c)
    r = c.post("/api/admin/files", params={"name": "../Şğü belge<x>.html"}, content=PDF, headers=h)
    assert r.status_code == 201 and r.json()["name"] == "Şğü belgex.pdf"
    f = c.get(r.json()["url"])
    assert f.content == PDF and f.headers["content-type"] == "application/pdf" and f.headers["x-content-type-options"] == "nosniff"
    for bad in (b"<svg onload=alert(1)>", b"<html>", b""):
        assert c.post("/api/admin/files", content=bad, headers=h).status_code == 415
    assert c.post("/api/admin/files", content=PDF + b"0" * (4 * 1024 * 1024), headers=h).status_code == 413


def test_only_old_unused_files_are_cleaned(c):
    from datetime import datetime, timezone
    from sqlalchemy import update
    from app.core.database import AsyncSessionLocal
    from app.models.db_models import SiteFileDB
    h = login(c)
    used, cover, unused = (c.post("/api/admin/files", content=PDF, headers=h).json()["url"] for _ in range(3))
    c.put("/api/admin/content/certificates", json={"items": [{"file": used}]}, headers=h)
    c.post("/api/admin/projects", json={"slug": "a", "repo_name": "a", "title_tr": "a", "github_url": "x", "cover_image_url": cover}, headers=h)
    fresh = c.post("/api/admin/files", content=PDF, headers=h).json()["url"]
    assert c.get(unused).status_code == 200

    async def age():
        async with AsyncSessionLocal() as s:
            await s.execute(update(SiteFileDB).where(SiteFileDB.id != fresh.split("/")[3]).values(created_at=datetime(2020, 1, 1, tzinfo=timezone.utc)))
            await s.commit()
    c.portal.call(age)
    c.post("/api/admin/files", content=PDF, headers=h)
    assert [c.get(u).status_code for u in (used, cover, fresh, unused)] == [200, 200, 200, 404]


def test_messages(c):
    h = login(c)
    c.post("/api/contact", json={"name": "Ali", "email": "ali@example.com", "message": "Merhaba, iş teklifi"})
    m = c.get("/api/admin/messages").json()
    assert len(m) == 1 and m[0]["is_read"] is False
    url = f"/api/admin/messages/{m[0]['id']}"
    c.put(url, json={"is_read": True}, headers=h)
    assert c.get("/api/admin/messages").json()[0]["is_read"] is True
    c.delete(url, headers=h)
    assert c.get("/api/admin/messages").json() == [] and c.delete(url, headers=h).status_code == 404


def test_readme_source(c, monkeypatch):
    h = login(c)
    gh = FakeGitHub()
    gh.add("Repo", "# github")
    real = gs.pull_readme
    monkeypatch.setattr(gs, "pull_readme", lambda row: real(row, httpx.MockTransport(gh)))
    base = {"slug": "repo", "repo_name": "Repo", "title_tr": "R", "github_url": "x"}
    pid = c.post("/api/admin/projects", json=base, headers=h).json()["id"]
    ids = lambda: c.get("/api/admin/content").json()["manual_readmes"]  # noqa: E731
    url = f"/api/admin/projects/{pid}"
    assert ids() == []
    c.put(url, json={"title_tr": "R2"}, headers=h)
    assert ids() == []  # README'ye dokunmayan kayıt kilitlemez
    c.put(url, json={"readme_markdown": "# elle"}, headers=h)
    assert ids() == [pid]
    gh.broken = {"Repo"}
    assert c.put(url + "/readme-source", json={"manual": False}, headers=h).status_code == 502
    assert ids() == [pid] and c.get("/api/projects/repo").json()["readme_markdown"] == "# elle"
    gh.broken = set()
    r = c.put(url + "/readme-source", json={"manual": False}, headers=h).json()
    assert r == {"manual": False, "readme_markdown": "# github"} and ids() == []
    c.put(url + "/readme-source", json={"manual": True}, headers=h)
    assert ids() == [pid]
    c.delete(url, headers=h)
    assert ids() == []


def test_project_texts_belong_to_the_panel_after_a_full_save(c):
    h = login(c)
    base = {"slug": "repo", "repo_name": "Repo", "title_tr": "R", "github_url": "x"}
    made = c.post("/api/admin/projects", json={**base, "features_tr": [" bir ", "", "iki"]}, headers=h).json()
    assert (made["features_tr"], made["features_en"], made["own_texts"]) == (["bir", "iki"], [], True)
    url = f"/api/admin/projects/{made['id']}"

    # Eşitlemenin eklediği proje gibi: metinleri panelden kaydedilmemiş
    from app.core.database import AsyncSessionLocal
    from app.services import content

    async def as_synced():
        async with AsyncSessionLocal() as s:
            await content.set_extras(s, made["id"], {"features_tr": ["oto"], "own": False})
            await s.commit()
    c.portal.call(as_synced)
    assert c.put(url, json={"is_published": True}, headers=h).json()["own_texts"] is False  # yayın düğmesi metni sahiplenmez
    listed = c.get("/api/projects").json()[0]
    assert (listed["features_tr"], listed["own_texts"]) == (["oto"], False)
    c.put(url, json={"title_tr": "R", "features_tr": ["benim"], "features_en": ["mine"]}, headers=h)
    detail = c.get("/api/projects/repo").json()
    assert (detail["features_tr"], detail["features_en"], detail["own_texts"]) == (["benim"], ["mine"], True)

    # Silinen projenin maddeleri, aynı numarayı alan yeni projeye geçmez
    c.delete(url, headers=h)
    again = c.post("/api/admin/projects", json=base, headers=h).json()
    assert again["features_tr"] == []


def test_readme_taken_from_github_stays_automatic(c):
    h = login(c)
    base = {"repo_name": "Repo", "title_tr": "R", "github_url": "x", "readme_markdown": "# a"}
    by_hand = c.post("/api/admin/projects", json={**base, "slug": "a"}, headers=h).json()["id"]
    c.post("/api/admin/projects", json={**base, "slug": "b", "readme_from_github": True}, headers=h)
    assert c.get("/api/admin/content").json()["manual_readmes"] == [by_hand]


def test_form_is_filled_from_readme_or_github(c, monkeypatch):
    for url in ("/api/admin/projects/parse-readme", "/api/admin/projects/import-github-meta/Repo"):
        assert c.post(url, json={"markdown": "# a"}).status_code == 401
    h = login(c)
    assert c.post("/api/admin/projects/parse-readme", json={"markdown": "# a"}).status_code == 403

    gh = FakeGitHub()
    gh.add("Repo", "# Depo\n\n[Canlı Demo](https://depo.com)")
    gh.sites = {"https://depo.com": 200}
    for name in ("read_readme", "read_repo"):
        real = getattr(gs, name)
        monkeypatch.setattr(gs, name, lambda *a, real=real: real(*a, httpx.MockTransport(gh)))
    card = c.post("/api/admin/projects/parse-readme", json={"markdown": "# Depo\n\n[Canlı Demo](https://depo.com)", "repo_name": "Repo"}, headers=h).json()
    assert (card["title_tr"], card["demo_url"], card["demo_candidates"]) == ("Depo", "https://depo.com", [{"url": "https://depo.com", "status": "live"}])
    assert c.post("/api/admin/projects/import-github-meta/Repo", headers=h).json()["readme_markdown"].startswith("# Depo")
    assert c.post("/api/admin/projects/import-github-meta/Yok", headers=h).status_code == 404
    assert c.post("/api/admin/projects/import-github-meta/a%20b", headers=h).status_code == 422
    gh.list_status = 403
    assert c.post("/api/admin/projects/import-github-meta/Repo", headers=h).status_code == 502
    assert c.get("/api/admin/projects").json() == []  # hiçbir şey kaydedilmez


def test_panel_sections_match_the_form():
    """Formdaki her bölümü sunucu da tanımalı; yoksa kaydederken 404 döner."""
    import re
    from pathlib import Path
    from app.services import content
    schema = (Path(__file__).resolve().parents[2] / "src/lib/content/schema.ts").read_text(encoding="utf8")
    assert set(re.findall(r"^    key: '(\w+)'", schema, re.M)) == content.PUBLIC_KEYS


def test_message_is_mailed_to_the_owner(c, monkeypatch):
    from app.services import notify
    sent = []

    async def post(headers, body):
        sent.append((headers, body))
        return httpx.Response(status)

    monkeypatch.setattr(notify, "_post", post)
    form = {"name": "Ali\r\nBcc: x", "email": "Ali@example.com", "message": "Merhaba, iş teklifi"}

    monkeypatch.setattr(settings, "RESEND_API_KEY", None)
    assert c.post("/api/contact", json=form).status_code == 200 and sent == []

    monkeypatch.setattr(settings, "RESEND_API_KEY", " re_test\n")
    status = 200
    assert c.post("/api/contact", json=form).status_code == 200
    headers, body = sent[0]
    assert headers == {"Authorization": "Bearer re_test"}
    assert body["to"] == [settings.CONTACT_NOTIFY_EMAIL] and body["reply_to"] == "ali@example.com"
    assert body["subject"] == "Siteden yeni mesaj: Ali Bcc: x" and "Merhaba, iş teklifi" in body["text"]

    # Resend hata verse de bağlantı kopsa da mesaj kaydedilir ve form başarılı görünür
    status = 403
    assert c.post("/api/contact", json=form).json()["success"] is True

    async def broken(headers, body):
        raise httpx.ConnectError("x")

    monkeypatch.setattr(notify, "_post", broken)
    assert c.post("/api/contact", json=form).json()["success"] is True
    login(c)
    assert len(c.get("/api/admin/messages").json()) == 4
