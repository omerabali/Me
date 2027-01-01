"""
GitHub eşitlemesinin testleri: sahte GitHub + geçici SQLite. Ağa ve gerçek veritabanına çıkmaz, .env okumaz.
Çalıştırma: pip install pytest aiosqlite && python -m pytest backend/tests
"""
import asyncio
import base64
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
from app.models.db_models import ProjectDB, SiteMetricDB  # noqa: E402
from app.services import content  # noqa: E402
from app.services import github_sync as gs  # noqa: E402
from app.services import live_links  # noqa: E402

assert engine.url.get_backend_name() == "sqlite"


class FakeGitHub:
    def __init__(self):
        self.repos, self.readmes, self.calls = [], {}, []
        self.broken, self.api_broken = set(), set()  # README'si raw'dan / API'den alınamayan repolar
        self.list_status = 200
        self.bad_token = False
        self.sites = {}  # canlı adres -> durum kodu, yönlendirme adresi ya da hata
        self.prepared = None  # deploy.yml'in gece yayınladığı liste

    def add(self, name, readme="", pushed="2026-01-01T00:00:00Z", **extra):
        n = len(self.repos) + 1
        self.repos.append({
            "id": n, "name": name, "fork": False, "private": False, "created_at": f"2026-01-{n:02d}T00:00:00Z",
            "pushed_at": pushed, "html_url": f"https://github.com/someone/{name}", "description": None, "homepage": "",
            "language": "Python", "topics": [], "stargazers_count": 0, "forks_count": 0, **extra,
        })
        if readme:
            self.readmes[name] = readme if isinstance(readme, bytes) else readme.encode()

    def prepare_list(self, taken_at, owner="someone"):
        """.github/scripts/github-list.mjs'nin o an yazacağı dosya"""
        def readme(name):
            return base64.b64encode(self.readmes[name]).decode() if name in self.readmes else None
        repos = [{**r, "languages": ["Python", "HTML"], "readme": readme(r["name"])} for r in self.repos]
        self.prepared = {"taken_at": taken_at, "owner": owner, "repos": repos}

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
        if req.url.host == "api.github.com" and parts[-1] == "readme":
            if parts[2] in self.api_broken:
                return httpx.Response(403)
            body = self.readmes.get(parts[2])
            return httpx.Response(200, content=body) if body else httpx.Response(404)
        if parts[0] == "users":
            if self.list_status != 200:
                return httpx.Response(self.list_status)
            page = int(req.url.params["page"])
            return httpx.Response(200, json=self.repos[(page - 1) * 100: page * 100])
        if parts[-1] == "languages":
            return httpx.Response(200, json={"Python": 1, "HTML": 1})
        if req.url.host == "api.github.com" and parts[0] == "repos" and len(parts) == 3:
            if self.list_status != 200:
                return httpx.Response(self.list_status)
            repo = next((r for r in self.repos if r["name"] == parts[2]), None)
            return httpx.Response(200, json=repo) if repo else httpx.Response(404)
        if str(req.url) == "https://someone.github.io/Me/github.json":
            return httpx.Response(200, json=self.prepared) if self.prepared else httpx.Response(404)
        if req.url.host not in ("api.github.com", "raw.githubusercontent.com"):
            assert "authorization" not in req.headers  # anahtar başka siteye gitmez
            answer = self.sites.get(str(req.url).rstrip("/"))
            if answer is None:
                raise httpx.ConnectError("böyle bir adres yok")
            if isinstance(answer, str):
                return httpx.Response(307, headers={"location": answer})
            if answer == 0:
                raise httpx.ReadTimeout("uyuyor")
            return httpx.Response(answer)
        return httpx.Response(404)


@pytest.fixture
def world():
    async def reset():
        async with engine.begin() as c:
            await c.run_sync(Base.metadata.drop_all)
            await c.run_sync(Base.metadata.create_all)

    asyncio.run(reset())
    gs._next_check, gs._rejected_token = gs._EPOCH, None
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
    assert (new.slug, new.title_tr, new.sort_order, new.is_published, new.tags) == ("yeni_repo", "Yeni Proje", 2, True, ["Python", "HTML"])
    assert new.description_tr == "Bu proje gelen e-postaları okuyup otel odası ayırır."


