"""
GitHub -> veritabanı eşitlemesi (günde bir kez).

- Tetikleme: gün değişince siteye gelen ilk proje isteği. Ziyaretçi yoksa .github/workflows/deploy.yml aynı isteği atar.
- Render'ın IP'si başka sitelerle ortak, GitHub'ın anahtarsız sınırı (IP başına saatte 60 istek) orada çoğu zaman dolu.
  İstek geri çevrilirse deploy.yml'in her gece GitHub Pages'e koyduğu liste (LIST_URL) kullanılır; anahtar gerekmez.
- Listeden okunan bilgi son eşitlemede görülenden eskiyse hiçbir şey değişmez.
- GITHUB_TOKEN tanımlanırsa liste de README'ler de doğrudan GitHub'dan alınır (saatte 5000 istek). Tanımlı değilse README'ler
  API sınırına sayılmayan raw.githubusercontent.com'dan gelir.
- README alınamazsa sitedeki olduğu gibi kalır, sonraki eşitlemede yeniden denenir. Üzerine asla boş yazılmaz.
- Mevcut projenin başlığına, açıklamasına, etiketlerine, sırasına ve yayın durumuna dokunulmaz. Eşitlemenin kendi eklediği
  projelerde README değişince kart da yenilenir; panelde değiştirilmiş alan ve panelden kaydedilmiş proje hariç.
- İçi boş repo, ilk dosyası gelene kadar siteye eklenmez.
- Hesap, panelde yazan GitHub adresinden okunur (content.github_owner). Bilinen repoların hiçbiri o hesapta yoksa eşitlenmez.
- Canlı link her gün README'den, GitHub'daki "Website" alanından ve GitHub Pages'ten bulunur, açılıp denenir (live_links.py).
  Panelden yazılan veya silinen link değiştirilmez: yalnızca boş olan ya da eşitlemenin kendi koyduğu link güncellenir.
- README'si elle yönetilen projelere (content.MANUAL_KEY) dokunulmaz; panelde README boşaltılırsa yeniden GitHub'dan dolar.
- Otomatik eşitleme ve yeni repoların yayın durumu panelden ayarlanır (content.GITHUB_KEY).
"""
import asyncio
import base64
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
from app.services import content, live_links
from app.services.readme_meta import ReadmeMeta, extract, find_demo_urls, normalize_url, pretty_repo_name

logger = logging.getLogger(__name__)

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
# .github/scripts/github-list.mjs'nin yazdığı dosya
LIST_URL = "https://{owner}.github.io/Me/github.json"
STATE_KEY = "github_sync"
LEASE = timedelta(minutes=10)
RETRY_AFTER = timedelta(minutes=30)
# Liste günde bir yenilenir; GitHub'ın zamanlayıcısı birkaç dakika oynadığı için bir saat erken bakılır
LIST_LASTS = timedelta(hours=23)
# Bir seferde bundan fazla repo ortadan kaybolursa GitHub'ın yanıtına güvenilmez, hiçbiri gizlenmez
MAX_VANISHED = 5
# Eşitlemenin eklediği projede README'den gelen alanlar
CARD_FIELDS = ("title_tr", "description_tr", "description_en", "category", "tags", "cover_image_url")

_EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)
_next_check = _EPOCH
_rejected_token: Optional[str] = None  # GitHub'ın kabul etmediği anahtar; sonraki eşitlemede yeniden denenir
_tasks: set = set()


class SyncBusy(Exception):
    """Başka bir eşitleme sürüyor."""


class WrongAccount(Exception):
    """Paneldeki GitHub adresi projelerin geldiği hesabı göstermiyor."""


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


def _token() -> Optional[str]:
    token = (settings.GITHUB_TOKEN or "").strip()
    return token if token and token != _rejected_token else None


async def _api(client: httpx.AsyncClient, path: str, accept: str = "application/vnd.github+json", **params) -> httpx.Response:
    global _rejected_token
    headers = {"Accept": accept}
    if token := _token():
        res = await _get(client, API + path, params=params, headers={**headers, "Authorization": f"Bearer {token}"})
        if res.status_code != 401:
            return res
        logger.warning("GITHUB_TOKEN geçersiz veya süresi dolmuş; anahtarsız deneniyor.")
        _rejected_token = token
    return await _get(client, API + path, params=params, headers=headers)


