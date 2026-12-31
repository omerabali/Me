import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_admin, require_admin_csrf
from app.models.db_models import ContactMessageDB, ProjectDB, SiteContentDB, SiteFileDB
from app.services import content

router = APIRouter(prefix="/api", tags=["content"])

MAX_CONTENT_BYTES = 300_000
MAX_FILE_BYTES = 4 * 1024 * 1024

# İçeriğe bakılarak tanınan türler; SVG ve HTML bilerek yok (içlerinde kod çalışabilir)
FILE_TYPES = [
    (re.compile(rb"^%PDF-"), "application/pdf", "pdf"),
    (re.compile(rb"^\x89PNG\r\n\x1a\n"), "image/png", "png"),
    (re.compile(rb"^\xff\xd8\xff"), "image/jpeg", "jpg"),
    (re.compile(rb"^RIFF....WEBP", re.S), "image/webp", "webp"),
]


# ---------------- Herkese açık ----------------


@router.get("/content")
async def public_content(response: Response, db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Panelden değiştirilmiş bölümler. Listede olmayan bölümde site koddaki hazır içeriği gösterir."""
    rows = (await db.execute(select(SiteContentDB).where(SiteContentDB.key.in_(content.PUBLIC_KEYS)))).scalars()
    response.headers["Cache-Control"] = "no-cache"
    return {r.key: r.value for r in rows}


@router.get("/files/{file_id}/{name}")
async def public_file(file_id: str, name: str, db: AsyncSession = Depends(get_db)):
    row = await db.get(SiteFileDB, file_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Dosya bulunamadı.")
    return Response(
        content=row.data,
        media_type=row.content_type,
        headers={
            # Her yükleme yeni adres alır, bu adresin içeriği hiç değişmez
            "Cache-Control": "public, max-age=31536000, immutable",
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(row.name)}",
        },
    )


# ---------------- Yönetim: içerik ----------------


class GitHubSettings(BaseModel):
    auto: bool
    new_repos: Literal["publish", "draft"]


@router.get("/admin/content")
async def admin_content(db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin)):
    rows = (await db.execute(select(SiteContentDB).where(SiteContentDB.key.in_(content.PUBLIC_KEYS)))).scalars()
    return {
        "content": {r.key: r.value for r in rows},
        "github": await content.github_settings(db),
        "manual_readmes": sorted(await content.manual_ids(db)),
    }


@router.put("/admin/content/{key}")
async def save_content(key: str, value: Dict[str, Any], db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin_csrf)):
    if key not in content.PUBLIC_KEYS:
        raise HTTPException(status_code=404, detail="Böyle bir bölüm yok.")
    if len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > MAX_CONTENT_BYTES:
        raise HTTPException(status_code=413, detail="Bu bölüm çok uzun, biraz kısaltın.")
    await content.set_value(db, key, value)
    await db.commit()
    return {"key": key, "value": value}


@router.delete("/admin/content/{key}")
async def reset_content(key: str, db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin_csrf)):
    """Bölümü koddaki ilk haline döndürür."""
    if key not in content.PUBLIC_KEYS:
        raise HTTPException(status_code=404, detail="Böyle bir bölüm yok.")
    await db.execute(delete(SiteContentDB).where(SiteContentDB.key == key))
    await db.commit()
    return {"key": key}


@router.put("/admin/github-settings")
async def save_github_settings(data: GitHubSettings, db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin_csrf)):
    await content.set_value(db, content.GITHUB_KEY, data.model_dump())
    await db.commit()
    return data


# ---------------- Yönetim: dosyalar ----------------


async def _delete_unused_files(db: AsyncSession) -> None:
    """Bir günden eski olup hiçbir bölümde ve projede geçmeyen dosyaları siler."""
    values = (await db.execute(select(SiteContentDB.value))).scalars().all()
    covers = (await db.execute(select(ProjectDB.cover_image_url).where(ProjectDB.cover_image_url.is_not(None)))).scalars().all()
    used = json.dumps([list(values), list(covers)])
    limit = datetime.now(timezone.utc) - timedelta(days=1)
    ids = (await db.execute(select(SiteFileDB.id).where(SiteFileDB.created_at < limit))).scalars().all()
    unused = [i for i in ids if i not in used]
    if unused:
        await db.execute(delete(SiteFileDB).where(SiteFileDB.id.in_(unused)))


@router.post("/admin/files", status_code=201)
async def upload_file(request: Request, name: str = "dosya", db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin_csrf)):
    """Dosya istek gövdesinde ham olarak gelir."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="Dosya 4 MB'tan büyük olamaz.")
    match = next(((t, ext) for pattern, t, ext in FILE_TYPES if pattern.match(bytes(data[:16]))), None)
    if match is None:
        raise HTTPException(status_code=415, detail="Yalnızca PDF, PNG, JPG ve WebP yüklenebilir.")
    content_type, ext = match

    stem = re.sub(r"[^\w\- ]+", "", re.sub(r"\.[^.]*$", "", name)).strip()[:100] or "dosya"
    row = SiteFileDB(
        id=secrets.token_hex(12), name=f"{stem}.{ext}", content_type=content_type, size=len(data),
        data=bytes(data), created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    await _delete_unused_files(db)
    await db.commit()
    return {"url": f"/api/files/{row.id}/{quote(row.name)}", "name": row.name, "size": row.size}


# ---------------- Yönetim: mesajlar ----------------


@router.get("/admin/messages")
async def list_messages(db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin)):
    rows = (await db.execute(select(ContactMessageDB).order_by(ContactMessageDB.id.desc()).limit(500))).scalars()
    return [
        {"id": m.id, "name": m.name, "email": m.email, "subject": m.subject, "message": m.message, "created_at": m.created_at, "is_read": bool(m.is_read)}
        for m in rows
    ]


class MessageUpdate(BaseModel):
    is_read: bool


async def _message(db: AsyncSession, message_id: int) -> ContactMessageDB:
    row: Optional[ContactMessageDB] = await db.get(ContactMessageDB, message_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Mesaj bulunamadı.")
    return row


@router.put("/admin/messages/{message_id}")
async def mark_message(message_id: int, data: MessageUpdate, db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin_csrf)):
    (await _message(db, message_id)).is_read = data.is_read
    await db.commit()
    return {"id": message_id, "is_read": data.is_read}


@router.delete("/admin/messages/{message_id}")
async def delete_message(message_id: int, db: AsyncSession = Depends(get_db), _admin: dict = Depends(require_admin_csrf)):
    await db.delete(await _message(db, message_id))
    await db.commit()
    return {"id": message_id}