def test_newest_projects_come_first(world):
    seed(sort_order=1)
    for name in ("Eski", "ikinci", "ucuncu"):
        world.add(name, f"# {name}")
    sync(world)
    order = lambda: [p.repo_name for p in sorted(db().values(), key=lambda p: p.sort_order)]  # noqa: E731
    assert order() == ["ucuncu", "ikinci", "Eski"]
    world.add("dorduncu", "# dorduncu")
    sync(world)
    assert order() == ["dorduncu", "ucuncu", "ikinci", "Eski"]


def test_projects_added_to_the_end_before_are_moved_up_once(world):
    async def go(fn):
        try:
            async with AsyncSessionLocal() as s:
                await fn(s)
                await s.commit()
        finally:
            await engine.dispose()

    async def old_state(s):
        row = (await s.execute(select(SiteMetricDB).where(SiteMetricDB.metric_key == "github_sync"))).scalar_one()
        row.metric_value = {k: v for k, v in row.metric_value.items() if k != "newest_first"}

    def place(**orders):
        async def fn(s):
            for p in (await s.execute(select(ProjectDB))).scalars():
                p.sort_order = orders[p.repo_name]
        asyncio.run(go(fn))

    order = lambda: [p.repo_name for p in sorted(db().values(), key=lambda p: p.sort_order)]  # noqa: E731
    seed(sort_order=5)
    for name in ("Eski", "ortada", "a", "b"):
        world.add(name, f"# {name}")
    sync(world)
    place(Eski=5, ortada=2, a=6, b=7)  # "ortada" panelden yukarı taşınmış
    asyncio.run(go(old_state))
    sync(world)
    assert order() == ["b", "a", "ortada", "Eski"]
    place(Eski=1, ortada=2, a=3, b=4)  # sonradan panelde verilen sıra bozulmaz
    sync(world)
    assert order() == ["Eski", "ortada", "a", "b"]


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


def test_missing_final_newline_is_not_a_hand_edit(world):
    edited = datetime(2026, 6, 1, tzinfo=timezone.utc)
    seed(readme_markdown="# ayni", readme_updated_at=edited)
    world.add("Eski", "# ayni\n")
    assert sync(world)["kept"] == [] and manual() == set()
    world.readmes["Eski"], world.repos[0]["pushed_at"] = b"# yeni\n", "2026-07-01T00:00:00Z"
    assert sync(world)["updated"] == ["Eski"] and db()["Eski"].readme_markdown == "# yeni\n"


def test_readmes_stuck_by_a_missing_final_newline_are_released(world):
    names = ("Degisen", "Ayni", "Elle", "Sabit")
    for name in names:
        world.add(name, f"# {name}\n")
    sync(world)
    ids = {name: p.id for name, p in db().items()}

    def old_state(rows, s):  # eski sürümün bıraktığı hal
        rows["Degisen"].readme_markdown, rows["Ayni"].readme_markdown = "# Degisen", "# Ayni"
        rows["Elle"].readme_markdown = "# kısaltılmış"
    db(old_state)
    put(content.MANUAL_KEY, sorted(ids.values()))
    for i in (0, 2, 3):
        world.readmes[names[i]], world.repos[i]["pushed_at"] = f"# {names[i]} 2\n".encode(), "2026-07-01T00:00:00Z"

    # README alınamazsa hiçbir şey değişmez, sonraki eşitlemede yeniden denenir
    world.broken = {"Degisen", "Ayni"}
    assert sorted(sync(world)["failed"]) == ["Ayni", "Degisen"]
    assert manual() == set(ids.values()) and db()["Degisen"].readme_markdown == "# Degisen"

    world.broken = set()
    assert sorted(sync(world)["updated"]) == ["Ayni", "Degisen"]
    p = db()
    assert (p["Degisen"].readme_markdown, p["Ayni"].readme_markdown) == ("# Degisen 2\n", "# Ayni\n")
    # Gerçekten elle yazılan ve panelden "elle yönet" denmiş olan korunur
    assert (p["Elle"].readme_markdown, p["Sabit"].readme_markdown) == ("# kısaltılmış", "# Sabit\n")
    assert manual() == {ids["Elle"], ids["Sabit"]}
    assert sync(world)["updated"] == []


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
    assert sum(u.endswith("/languages") for u in world.calls) == 1  # reddedilen anahtar yeniden gönderilmez