async def _fetch_repos(client: httpx.AsyncClient, owner: str) -> List[Dict[str, Any]]:
    repos: List[Dict[str, Any]] = []
    page = 1
    while True:
        res = await _api(client, f"/users/{owner}/repos", type="owner", per_page=100, page=page)
        if res.status_code == 404:
            raise WrongAccount(f"GitHub'da {owner} diye bir hesap yok. İletişim bölümündeki GitHub adresini düzelt.")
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


async def _fetch_list(client: httpx.AsyncClient, owner: str) -> Optional[Dict[str, Any]]:
    """Gece hazırlanan liste: taken_at ve repos (GitHub'daki alanlara ek olarak languages ve readme). Okunamazsa None."""
    try:
        res = await _get(client, LIST_URL.format(owner=owner.lower()))
        res.raise_for_status()
        data = res.json()
        if data["owner"].lower() != owner.lower() or not data["repos"]:
            return None
        return {"repos": data["repos"], "taken_at": datetime.fromisoformat(data["taken_at"].replace("Z", "+00:00"))}
    except (httpx.HTTPError, ValueError, KeyError) as e:
        logger.warning("Hazır GitHub listesi okunamadı: %r", e)
        return None


async def _load_repos(client: httpx.AsyncClient, owner: str) -> Tuple[List[Dict[str, Any]], datetime, bool]:
    """(repolar, hangi ana ait oldukları, hazır listeden mi geldikleri)"""
    now = _now()
    try:
        return await _fetch_repos(client, owner), now, False
    except httpx.HTTPError:
        listed = await _fetch_list(client, owner)
        if listed is None:
            raise
        return listed["repos"], listed["taken_at"], True


async def _listed_repo(client: httpx.AsyncClient, owner: str, name: str) -> Optional[Dict[str, Any]]:
    listed = await _fetch_list(client, owner)
    return next((r for r in listed["repos"] if r["name"].lower() == name.lower()), None) if listed else None


async def _fetch_readme(client: httpx.AsyncClient, owner: str, info: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """(alındı_mı, metin). Repoda README yoksa (True, None), ağ veya sınır hatasında (False, None)."""
    if "readme" in info:  # hazır listeden
        text = decode_readme(base64.b64decode(info["readme"] or ""))
        return True, text if text.strip() else None

    repo = info["name"]

    async def ask_api() -> httpx.Response:
        # Adı readme.md, README.rst, docs/README.md... olsa da bulur
        return await _api(client, f"/repos/{owner}/{repo}/readme", accept="application/vnd.github.raw+json")

    try:
        res = await ask_api() if _token() else None
        if res is None or res.status_code not in (200, 404):
            refused, res = res, await _get(client, f"{RAW}/{owner}/{repo}/HEAD/README.md")
            if res.status_code == 404:
                res = refused or await ask_api()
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


async def _fetch_languages(client: httpx.AsyncClient, owner: str, repo: Dict[str, Any]) -> List[str]:
    if "languages" in repo:  # hazır listeden
        return repo["languages"]
    try:
        res = await _api(client, f"/repos/{owner}/{repo['name']}/languages")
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


def _wrongly_manual(entries: Dict[str, Dict[str, Any]], rows: List[ProjectDB], manual: set) -> set:
    """Elle yazılmış sayılan ama GitHub'daki metinden tek farkı sondaki satır sonu olan README'ler (proje id'leri)."""
    shas = {e["project_id"]: e["readme_sha"] for e in entries.values()}
    return {r.id for r in rows if r.id in manual and r.readme_markdown and _sha(r.readme_markdown + "\n") == shas.get(r.id)}


def _left_at_the_end(entries: Dict[str, Dict[str, Any]], rows: List[ProjectDB]) -> set:
    """Yeni projeler sona eklenirken gelmiş ve hâlâ sonda duran projeler (id'leri). Panelden yeri değiştirilenler sayılmaz."""
    added = {e["project_id"] for e in entries.values() if e.get("auto_card")}
    others = [r.sort_order or 0 for r in rows if r.id not in added]
    return {r.id for r in rows if r.id in added and others and (r.sort_order or 0) > max(others)}


def _saved_after_push(row: ProjectDB, repo: Dict[str, Any]) -> bool:
    saved = row.readme_updated_at
    if saved is None:
        return False
    saved = saved if saved.tzinfo else saved.replace(tzinfo=timezone.utc)
    return saved > datetime.fromisoformat((repo["pushed_at"] or repo["created_at"]).replace("Z", "+00:00"))


def _free_slug(name: str, used: set) -> str:
    base = slugify(name)
    slug, n = base, 2
    while slug in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug)
    return slug


