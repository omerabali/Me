"""
GitHub -> veritabanı eşitlemesi (günde bir kez).

- Tetikleme: gün değişince siteye gelen ilk proje isteği. Ziyaretçi yoksa .github/workflows/github-sync.yml aynı isteği atar.
- README'ler raw.githubusercontent.com'dan alınır; GitHub API'sinin saatlik sınırına (anahtarsız 60) sayılmaz.
- README alınamazsa sitedeki olduğu gibi kalır, sonraki eşitlemede yeniden denenir. Üzerine asla boş yazılmaz.
- Mevcut projenin başlığına, açıklamasına, etiketlerine, sırasına ve yayın durumuna dokunulmaz.
- README'si elle yönetilen projelere (content.MANUAL_KEY) dokunulmaz; panelde README boşaltılırsa yeniden GitHub'dan dolar.
- Otomatik eşitleme ve yeni repoların yayın durumu panelden ayarlanır (content.GITHUB_KEY).
"""
import asyncio
import hashlib
import logging
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.text import normalize_markdown, slugify
from app.models.db_models import ProjectDB, SiteMetricDB
from app.services import content
from app.services.readme_meta import extract_description, extract_title, guess_category

logger = logging.getLogger(__name__)

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
STATE_KEY = "github_sync"
LEASE = timedelta(minutes=10)
RETRY_AFTER = timedelta(minutes=30)
# Bir seferde bundan fazla repo ortadan kaybolursa GitHub'ın yanıtına güvenilmez, hiçbiri gizlenmez
MAX_VANISHED = 5

_EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)
_next_check = _EPOCH
_tasks: set = set()