def test_with_a_token_readmes_come_from_the_api(world):
    settings.GITHUB_TOKEN = " anahtar\n"  # Render'a yapıştırırken boşluk karışabilir
    world.add("A", "# a\n\n[Canlı Demo](https://a.vercel.app)")
    world.add("Yok")
    world.sites = {"https://a.vercel.app": 200}
    r = sync(world)
    assert (r["added"], r["failed"]) == (["A", "Yok"], [])
    assert db()["A"].demo_url == "https://a.vercel.app"
    assert not any("raw.githubusercontent.com" in u for u in world.calls)
    # API o an README'yi vermezse raw'dan alınır; ikisi de vermezse sitedeki kalır
    world.readmes["A"], world.repos[0]["pushed_at"], world.api_broken = b"# a2", "2026-02-01T00:00:00Z", {"A", "Yok"}
    world.repos[1]["pushed_at"] = "2026-02-01T00:00:00Z"
    r = sync(world)
    assert (r["updated"], r["failed"]) == (["A"], ["Yok"]) and db()["A"].readme_markdown == "# a2"


def test_prepared_list_is_used_when_github_refuses_the_server(world):
    seed(readme_markdown="# eski")
    world.add("Eski", "# yeni")
    world.add("Otel", FIRST + "\n[Canlı Demo](https://otel.vercel.app)")
    world.add("Notlar")
    world.sites = {"https://otel.vercel.app": 200}
    world.list_status = 403
    assert "okunamadı" in sync(world)["error"] and list(db()) == ["Eski"]  # liste daha yok
    world.prepare_list("2026-12-31T00:19:05.123Z")
    world.calls.clear()
    r = sync(world)
    assert (r["ok"], r["added"], r["updated"], r["failed"]) == (True, ["Otel", "Notlar"], ["Eski"], [])
    assert r["list_time"] == "2026-12-31T00:19:05.123000+00:00"
    p = db()
    assert (p["Otel"].title_tr, p["Otel"].demo_url, p["Notlar"].readme_markdown) == ("Otel Botu", "https://otel.vercel.app", None)
    assert p["Eski"].readme_markdown == "# yeni" and read_extras(p["Otel"].id)["features_tr"] == ["E-posta okuma", "Taslak yazma"]
    assert [u.split("?")[0] for u in world.calls if "github" in u] == ["https://api.github.com/users/someone/repos", "https://someone.github.io/Me/github.json"]


def test_older_list_never_undoes_what_was_seen_live(world):
    world.add("A", "# bir")
    world.prepare_list((gs._now() - timedelta(hours=1)).isoformat())
    world.readmes["A"], world.repos[0]["pushed_at"] = b"# iki", "2026-02-01T00:00:00Z"
    world.add("B", "# b")
    live = sync(world)
    assert live["added"] == ["A", "B"] and "list_time" not in live
    world.list_status = 403
    r = sync(world)  # panelden "Şimdi eşitle"
    assert r["ok"] and "added" not in r and "list_time" in r
    p = db()
    assert p["A"].readme_markdown == "# iki" and p["B"].is_published

    async def last():
        out = await gs.last_result()
        await engine.dispose()
        return out
    assert asyncio.run(last()) == live
    world.repos.pop()
    world.prepare_list((gs._now() + timedelta(minutes=1)).isoformat())
    assert sync(world)["hidden"] == ["B"]


def test_list_is_read_once_a_day(world, monkeypatch):
    world.add("A", "# a")
    world.list_status = 403
    world.prepare_list("2026-12-31T00:19:00Z")
    now = datetime(2026, 12, 31, 0, 21, tzinfo=timezone.utc)
    monkeypatch.setattr(gs, "_now", lambda: now)
    assert sync(world, force=False)["added"] == ["A"]
    now += timedelta(hours=22)
    assert sync(world, force=False) is None
    now += timedelta(hours=1, minutes=40)  # 00:01, yeni liste daha hazır değil
    assert "added" not in sync(world, force=False)
    assert sync(world, force=False) is None
    world.add("B", "# b")
    world.prepare_list("2027-01-01T00:20:00Z")
    now += timedelta(minutes=31)
    assert sync(world, force=False)["added"] == ["B"]