def _owner_of(repo: Dict[str, Any]) -> str:
    return repo["html_url"].split("/")[3]


def _meta(repo: Dict[str, Any], readme: Optional[str], languages: List[str]) -> ReadmeMeta:
    return extract(readme, repo["name"], _owner_of(repo), repo.get("homepage"), languages, bool(repo.get("has_pages")))


def _description(repo: Dict[str, Any], meta: ReadmeMeta) -> Optional[str]:
    """GitHub'daki açıklama çoğu repoda "typescript react" gibi bir nottur; cümle değilse README'dekine öncelik verilir."""
    short = (repo.get("description") or "").strip()
    return short if len(short) >= 60 else meta.description or short or None


def card_from_readme(repo: Dict[str, Any], readme: Optional[str], languages: List[str]) -> Dict[str, Any]:
    """Repo ve README'den proje formunun alanları (canlı link hariç)."""
    meta = _meta(repo, readme, languages)
    description = _description(repo, meta)
    tags = list(dict.fromkeys(meta.tags + (repo.get("topics") or [])))[:12]
    return {
        "title_tr": meta.title or pretty_repo_name(repo["name"]),
        "description_tr": description,
        "description_en": description if meta.english and description == meta.description else None,
        "category": meta.category,
        "tags": tags or languages[:12],
        "cover_image_url": meta.images[0] if meta.images else None,
        "features_tr": meta.features,
        "features_en": meta.features if meta.english else [],
        "demo_candidates": meta.demo_urls,
    }


def _new_project(repo: Dict[str, Any], readme: Optional[str], card: Dict[str, Any], demo: Optional[str], slug: str, order: int, published: bool) -> ProjectDB:
    now = _now()
    return ProjectDB(
        slug=slug,
        repo_name=repo["name"],
        title_tr=card["title_tr"],
        description_tr=card["description_tr"],
        description_en=card["description_en"],
        category=card["category"],
        tags=card["tags"],
        cover_image_url=card["cover_image_url"],
        github_url=repo["html_url"],
        demo_url=demo,
        stars=repo["stargazers_count"],
        forks=repo["forks_count"],
        sort_order=order,
        is_published=published,
        readme_markdown=readme,
        readme_updated_at=now if readme else None,
        created_at=now,
        updated_at=now,
    )


def _refresh_card(row: ProjectDB, auto: Dict[str, Any], card: Dict[str, Any]) -> Dict[str, Any]:
    """Panelde değiştirilmemiş alanları yeni README'ye göre günceller; eşitlemenin son yazdığı değerleri döndürür."""
    written = {
        field: card[field]
        for field in CARD_FIELDS
        # README'den kalkan bilgi yüzünden kart boşalmasın; İngilizcesi yoksa Türkçesi görünür
        if getattr(row, field) == auto.get(field) and (card[field] or field == "description_en")
    }
    for field, value in written.items():
        setattr(row, field, value)
    return {**auto, **written}


def _demo_plan(repo: Dict[str, Any], entry: Optional[Dict[str, Any]], row: Optional[ProjectDB], readme: Optional[str]) -> List[str]:
    """Bu projeye konabilecek canlı link adayları; link panelden yönetiliyorsa boş."""
    current, auto = (row.demo_url if row else None), (entry or {}).get("auto_demo")
    if row is not None and current and current != auto and normalize_url(current) != normalize_url(repo.get("homepage")):
        return []
    return find_demo_urls(readme, repo["name"], _owner_of(repo), repo.get("homepage"), bool(repo.get("has_pages")))


