"""site_content tablosuna erişim. Sitenin göreceği bölümler PUBLIC_KEYS, yalnızca sunucunun kullandıkları PRIVATE_KEYS."""
from typing import Any, Iterable, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db_models import SiteContentDB

# Alanların tanımı: src/lib/content/schema.ts
PUBLIC_KEYS = {
    "featured", "hero", "intro", "services", "why", "about", "skills",
    "education", "certificates", "experience", "projects", "contact",
}
GITHUB_KEY = "github"  # {"auto": bool, "new_repos": "publish" | "draft"}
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


async def github_settings(db: AsyncSession) -> dict:
    value = await get_value(db, GITHUB_KEY) or {}
    return {"auto": value.get("auto", True), "new_repos": value.get("new_repos", "publish")}


async def manual_ids(db: AsyncSession) -> Set[int]:
    return set(await get_value(db, MANUAL_KEY) or [])


async def set_manual(db: AsyncSession, project_ids: Iterable[int], manual: bool) -> None:
    current = await manual_ids(db)
    changed = current | set(project_ids) if manual else current - set(project_ids)
    if changed != current:
        ids: List[int] = sorted(changed)
        await set_value(db, MANUAL_KEY, ids)