def test_panel_buttons_read_the_prepared_list_too(world):
    world.add("Otel", FIRST)
    world.prepare_list("2026-12-31T00:19:00Z")
    world.list_status, world.broken = 403, {"Otel"}

    def run(call):
        async def go():
            try:
                return await call(httpx.MockTransport(world))
            finally:
                await engine.dispose()
        return asyncio.run(go())
    card = run(lambda t: gs.read_repo("otel", t))
    assert (card["repo_name"], card["title_tr"], card["readme_markdown"]) == ("Otel", "Otel Botu", FIRST)
    assert run(lambda t: gs.pull_readme(ProjectDB(repo_name="Otel"), t)) == FIRST
    with pytest.raises(RuntimeError, match="README'sini yapıştır"):
        run(lambda t: gs.read_repo("bugun-acilan", t))
    world.prepare_list("2026-12-31T00:19:00Z", owner="baskasi")  # başka hesabın listesi okunmaz
    with pytest.raises(RuntimeError):
        run(lambda t: gs.read_repo("Otel", t))


def test_readme_encodings():
    text = "# Şğüİ ı"
    assert gs.decode_readme(text.encode("utf-16")) == text
    assert gs.decode_readme(text.encode("utf-8-sig")) == text
    assert gs.decode_readme(text.encode("cp1254")) == text
    assert gs.decode_readme(b"a\r\nb\x00") == "a\nb"


LINK = "# Uygulama\n\n[Canlı Demo](https://uygulama.vercel.app)\n"


def test_live_link_is_found_for_new_and_existing_projects(world):
    seed()
    seed(slug="b", repo_name="B", demo_url="https://benim-sitem.com")
    world.add("Eski", LINK)
    world.add("B", LINK)
    world.add("Yeni", "# y", homepage="yeni.com")
    world.add("Olu", "[Canlı Demo](https://yok.com)")
    world.add("Sayfa", "# s", has_pages=True)
    world.sites = {"https://uygulama.vercel.app": 200, "https://yeni.com": 200, "https://someone.github.io/Sayfa": 200, "https://benim-sitem.com": 404}
    r = sync(world)
    p = db()
    assert p["Eski"].demo_url == "https://uygulama.vercel.app"
    assert p["B"].demo_url == "https://benim-sitem.com"  # panelden yazılmış
    assert p["Yeni"].demo_url == "https://yeni.com" and p["Olu"].demo_url is None
    assert p["Sayfa"].demo_url == "https://someone.github.io/Sayfa/"
    assert (r["linked"], r["dead_links"]) == (["Eski"], ["B"])


def test_live_link_follows_github_but_never_the_panels_choice(world):
    world.add("A", LINK)
    world.sites = {"https://uygulama.vercel.app": 200, "https://yeni.com": 200}
    sync(world)
    # README'de değişti
    world.readmes["A"], world.repos[0]["pushed_at"] = b"[Live Demo](https://yeni.com)", "2026-02-01T00:00:00Z"
    sync(world)
    assert db()["A"].demo_url == "https://yeni.com"
    # Site geçici olarak kapalı: link kalır
    world.sites["https://yeni.com"] = 503
    sync(world)
    assert db()["A"].demo_url == "https://yeni.com"
    # Panelden silindi: geri gelmez
    world.sites["https://yeni.com"] = 200
    db(lambda rows, s: setattr(rows["A"], "demo_url", None))
    sync(world)
    assert db()["A"].demo_url is None
    # Repo başka bir adrese taşındı: yeni link gelir, README'den kalkınca silinir
    world.repos[0]["homepage"] = "https://uygulama.vercel.app"
    sync(world)
    assert db()["A"].demo_url == "https://uygulama.vercel.app"
    world.repos[0].update(homepage="", pushed_at="2026-03-01T00:00:00Z")
    world.readmes["A"] = b"# link yok"
    sync(world)
    assert db()["A"].demo_url is None


def test_live_link_check():
    sites = FakeGitHub()
    sites.sites = {
        "https://acik.com": 200, "https://yasak.com": 403, "https://uyuyan.com": 0, "https://bozuk.com": 502, "https://yok.com": 404,
        "https://duvar.vercel.app": "https://vercel.com/login?next=x", "https://tasindi.com": "https://acik.com/", "https://ice.com": "http://localhost:3000",
        "https://dongu.com": "https://dongu.com/",
    }

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(sites)) as c:
            return await live_links.check_all([*sites.sites, "https://hicyok.com"], c, resolve=False)
    got = asyncio.run(go())
    assert {k.split("//")[1].split(".")[0] for k, v in got.items() if v == "live"} == {"acik", "yasak", "tasindi", "dongu"}
    assert {k.split("//")[1].split(".")[0] for k, v in got.items() if v == "unknown"} == {"uyuyan", "bozuk"}