def _apply_demo(row: ProjectDB, auto: Optional[str], candidates: List[str], statuses: Dict[str, live_links.Status]) -> Optional[str]:
    """Linki günceller, eşitlemenin son koyduğu linki döndürür."""
    current = row.demo_url or None
    if not candidates:
        if auto and current == auto:  # link GitHub'dan da README'den de kaldırılmış
            row.demo_url = None
            return None
        return auto
    found = live_links.best(candidates, statuses)
    if found is None or found == current:
        return found or auto
    if current is None and found == auto:  # panelden silinmiş
        return auto
    if current in candidates and statuses.get(current) == "unknown" and statuses[found] != "live":
        return auto
    row.demo_url = found
    return found


def _next_list(taken_at: datetime) -> datetime:
    return max(taken_at + LIST_LASTS, _now() + RETRY_AFTER)


async def _nothing_new(state: Dict[str, Any], taken_at: datetime) -> Dict[str, Any]:
    """Hazır liste son eşitlemeden sonra yenilenmemiş: hiçbir projeye dokunmadan sonraki listeyi bekler."""
    result = {"finished_at": _now().isoformat(), "ok": True, "list_time": taken_at.isoformat()}
    last = state.get("last") or {}
    async with AsyncSessionLocal() as db:
        # Panelde son eşitlemenin özeti (eklenenler, güncellenenler) görünmeye devam eder
        await _finish(db, {**state, "last": last if last.get("ok") else result}, _next_list(taken_at))
    return result


