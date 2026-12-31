"""
GitHub eşitlemesinin testleri: sahte GitHub + geçici SQLite. Ağa ve gerçek veritabanına çıkmaz, .env okumaz.
Çalıştırma: pip install pytest aiosqlite && python -m pytest backend/tests
"""
import asyncio
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

_TMP = tempfile.mkdtemp()
os.chdir(_TMP)  # ayarlar .env dosyasını çalışma klasöründe arar
os.environ.update(
    ENVIRONMENT="development",
    DATABASE_URL=f"sqlite+aiosqlite:///{Path(_TMP, 'test.sqlite').as_posix()}",
    NEON_DATABASE_URL="",
    GITHUB_TOKEN="",
    GITHUB_OWNER="someone",
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import AsyncSessionLocal, Base, engine  # noqa: E402
from app.models.db_models import ProjectDB  # noqa: E402
from app.services import content  # noqa: E402
from app.services import github_sync as gs  # noqa: E402
from app.services.readme_meta import extract_description, extract_title, guess_category  # noqa: E402

assert engine.url.get_backend_name() == "sqlite"


class FakeGitHub:
    def __init__(self):
        self.repos, self.readmes, self.broken, self.calls = [], {}, set(), []
        self.list_status = 200
        self.bad_token = False

    def add(self, name, readme="", pushed="2026-01-01T00:00:00Z", **extra):
        n = len(self.repos) + 1
        self.repos.append({
            "id": n, "name": name, "fork": False, "private": False, "created_at": f"2026-01-{n:02d}T00:00:00Z",
            "pushed_at": pushed, "html_url": f"https://github.com/someone/{name}", "description": None, "homepage": "",
            "language": "Python", "topics": [], "stargazers_count": 0, "forks_count": 0, **extra,
        })
        if readme:
            self.readmes[name] = readme if isinstance(readme, bytes) else readme.encode()

    def __call__(self, req):
        self.calls.append(str(req.url))
        if self.bad_token and "authorization" in req.headers:
            return httpx.Response(401)
        parts = req.url.path.strip("/").split("/")
        if req.url.host == "raw.githubusercontent.com":
            if parts[1] in self.broken:
                return httpx.Response(403)
            body = self.readmes.get(parts[1])
            return httpx.Response(200, content=body) if body else httpx.Response(404)
        if parts[0] == "users":
            if self.list_status != 200:
                return httpx.Response(self.list_status)
            page = int(req.url.params["page"])
            return httpx.Response(200, json=self.repos[(page - 1) * 100: page * 100])
        if parts[-1] == "languages":
            return httpx.Response(200, json={"Python": 1, "HTML": 1})
        return httpx.Response(404)


@pytest.fixture
def world():
    async def reset():
        async with engine.begin() as c:
            await c.run_sync(Base.metadata.drop_all)
            await c.run_sync(Base.metadata.create_all)

    asyncio.run(reset())
    gs._next_check = gs._EPOCH
    settings.GITHUB_TOKEN = ""
    return FakeGitHub()


def sync(gh, force=True):
    async def go():
        try:
            return await gs.sync_now(force=force, transport=httpx.MockTransport(gh))
        finally:
            await engine.dispose()
    return asyncio.run(go())


def db(fn=None):
    """Projeleri repo adına göre döndürür; fn verilirse önce onları değiştirir."""
    async def go():
        async with AsyncSessionLocal() as s:
            rows = {p.repo_name: p for p in (await s.execute(select(ProjectDB))).scalars()}
            if fn:
                out = fn(rows, s)
                if asyncio.iscoroutine(out):
                    await out
                await s.commit()
        await engine.dispose()
        return rows
    return asyncio.run(go())


def seed(**kw):
    base = dict(slug="eski", repo_name="Eski", title_tr="Benim başlığım", description_tr="Benim açıklamam", github_url="x", tags=["A"], sort_order=3, is_published=True)
    db(lambda rows, s: s.add(ProjectDB(**{**base, **kw})))


def put(key, value):
    async def go():
        async with AsyncSessionLocal() as s:
            await content.set_value(s, key, value)
            await s.commit()
        await engine.dispose()
    asyncio.run(go())


def manual():
    async def go():
        async with AsyncSessionLocal() as s:
            out = await content.manual_ids(s)
        await engine.dispose()
        return out
    return asyncio.run(go())


def test_new_repo_is_published_and_existing_texts_survive(world):
    seed(readme_markdown="# eski")
    world.add("Eski", "# yeni", stargazers_count=4)
    world.add("Yeni_Repo", "# 🚀 Yeni **Proje**\n\nBu proje gelen e-postaları okuyup otel odası ayırır.")
    world.add("catal", "# x", fork=True)
    r = sync(world)
    assert (r["added"], r["updated"]) == (["Yeni_Repo"], ["Eski"])
    p = db()
    assert set(p) == {"Eski", "Yeni_Repo"}
    old, new = p["Eski"], p["Yeni_Repo"]
    assert (old.title_tr, old.description_tr, old.tags, old.sort_order, old.stars) == ("Benim başlığım", "Benim açıklamam", ["A"], 3, 4)
    assert old.readme_markdown == "# yeni"
    assert (new.slug, new.title_tr, new.sort_order, new.is_published, new.tags) == ("yeni_repo", "Yeni Proje", 4, True, ["Python", "HTML"])
    assert new.description_tr == "Bu proje gelen e-postaları okuyup otel odası ayırır."


def test_readme_failure_never_erases_the_stored_one_and_is_retried(world):
    seed(readme_markdown="# sağlam")
    world.add("Eski", "# yeni")
    world.add("Yeni", "# y")
    world.broken = {"Eski", "Yeni"}
    r = sync(world)
    assert sorted(r["failed"]) == ["Eski", "Yeni"]
    assert db()["Eski"].readme_markdown == "# sağlam" and "Yeni" not in db()
    assert gs._next_check < gs._now() + timedelta(hours=1)
    world.broken = set()
    r = sync(world)
    assert (r["updated"], r["added"]) == (["Eski"], ["Yeni"])


def test_missing_readme_keeps_the_stored_one(world):
    seed(readme_markdown="# elde")
    world.add("Eski")
    sync(world)
    assert db()["Eski"].readme_markdown == "# elde"


@pytest.mark.parametrize("status", [403, 500])
def test_github_down_changes_nothing(world, status, monkeypatch):
    async def no_wait(_):
        pass
    monkeypatch.setattr(gs.asyncio, "sleep", no_wait)
    seed(readme_markdown="# elde")
    world.list_status = status
    r = sync(world)
    assert r["ok"] is False and ("sınırı" in r["error"]) == (status == 403)
    assert db()["Eski"].is_published and db()["Eski"].readme_markdown == "# elde"
    world.list_status = 200
    world.add("Eski", "# yeni")
    assert sync(world)["ok"]


def test_unchanged_repos_are_not_downloaded_again(world):
    for i in range(130):
        world.add(f"r{i}", "# r", created_at="2026-01-01T00:00:00Z")
    assert len(sync(world)["added"]) == 130
    world.calls.clear()
    sync(world)
    assert len(world.calls) == 2  # yalnızca iki sayfalık liste


def test_manual_readme_is_never_touched_until_it_is_released(world):
    world.add("A", "# bir")
    sync(world)
    db(lambda rows, s: setattr(rows["A"], "readme_markdown", "# elle"))
    put(content.MANUAL_KEY, [db()["A"].id])
    world.readmes["A"], world.repos[0]["pushed_at"] = b"# iki", "2026-02-01T00:00:00Z"
    sync(world)
    assert db()["A"].readme_markdown == "# elle"
    db(lambda rows, s: setattr(rows["A"], "readme_markdown", None))
    put(content.MANUAL_KEY, [])
    assert sync(world)["updated"] == ["A"] and db()["A"].readme_markdown == "# iki"
    world.readmes["A"], world.repos[0]["pushed_at"] = b"# uc", "2026-03-01T00:00:00Z"
    assert sync(world)["updated"] == ["A"]


def test_readme_pasted_from_github_is_not_manual(world):
    seed(readme_markdown="# ayni")
    put(content.MANUAL_KEY, [db()["Eski"].id])
    world.add("Eski", "# ayni")
    sync(world)
    assert manual() == set()


def test_settings_pause_the_daily_sync_and_hold_new_repos_as_drafts(world):
    world.add("A", "# a")
    put(content.GITHUB_KEY, {"auto": False, "new_repos": "draft"})
    assert sync(world, force=False) is None and not world.calls
    assert sync(world, force=True)["added"] == ["A"]
    assert db()["A"].is_published is False


def test_deleted_project_can_be_added_back_by_hand(world):
    world.add("A", "# a")
    sync(world)

    async def remove(rows, s):
        await s.delete(rows["A"])
    db(remove)
    seed(repo_name="A", slug="a", readme_markdown=None)
    world.repos[0]["pushed_at"] = "2026-04-01T00:00:00Z"
    assert sync(world)["updated"] == ["A"]


def test_first_sync_keeps_a_readme_edited_after_the_last_push(world):
    edited = datetime(2026, 6, 1, tzinfo=timezone.utc)
    seed(readme_markdown="# kısaltılmış", readme_updated_at=edited)
    seed(slug="b", repo_name="B", readme_markdown="# eski", readme_updated_at=edited)
    world.add("Eski", "# uzun")
    world.add("B", "# yeni", pushed="2026-07-01T00:00:00Z")
    r = sync(world)
    assert (r["kept"], r["updated"]) == (["Eski"], ["B"])
    assert manual() == {db()["Eski"].id}
    assert sync(world)["kept"] == [] and db()["Eski"].readme_markdown == "# kısaltılmış"
    db(lambda rows, s: setattr(rows["Eski"], "readme_markdown", None))
    put(content.MANUAL_KEY, [])
    assert sync(world)["updated"] == ["Eski"] and db()["Eski"].readme_markdown == "# uzun"


def test_drafts_stay_drafts_and_deleted_projects_do_not_return(world):
    world.add("Taslak", "# t")
    world.add("Silinen", "# s")
    sync(world)

    async def change(rows, s):
        rows["Taslak"].is_published = False
        await s.delete(rows["Silinen"])
    db(change)
    for repo in world.repos:
        repo["pushed_at"] = "2026-05-01T00:00:00Z"
    assert sync(world)["added"] == []
    assert list(db()) == ["Taslak"] and db()["Taslak"].is_published is False


def test_rename_keeps_the_project_and_private_repo_is_unpublished(world):
    world.add("Once", "# o")
    world.add("Gizli", "# g")
    sync(world)
    pid = db()["Once"].id
    world.repos[0].update(name="Sonra", html_url="https://github.com/someone/Sonra")
    world.repos.pop()
    assert sync(world)["hidden"] == ["Gizli"]
    p = db()
    assert p["Sonra"].id == pid and p["Sonra"].slug == "once" and p["Gizli"].is_published is False


def test_many_repos_vanishing_at_once_is_not_trusted(world):
    for i in range(8):
        world.add(f"r{i}", "# r")
    sync(world)
    world.repos = world.repos[:1]
    assert sync(world)["hidden"] == [] and all(p.is_published for p in db().values())


def test_runs_once_a_day(world, monkeypatch):
    world.add("A", "# a")
    now = datetime(2026, 12, 31, 14, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(gs, "_now", lambda: now)
    assert sync(world, force=False)
    now += timedelta(hours=9)
    assert sync(world, force=False) is None
    now += timedelta(hours=1, minutes=1)  # gün değişti
    assert sync(world, force=False)
    assert sync(world, force=True)  # "Şimdi eşitle" gün içinde de çalışır


def test_two_at_once_run_only_once_and_a_crashed_run_is_retried(world, monkeypatch):
    world.add("A", "# a")

    async def go():
        t = httpx.MockTransport(world)
        out = await asyncio.gather(gs.sync_now(transport=t), gs.sync_now(transport=t), return_exceptions=True)
        await engine.dispose()
        return out
    out = asyncio.run(go())
    assert sum(isinstance(r, dict) for r in out) == 1 and len(db()) == 1

    now = gs._now() + timedelta(days=2)
    monkeypatch.setattr(gs, "_now", lambda: now)

    async def crash():
        await gs._claim(False)  # sunucu eşitleme sırasında kapandı
        with pytest.raises(gs.SyncBusy):
            await gs._claim(True)
        await engine.dispose()
    asyncio.run(crash())
    now += timedelta(minutes=11)
    assert sync(world, force=False)


def test_expired_token_falls_back_to_anonymous(world):
    world.add("A", "# a")
    world.bad_token, settings.GITHUB_TOKEN = True, "expired"
    assert sync(world)["added"] == ["A"]


def test_readme_encodings():
    text = "# Şğüİ ı"
    assert gs.decode_readme(text.encode("utf-16")) == text
    assert gs.decode_readme(text.encode("utf-8-sig")) == text
    assert gs.decode_readme(text.encode("cp1254")) == text
    assert gs.decode_readme(b"a\r\nb\x00") == "a\nb"


def test_readme_meta():
    md = "![rozet](x)\n```sh\n# yorum\n```\n# [Ad](u) ✨\n\nDers: Web Programlama, bu satır uzun bir künye satırıdır.\n\nBu uygulama kuaför randevularını tek yerden yönetir ve hatırlatır."
    assert extract_title(md) == "Ad"
    assert extract_description(md).startswith("Bu uygulama")
    assert extract_title(None) is None and extract_description("# a\n\nkısa") is None
    assert guess_category("PyTorch ile sınıflandırma", ["Python"]) == "ai-ml"
    assert guess_category("", ["Dart"]) == "mobile"
    assert guess_category(None, ["TypeScript"]) == "web-cloud"
    assert guess_category(None, ["Java"]) == "software-algo"