def test_own_network_addresses_are_never_opened():
    assert asyncio.run(live_links._resolves_publicly("localhost")) is False


def test_new_project_card_is_filled_from_an_english_readme(world):
    world.add("cool_app", """<h1 align="center">Cool App</h1>
<img src="docs/screenshot.png" width="800">

A web application that helps small hotels answer their guests faster.

## Features
- **Inbox:** reads incoming mail
- Drafts answers
""", description="typescript react")
    sync(world)
    p = db()["cool_app"]
    assert (p.title_tr, p.description_tr) == ("Cool App", "A web application that helps small hotels answer their guests faster.")
    assert p.description_en == p.description_tr
    assert p.cover_image_url == "https://raw.githubusercontent.com/someone/cool_app/HEAD/docs/screenshot.png"

    async def read():
        async with AsyncSessionLocal() as s:
            out = content.extra_fields(await content.extras(s), p.id)
        await engine.dispose()
        return out
    assert asyncio.run(read()) == {"features_tr": ["Inbox: reads incoming mail", "Drafts answers"], "features_en": ["Inbox: reads incoming mail", "Drafts answers"], "own_texts": False}


def read_extras(project_id):
    async def go():
        async with AsyncSessionLocal() as s:
            out = content.extra_fields(await content.extras(s), project_id)
        await engine.dispose()
        return out
    return asyncio.run(go())


def push(world, readme, day):
    world.readmes["Otel"], world.repos[0]["pushed_at"] = readme.encode(), f"2026-02-{day:02}T00:00:00Z"


FIRST = "# Otel Botu\n\nBu uygulama otel misafirlerinin e-postalarını okuyup yanıt taslağı hazırlar.\n\n## Özellikler\n- E-posta okuma\n- Taslak yazma\n"
SECOND = "# Otel Asistanı\n\nBu uygulama misafir mesajlarını tek ekranda toplar ve saniyeler içinde yanıtlar.\n\n## Özellikler\n- Tek gelen kutusu\n- Hazır yanıtlar\n"


def test_empty_repo_waits_and_card_follows_the_readme(world):
    world.add("Otel", None, size=0)
    sync(world)
    assert db() == {}  # içi boş repo siteye çıkmaz
    # Önce README'siz kod gelir, README sonradan yazılır
    world.repos[0].update(size=12, pushed_at="2026-01-15T00:00:00Z")
    sync(world)
    p = db()["Otel"]
    assert (p.title_tr, p.description_tr) == ("Otel", None)
    push(world, FIRST, 1)
    sync(world)
    p = db()["Otel"]
    assert p.title_tr == "Otel Botu" and p.description_tr.startswith("Bu uygulama otel")
    assert read_extras(p.id)["features_tr"] == ["E-posta okuma", "Taslak yazma"]
    # Panelde değiştirilen alan kalır, diğerleri README'yi izler
    db(lambda rows, s: setattr(rows["Otel"], "title_tr", "Benim adım"))
    push(world, SECOND, 2)
    sync(world)
    p = db()["Otel"]
    assert p.title_tr == "Benim adım" and p.description_tr.startswith("Bu uygulama misafir")
    # README repodan silinirse kart ve README son haliyle kalır
    del world.readmes["Otel"]
    world.repos[0]["pushed_at"] = "2026-02-02T12:00:00Z"
    sync(world)
    q = db()["Otel"]
    assert (q.title_tr, q.description_tr, q.readme_markdown) == (p.title_tr, p.description_tr, SECOND)
    # Panelden kaydedilen projenin metinlerine bir daha dokunulmaz, README'si güncellenir
    db(lambda rows, s: content.set_extras(s, p.id, {"features_tr": ["benim"], "features_en": [], "own": True}))
    push(world, FIRST, 3)
    sync(world)
    q = db()["Otel"]
    assert (q.title_tr, q.description_tr) == ("Benim adım", p.description_tr) and q.readme_markdown == FIRST
    assert read_extras(p.id)["features_tr"] == ["benim"]