async def _run(state: Dict[str, Any], transport: Optional[httpx.AsyncBaseTransport] = None) -> Dict[str, Any]:
    entries: Dict[str, Dict[str, Any]] = dict(state.get("repos") or {})

    async with AsyncSessionLocal() as db:
        rows = list((await db.execute(select(ProjectDB))).scalars())
        manual = await content.manual_ids(db)
        owner = await content.github_owner(db)
    release = _wrongly_manual(entries, rows, manual)
    manual -= release

    # Ağ işi bitene kadar veritabanına yazılmaz
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, transport=transport, headers={"User-Agent": "portfolio-sync"}) as client:
        repos, taken_at, listed = await _load_repos(client, owner)
        if listed and state.get("seen_at") and taken_at <= datetime.fromisoformat(state["seen_at"]):
            return await _nothing_new(state, taken_at)
        if entries and not any(str(r["id"]) in entries for r in repos):
            # Adres yanlış yazılmışsa başkasının repoları siteye dolmasın; hesabın adı değişince repo numaraları aynı kalır
            raise WrongAccount(f"{owner} hesabında sitedeki projelerin hiçbiri yok. İletişim bölümündeki GitHub adresini düzelt.")
        limit = asyncio.Semaphore(6)

        async def load(repo):
            entry = entries.get(str(repo["id"]))
            row = _find_row(repo, entry, rows)
            needed = _needs_readme(repo, entry, row, manual) or (row is not None and row.id in release)
            is_auto = (entry is None and row is None) or bool(entry and entry.get("auto_card"))
            async with limit:
                readme = await _fetch_readme(client, owner, repo) if needed else None
                languages = await _fetch_languages(client, owner, repo) if needed and is_auto else []
            return readme, languages

        loaded = await asyncio.gather(*(load(r) for r in repos))

        # Sitede duran linkler de denenir; açılmayanlar panelde listelenir
        def plan() -> Dict[str, List[str]]:
            out = {}
            for repo, (fetched, _) in zip(repos, loaded):
                entry = entries.get(str(repo["id"]))
                row = _find_row(repo, entry, rows)
                if row is None and entry is not None:
                    continue
                by_hand = row is not None and row.id in manual
                readme = fetched[1] if fetched and fetched[1] and not by_hand else row.readme_markdown if row else None
                out[str(repo["id"])] = _demo_plan(repo, entry, row, readme)
            return out

        demo_plans = await asyncio.to_thread(plan)
        to_check = [u for urls in demo_plans.values() for u in urls] + [r.demo_url for r in rows if r.demo_url and r.is_published]
        statuses = await live_links.check_all(to_check, client, resolve=transport is None)

    added: List[str] = []
    updated: List[str] = []
    kept: List[str] = []
    failed: List[str] = []
    hidden: List[str] = []
    linked: List[str] = []

    async with AsyncSessionLocal() as db:
        # Bu sırada panelden yapılan değişiklikleri ezmemek için satırlar yeniden okunur
        rows = list((await db.execute(select(ProjectDB))).scalars())
        manual = await content.manual_ids(db)
        release = _wrongly_manual(entries, rows, manual)
        manual -= release
        publish_new = (await content.github_settings(db))["new_repos"] == "publish"
        extras = await content.extras(db)
        used = {r.slug for r in rows}
        order = min((r.sort_order or 0 for r in rows), default=1)
        to_top = set() if state.get("newest_first") else _left_at_the_end(entries, rows)  # bir kez yapılır

        # Eskiden yeniye gidilir ve her yeni proje en başa konur: en yeni repo en üstte kalır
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
                if readme is None and repo.get("size") == 0:
                    continue  # içi boş repo
                order -= 1
                card = card_from_readme(repo, readme, languages)
                demo = live_links.best(demo_plans.get(key, []), statuses)
                row = _new_project(repo, readme, card, demo, _free_slug(repo["name"], used), order, publish_new)
                db.add(row)
                await db.flush()
                if card["features_tr"]:
                    await content.set_extras(db, row.id, {"features_tr": card["features_tr"], "features_en": card["features_en"]})
                added.append(repo["name"])
                entries[key] = {
                    "project_id": row.id,
                    "pushed_at": repo["pushed_at"],
                    "readme_sha": _sha(readme),
                    "auto_demo": demo,
                    "auto_card": {field: card[field] for field in CARD_FIELDS},
                }
                continue

            row.repo_name = repo["name"]
            row.github_url = repo["html_url"]
            row.stars = repo["stargazers_count"]
            row.forks = repo["forks_count"]
            if row.id in to_top:
                order -= 1
                row.sort_order = order

            before = row.demo_url
            auto_demo = (entry or {}).get("auto_demo")
            # Ağ işi sürerken panelden değiştirilmiş link ezilmez
            if key in demo_plans and (before or None) in (None, auto_demo, *demo_plans[key]):
                auto_demo = _apply_demo(row, auto_demo, demo_plans[key], statuses)
                if row.demo_url != before and row.demo_url:
                    linked.append(repo["name"])
            if entry is not None:
                entry = entries[key] = {**entry, "auto_demo": auto_demo}

            if fetched is None:
                continue
            if not ok:
                failed.append(repo["name"])
                continue

            auto_card = (entry or {}).get("auto_card")
            # README kaldırıldıysa kart son haliyle kalır
            if auto_card and (readme or not row.readme_markdown) and row.id not in manual and not content.extra_fields(extras, row.id)["own_texts"]:
                card = card_from_readme(repo, readme, languages)
                auto_card = _refresh_card(row, auto_card, card)
                if card["features_tr"]:
                    await content.set_extras(db, row.id, {"features_tr": card["features_tr"], "features_en": card["features_en"]})

            last_sha = entry["readme_sha"] if entry else _sha(readme)
            by_hand = row.id in manual
            if row.id in release:
                await content.set_manual(db, [row.id], False)
            if entry is None and readme and row.readme_markdown:
                if readme.strip() == row.readme_markdown.strip():
                    # Panele GitHub'dan yapıştırılmış (baştaki ve sondaki boşluk sayılmaz); elle yazılmış sayılmaz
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
            entries[key] = {"project_id": row.id, "pushed_at": repo["pushed_at"], "readme_sha": last_sha, "auto_demo": auto_demo}
            if auto_card:
                entries[key]["auto_card"] = auto_card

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
            "linked": linked,
            "dead_links": sorted(r.repo_name for r in rows if r.is_published and r.demo_url and statuses.get(r.demo_url) == "dead"),
        }
        if listed:
            result["list_time"] = taken_at.isoformat()
        next_due = now + RETRY_AFTER if failed else _next_list(taken_at) if listed else _next_midnight(now)
        # Aynı işlemde kaydedilir: projeler yazılıp durum yazılmadan kalmaz
        await _finish(db, {"repos": entries, "seen_at": taken_at.isoformat(), "last": result, "newest_first": True}, next_due)
    logger.warning("GitHub eşitlemesi bitti: %s", {k: v for k, v in result.items() if v})
    return result


