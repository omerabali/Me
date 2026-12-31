"""site_content tablosuna erişim. Sitenin göreceği bölümler PUBLIC_KEYS, yalnızca sunucunun kullandıkları PRIVATE_KEYS."""
import re
from typing import Any, Iterable, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.db_models import SiteContentDB

# Alanların tanımı: src/lib/content/schema.ts
PUBLIC_KEYS = {
    "featured", "hero", "intro", "services", "why", "about", "skills",
    "education", "certificates", "experience", "projects", "contact",
    "identity", "visibility", "menu", "categories", "project_page", "contact_form", "footer",
}
GITHUB_KEY = "github"  # {"auto": bool, "new_repos": "publish" | "draft"}
# Projelerin ek bilgileri: {"<id>": {"features_tr": [...], "features_en": [...], "own": bool}}
# own: metinler panelden kaydedildi, sitedeki hazır metinler artık kullanılmaz
EXTRAS_KEY = "project_extras"
MANUAL_KEY = "manual_readmes"  # README'si elle yönetilen projelerin id'leri


async def get_value(db: AsyncSession, key: str) -> Optional[Any]:
    return (await db.execute(select(SiteContentDB.value).where(SiteContentDB.key == key))).scalar_one_or_none()


async def set_value(db: AsyncSession, key: str, value: Any) -> None:
    """Kaydeder; commit çağırana aittir."""
    row = await db.get(SiteContentDB, key)
    if row is None:
        db.add(SiteContentDB(key=key, value=value))
    else:
        row.value = value
    # Aynı işlemdeki sonraki okuma bu değeri görsün; oturumda autoflush kapalı
    await db.flush()


async def github_settings(db: AsyncSession) -> dict:
    value = await get_value(db, GITHUB_KEY) or {}
    return {"auto": value.get("auto", True), "new_repos": value.get("new_repos", "publish")}


async def github_owner(db: AsyncSession) -> str:
    """Projelerin geldiği GitHub hesabı: paneldeki GitHub adresinden, orada yoksa sunucu ayarından."""
    link = str(((await get_value(db, "contact") or {}).get("fields") or {}).get("site.github") or "")
    found = re.fullmatch(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})/?", link.strip())
    return found[1] if found else settings.GITHUB_OWNER


async def manual_ids(db: AsyncSession) -> Set[int]:
    return set(await get_value(db, MANUAL_KEY) or [])


async def set_manual(db: AsyncSession, project_ids: Iterable[int], manual: bool) -> None:
    current = await manual_ids(db)
    changed = current | set(project_ids) if manual else current - set(project_ids)
    if changed != current:
        ids: List[int] = sorted(changed)
        await set_value(db, MANUAL_KEY, ids)


async def extras(db: AsyncSession) -> dict:
    return dict(await get_value(db, EXTRAS_KEY) or {})


def extra_fields(all_extras: dict, project_id: int) -> dict:
    """Projenin yanıtına eklenecek ek alanlar."""
    own = all_extras.get(str(project_id)) or {}
    return {
        "features_tr": own.get("features_tr") or [],
        "features_en": own.get("features_en") or [],
        "own_texts": bool(own.get("own")),
    }


async def set_extras(db: AsyncSession, project_id: int, values: Optional[dict]) -> None:
    """Verilen alanları günceller; None ise projenin ek bilgisini siler."""
    current = await extras(db)
    before = current.get(str(project_id))
    if values is None:
        current.pop(str(project_id), None)
    else:
        current[str(project_id)] = {**(before or {}), **values}
    if current.get(str(project_id)) != before:
        await set_value(db, EXTRAS_KEY, current)