def test_several_hand_edited_readmes_are_all_kept_on_the_first_sync(world):
    for n in range(3):
        seed(slug=f"p{n}", repo_name=f"P{n}", readme_markdown=f"# elle {n}", readme_updated_at=datetime(2026, 6, 1, tzinfo=timezone.utc))
        world.add(f"P{n}", f"# uzun {n}")
    r = sync(world)
    assert r["ok"] and r["kept"] == ["P0", "P1", "P2"]
    assert manual() == {p.id for p in db().values()}


def test_cards_changed_on_the_same_day_do_not_overwrite_each_other(world):
    world.add("Bir", FIRST)
    world.add("Iki", FIRST)
    sync(world)
    for repo in world.repos:
        world.readmes[repo["name"]], repo["pushed_at"] = SECOND.encode(), "2026-03-01T00:00:00Z"
    sync(world)
    for p in db().values():
        assert read_extras(p.id)["features_tr"] == ["Tek gelen kutusu", "Hazır yanıtlar"]


def test_card_never_changes_for_projects_that_were_already_on_the_site(world):
    seed(readme_markdown="# eski")
    world.add("Eski", FIRST)
    sync(world)
    world.readmes["Eski"], world.repos[0]["pushed_at"] = SECOND.encode(), "2026-03-01T00:00:00Z"
    sync(world)
    p = db()["Eski"]
    assert (p.title_tr, p.description_tr, p.tags) == ("Benim başlığım", "Benim açıklamam", ["A"])
    assert p.readme_markdown == SECOND


def test_panel_form_is_filled_from_github(world):
    world.add("Otel", FIRST + "\n[Canlı Demo](https://otel.vercel.app) [Yedek](https://otel.com)", homepage="https://duvar.vercel.app")
    world.sites = {"https://duvar.vercel.app": "https://vercel.com/login", "https://otel.vercel.app": 200}

    async def go(name):
        return await gs.read_repo(name, httpx.MockTransport(world))
    card = asyncio.run(go("Otel"))
    assert card["demo_url"] == "https://otel.vercel.app"
    assert card["demo_candidates"][0] == {"url": "https://duvar.vercel.app", "status": "dead"}
    assert (card["title_tr"], card["repo_name"], card["features_tr"]) == ("Otel Botu", "Otel", ["E-posta okuma", "Taslak yazma"])
    assert card["readme_markdown"].startswith("# Otel Botu")
    assert asyncio.run(go("yok")) is None
    world.list_status = 403
    with pytest.raises(RuntimeError):
        asyncio.run(go("Otel"))


def test_pasted_readme_fills_the_form(world):
    world.sites = {"https://otel.vercel.app": 200}

    async def go(md):
        return await gs.read_readme(md, "Otel", httpx.MockTransport(world))
    card = asyncio.run(go("[Canlı Demo](https://otel.vercel.app)\n\n" + FIRST))
    assert (card["title_tr"], card["demo_url"]) == ("Otel Botu", "https://otel.vercel.app")
    assert asyncio.run(go("sadece bir not"))["title_tr"] is None


def test_account_comes_from_the_github_link_in_the_panel(world):
    world.add("Bir", "# bir")
    sync(world)
    assert f"/users/{settings.GITHUB_OWNER}/repos" in world.calls[0]
    # Hesabın adı değişti: repo numaraları aynı
    put("contact", {"fields": {"site.github": "https://github.com/yeni-ad/"}})
    world.calls.clear()
    world.repos[0]["pushed_at"] = "2026-04-01T00:00:00Z"
    assert sync(world)["ok"]
    assert "/users/yeni-ad/repos" in world.calls[0] and any("/yeni-ad/Bir/" in u for u in world.calls)
    # Link yanlış yazıldı: başkasının repoları siteye girmez
    world.repos[0].update(id=999, name="Yabanci")
    r = sync(world)
    assert (r["ok"], list(db())) == (False, ["Bir"]) and "GitHub adresini düzelt" in r["error"]
    world.list_status = 404
    assert "diye bir hesap yok" in sync(world)["error"]
    # Hesap adresi olmayan link: sunucu ayarındaki hesap
    put("contact", {"fields": {"site.github": "https://github.com/yeni-ad/repo"}})
    world.calls.clear()
    sync(world)
    assert f"/users/{settings.GITHUB_OWNER}/repos" in world.calls[0]