async def sync_now(force: bool = False, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[Dict[str, Any]]:
    """Zamanı geldiyse (veya force ise) eşitler. Yapacak iş yoksa None döner."""
    global _rejected_token
    state = await _claim(force)
    if state is None:
        return None
    _rejected_token = None
    try:
        return await _run(state, transport)
    except Exception as e:
        logger.exception("GitHub eşitlemesi başarısız; sitedeki projeler olduğu gibi kaldı.")
        limited = isinstance(e, httpx.HTTPStatusError) and e.response.status_code in (403, 429)
        reason = str(e) if isinstance(e, WrongAccount) else "GitHub istek sınırı doldu, gece hazırlanan liste de okunamadı." if limited else "GitHub'a ulaşılamadı veya beklenmeyen bir hata oluştu."
        result = {"finished_at": _now().isoformat(), "ok": False, "error": reason}
        async with AsyncSessionLocal() as db:
            await _finish(db, {**state, "last": result}, _now() + RETRY_AFTER)
        return result


async def _owner() -> str:
    async with AsyncSessionLocal() as db:
        return await content.github_owner(db)


async def pull_readme(row: ProjectDB, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[str]:
    """Tek projenin README'sini GitHub'dan getirir. Alınamazsa RuntimeError, repoda README yoksa None."""
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, transport=transport, headers={"User-Agent": "portfolio-sync"}) as client:
        owner = await _owner()
        ok, readme = await _fetch_readme(client, owner, {"name": row.repo_name})
        if not ok and (listed := await _listed_repo(client, owner, row.repo_name)):
            ok, readme = await _fetch_readme(client, owner, listed)
    if not ok:
        raise RuntimeError("README alınamadı")
    return readme


async def read_repo(name: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[Dict[str, Any]]:
    """Panel formu için tek reponun bilgileri; repo yoksa None, GitHub yanıt vermezse RuntimeError."""
    owner = await _owner()
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, transport=transport, headers={"User-Agent": "portfolio-sync"}) as client:
        try:
            res = await _api(client, f"/repos/{owner}/{name}")
        except httpx.HTTPError as e:
            raise RuntimeError("GitHub'a ulaşılamadı.") from e
        if res.status_code == 404:
            return None
        repo = res.json() if res.status_code == 200 else await _listed_repo(client, owner, name)
        if repo is None:
            raise RuntimeError("GitHub şu an sunucuya yanıt vermiyor, bu repo gece hazırlanan listede de yok. Bugün açtıysan yarın bulunur; beklemeden eklemek için README'sini yapıştır.")
        (_, readme), languages = await asyncio.gather(_fetch_readme(client, owner, repo), _fetch_languages(client, owner, repo))
        card = card_from_readme(repo, readme, languages)
        statuses = await live_links.check_all(card["demo_candidates"], client, resolve=transport is None)
    return {
        **card,
        "demo_url": live_links.best(card["demo_candidates"], statuses),
        "demo_candidates": [{"url": u, "status": statuses[u]} for u in card["demo_candidates"]],
        "repo_name": repo["name"],
        "github_url": repo["html_url"],
        "stars": repo["stargazers_count"],
        "forks": repo["forks_count"],
        "readme_markdown": readme,
    }


async def read_readme(markdown: str, repo_name: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Dict[str, Any]:
    """Panele yapıştırılan README'den form alanları."""
    repo = {"name": repo_name, "html_url": f"https://github.com/{await _owner()}/{repo_name}"}
    card = await asyncio.to_thread(card_from_readme, repo, markdown, [])
    if not extract(markdown).title:
        card["title_tr"] = None
    async with httpx.AsyncClient(transport=transport, headers={"User-Agent": "portfolio-sync"}) as client:
        statuses = await live_links.check_all(card["demo_candidates"], client, resolve=transport is None)
    return {
        **card,
        "demo_url": live_links.best(card["demo_candidates"], statuses),
        "demo_candidates": [{"url": u, "status": statuses[u]} for u in card["demo_candidates"]],
    }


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