class SyncBusy(Exception):
    """Başka bir eşitleme sürüyor."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _next_midnight(now: datetime) -> datetime:
    """Sonraki 00:00 UTC (Türkiye'de 03:00)."""
    return datetime.combine(now.date() + timedelta(days=1), time(), tzinfo=timezone.utc)


def _sha(text: Optional[str]) -> Optional[str]:
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None


def decode_readme(raw: bytes) -> str:
    """README baytlarını metne çevirir. PowerShell'in UTF-16 ve eski Türkçe kodlamaları da tanınır."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1254", errors="replace")
    # PostgreSQL metin alanı NUL karakteri kabul etmez
    return (normalize_markdown(text) or "").replace("\x00", "")


# ---------------- GitHub ----------------


async def _get(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """Geçici ağ/sunucu hatalarında iki kez daha dener."""
    for attempt in range(3):
        try:
            res = await client.get(url, **kwargs)
            if res.status_code < 500 and res.status_code != 429:
                return res
        except httpx.TransportError:
            if attempt == 2:
                raise
        else:
            if attempt == 2:
                return res
        await asyncio.sleep(2**attempt)
    raise AssertionError("unreachable")


async def _api(client: httpx.AsyncClient, path: str, accept: str = "application/vnd.github+json", **params) -> httpx.Response:
    headers = {"Accept": accept}
    if settings.GITHUB_TOKEN:
        res = await _get(client, API + path, params=params, headers={**headers, "Authorization": f"Bearer {settings.GITHUB_TOKEN}"})
        if res.status_code != 401:
            return res
        logger.warning("GITHUB_TOKEN geçersiz veya süresi dolmuş; anahtarsız deneniyor.")
    return await _get(client, API + path, params=params, headers=headers)


async def _fetch_repos(client: httpx.AsyncClient) -> List[Dict[str, Any]]:
    repos: List[Dict[str, Any]] = []
    page = 1
    while True:
        res = await _api(client, f"/users/{settings.GITHUB_OWNER}/repos", type="owner", per_page=100, page=page)
        res.raise_for_status()
        batch = res.json()
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    repos = [r for r in repos if not r["fork"] and not r.get("private")]
    if not repos:
        raise RuntimeError("GitHub hiç repo döndürmedi.")
    return repos


async def _fetch_readme(client: httpx.AsyncClient, repo: str) -> Tuple[bool, Optional[str]]:
    """(alındı_mı, metin). Repoda README yoksa (True, None), ağ veya sınır hatasında (False, None)."""
    try:
        res = await _get(client, f"{RAW}/{settings.GITHUB_OWNER}/{repo}/HEAD/README.md")
        if res.status_code == 404:
            # readme.md, README.rst, docs/README.md... adını GitHub'a sor
            res = await _api(client, f"/repos/{settings.GITHUB_OWNER}/{repo}/readme", accept="application/vnd.github.raw+json")
            if res.status_code == 404:
                return True, None
        if res.status_code != 200:
            logger.warning("README alınamadı: %s (%s)", repo, res.status_code)
            return False, None
        text = decode_readme(res.content)
        return True, text if text.strip() else None
    except httpx.HTTPError as e:
        logger.warning("README alınamadı: %s (%r)", repo, e)
        return False, None


async def _fetch_languages(client: httpx.AsyncClient, repo: Dict[str, Any]) -> List[str]:
    try:
        res = await _api(client, f"/repos/{settings.GITHUB_OWNER}/{repo['name']}/languages")
        if res.status_code == 200:
            return list(res.json())
    except httpx.HTTPError:
        pass
    return [repo["language"]] if repo.get("language") else []


# ---------------- Durum satırı ----------------
# site_metrics'teki satırın updated_at alanı "bundan önce yeniden eşitleme" zamanıdır.


async def _claim(force: bool) -> Optional[Dict[str, Any]]:
    """Eşitleme sırasını alır; zamanı gelmediyse None döner. İki süreç aynı anda alamaz."""
    global _next_check
    now = _now()
    async with AsyncSessionLocal() as db:
        if not force and not (await content.github_settings(db))["auto"]:
            return None
        row = (await db.execute(select(SiteMetricDB).where(SiteMetricDB.metric_key == STATE_KEY))).scalar_one_or_none()
        if row is None:
            db.add(SiteMetricDB(metric_key=STATE_KEY, metric_value={}, updated_at=_EPOCH))
            try:
                await db.commit()
            except IntegrityError:  # başka bir süreç aynı anda ekledi
                await db.rollback()
            state: Dict[str, Any] = {}
        else:
            state = dict(row.metric_value or {})

        running = state.get("running_until")
        if running and datetime.fromisoformat(running) > now:
            raise SyncBusy

        claim = update(SiteMetricDB).where(SiteMetricDB.metric_key == STATE_KEY)
        if not force:
            claim = claim.where(SiteMetricDB.updated_at <= now)
        until = now + LEASE
        done = await db.execute(
            claim.values(updated_at=until, metric_value={**state, "running_until": until.isoformat()}),
            execution_options={"synchronize_session": False},
        )
        await db.commit()
        if done.rowcount:
            return state
        due = (await db.execute(select(SiteMetricDB.updated_at).where(SiteMetricDB.metric_key == STATE_KEY))).scalar_one()
        _next_check = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
        return None


async def _finish(db, state: Dict[str, Any], next_due: datetime) -> None:
    global _next_check
    await db.execute(
        update(SiteMetricDB)
        .where(SiteMetricDB.metric_key == STATE_KEY)
        .values(metric_value={k: v for k, v in state.items() if k != "running_until"}, updated_at=next_due),
        execution_options={"synchronize_session": False},
    )
    await db.commit()
    _next_check = next_due


# ---------------- Eşitleme ----------------


def _find_row(repo: Dict[str, Any], entry: Optional[Dict[str, Any]], rows: List[ProjectDB]) -> Optional[ProjectDB]:
    if entry:
        row = next((r for r in rows if r.id == entry["project_id"]), None)
        if row is not None:
            return row
    return next((r for r in rows if r.repo_name.lower() == repo["name"].lower()), None)


def _needs_readme(repo: Dict[str, Any], entry: Optional[Dict[str, Any]], row: Optional[ProjectDB], manual: set) -> bool:
    if entry is None:
        return True
    if row is None:  # panelden silinmiş, geri getirilmez
        return False
    if row.id in manual:
        return False
    return repo["pushed_at"] != entry["pushed_at"] or bool(entry["readme_sha"] and not row.readme_markdown)


def _saved_after_push(row: ProjectDB, repo: Dict[str, Any]) -> bool:
    saved = row.readme_updated_at
    if saved is None:
        return False
    saved = saved if saved.tzinfo else saved.replace(tzinfo=timezone.utc)
    return saved > datetime.fromisoformat(repo["pushed_at"].replace("Z", "+00:00"))


def _free_slug(name: str, used: set) -> str:
    base = slugify(name)
    slug, n = base, 2
    while slug in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug)
    return slug


def _new_project(repo: Dict[str, Any], readme: Optional[str], languages: List[str], slug: str, order: int, published: bool) -> ProjectDB:
    now = _now()
    return ProjectDB(
        slug=slug,
        repo_name=repo["name"],
        title_tr=extract_title(readme) or repo["name"],
        description_tr=(repo.get("description") or "").strip() or extract_description(readme),
        category=guess_category(readme, languages),
        tags=languages[:12] or (repo.get("topics") or [])[:12],
        github_url=repo["html_url"],
        demo_url=(repo.get("homepage") or "").strip()[:500] or None,
        stars=repo["stargazers_count"],
        forks=repo["forks_count"],
        sort_order=order,
        is_published=published,
        readme_markdown=readme,
        readme_updated_at=now if readme else None,
        created_at=now,
        updated_at=now,
    )


async def _run(state: Dict[str, Any], transport: Optional[httpx.AsyncBaseTransport] = None) -> Dict[str, Any]:
    entries: Dict[str, Dict[str, Any]] = dict(state.get("repos") or {})

    async with AsyncSessionLocal() as db:
        rows = list((await db.execute(select(ProjectDB))).scalars())
        manual = await content.manual_ids(db)

    # Ağ işi bitene kadar veritabanına yazılmaz
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, transport=transport, headers={"User-Agent": "portfolio-sync"}) as client:
        repos = await _fetch_repos(client)
        limit = asyncio.Semaphore(6)

        async def load(repo):
            entry = entries.get(str(repo["id"]))
            row = _find_row(repo, entry, rows)
            async with limit:
                readme = await _fetch_readme(client, repo["name"]) if _needs_readme(repo, entry, row, manual) else None
                languages = await _fetch_languages(client, repo) if entry is None and row is None else []
            return readme, languages

        loaded = await asyncio.gather(*(load(r) for r in repos))

    added: List[str] = []
    updated: List[str] = []
    kept: List[str] = []
    failed: List[str] = []
    hidden: List[str] = []

    async with AsyncSessionLocal() as db:
        # Bu sırada panelden yapılan değişiklikleri ezmemek için satırlar yeniden okunur
        rows = list((await db.execute(select(ProjectDB))).scalars())
        manual = await content.manual_ids(db)
        publish_new = (await content.github_settings(db))["new_repos"] == "publish"
        used = {r.slug for r in rows}
        order = max((r.sort_order or 0 for r in rows), default=0)

        # En yeni repo en sonda kalsın diye eskiden yeniye eklenir
        for repo, (fetched, languages) in sorted(zip(repos, loaded), key=lambda x: x[0]["created_at"]):
            key = str(repo["id"])
            entry = entries.get(key)
            row = _find_row(repo, entry, rows)
            ok, readme = fetched or (True, None)

            if row is None:
                if entry is not None:
                    continue  # panelden silinmiş
                if not ok:
                    failed.append(repo["name"])  # README'siz yayınlama, sonra yeniden dene
                    continue
                order += 1
                row = _new_project(repo, readme, languages, _free_slug(repo["name"], used), order, publish_new)
                db.add(row)
                await db.flush()
                added.append(repo["name"])
                entries[key] = {"project_id": row.id, "pushed_at": repo["pushed_at"], "readme_sha": _sha(readme)}
                continue

            row.repo_name = repo["name"]
            row.github_url = repo["html_url"]
            row.stars = repo["stargazers_count"]
            row.forks = repo["forks_count"]

            if fetched is None:
                continue
            if not ok:
                failed.append(repo["name"])
                continue

            last_sha = entry["readme_sha"] if entry else _sha(readme)
            by_hand = row.id in manual
            if entry is None and readme and row.readme_markdown:
                if readme == row.readme_markdown:
                    # Panele GitHub'dan yapıştırılmış; elle yazılmış sayılmaz
                    by_hand = False
                    await content.set_manual(db, [row.id], False)
                elif not by_hand and _saved_after_push(row, repo):
                    # İlk eşitleme: repodaki son değişiklikten sonra kaydedilmiş farklı metin elle yazılmıştır
                    by_hand = True
                    await content.set_manual(db, [row.id], True)
            if by_hand:
                if readme and readme != row.readme_markdown:
                    kept.append(repo["name"])
            elif readme:
                if readme != row.readme_markdown:
                    row.readme_markdown = readme
                    row.readme_updated_at = row.updated_at = _now()
                    updated.append(repo["name"])
                last_sha = _sha(readme)
            entries[key] = {"project_id": row.id, "pushed_at": repo["pushed_at"], "readme_sha": last_sha}

        # GitHub'da silinen veya gizlenen repolar yayından kalkar (silinmez, panelde taslak olur)
        current = {str(r["id"]) for r in repos}
        vanished = [k for k in entries if k not in current]
        if len(vanished) > MAX_VANISHED:
            logger.warning("%d repo birden kayboldu; hiçbiri gizlenmedi.", len(vanished))
        else:
            for key in vanished:
                row = next((r for r in rows if r.id == entries[key]["project_id"]), None)
                if row is not None and row.is_published:
                    row.is_published = False
                    hidden.append(row.repo_name)
                del entries[key]

        now = _now()
        result = {
            "finished_at": now.isoformat(),
            "ok": True,
            "total": len(repos),
            "added": added,
            "updated": updated,
            "kept": kept,
            "failed": failed,
            "hidden": hidden,
        }
        # Aynı işlemde kaydedilir: projeler yazılıp durum yazılmadan kalmaz
        await _finish(db, {"repos": entries, "last": result}, now + RETRY_AFTER if failed else _next_midnight(now))
    logger.warning("GitHub eşitlemesi bitti: %s", {k: v for k, v in result.items() if v})
    return result


async def sync_now(force: bool = False, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[Dict[str, Any]]:
    """Zamanı geldiyse (veya force ise) eşitler. Yapacak iş yoksa None döner."""
    state = await _claim(force)
    if state is None:
        return None
    try:
        return await _run(state, transport)
    except Exception as e:
        logger.exception("GitHub eşitlemesi başarısız; sitedeki projeler olduğu gibi kaldı.")
        limited = isinstance(e, httpx.HTTPStatusError) and e.response.status_code in (403, 429)
        reason = "GitHub istek sınırı doldu." if limited else "GitHub'a ulaşılamadı veya beklenmeyen bir hata oluştu."
        result = {"finished_at": _now().isoformat(), "ok": False, "error": reason}
        async with AsyncSessionLocal() as db:
            await _finish(db, {**state, "last": result}, _now() + RETRY_AFTER)
        return result


async def pull_readme(row: ProjectDB, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[str]:
    """Tek projenin README'sini GitHub'dan getirir. Alınamazsa RuntimeError, repoda README yoksa None."""
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, transport=transport, headers={"User-Agent": "portfolio-sync"}) as client:
        ok, readme = await _fetch_readme(client, row.repo_name)
    if not ok:
        raise RuntimeError("README alınamadı")
    return readme


async def last_result() -> Optional[Dict[str, Any]]:
    async with AsyncSessionLocal() as db:
        value = (await db.execute(select(SiteMetricDB.metric_value).where(SiteMetricDB.metric_key == STATE_KEY))).scalar_one_or_none()
    return (value or {}).get("last")


async def _sync_quietly() -> None:
    try:
        await sync_now()
    except SyncBusy:
        pass
    except Exception:
        logger.exception("Günlük GitHub eşitlemesi başlatılamadı.")


def start_if_due() -> None:
    """İsteği bekletmeden, gerekiyorsa eşitlemeyi arka planda başlatır."""
    global _next_check
    now = _now()
    if now < _next_check:
        return
    _next_check = now + LEASE  # her istekte veritabanına sorma
    task = asyncio.create_task(_sync_quietly())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
