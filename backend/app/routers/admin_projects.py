import asyncio
import logging
import re
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_admin, require_admin_csrf
from app.core.text import normalize_markdown, slugify
from app.models.db_models import ProjectDB
from app.models.schemas import (
    ProjectAdmin,
    ProjectCreate,
    ProjectUpdate,
    ReorderRequest,
)
from app.services import content, github_sync

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/projects", tags=["admin-projects"])


def _admin_view(p: ProjectDB, extras: dict) -> ProjectAdmin:
    return ProjectAdmin(
        **{c.key: getattr(p, c.key) for c in ProjectDB.__table__.columns if c.key != "tags"},
        tags=p.tags or [],
        has_readme=bool(p.readme_markdown and p.readme_markdown.strip()),
        **content.extra_fields(extras, p.id),
    )


def _clean_lines(lines: Optional[List[str]]) -> List[str]:
    return [line.strip() for line in lines or [] if line.strip()]


@router.get("", response_model=List[ProjectAdmin])
async def list_admin_projects(
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    """Admin paneli için taslaklar dahil tüm projeleri getirir."""
    stmt = select(ProjectDB).order_by(ProjectDB.sort_order.asc(), ProjectDB.id.desc())
    result = await db.execute(stmt)
    projects = result.scalars().all()

    extras = await content.extras(db)
    return [_admin_view(p, extras) for p in projects]


@router.post("", response_model=ProjectAdmin, status_code=status.HTTP_201_CREATED)
async def create_project(
    data: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin_csrf),
):
    """Yeni proje oluşturur."""
    slug = slugify(data.slug or data.title_tr)
    
    # Slug benzersizliği kontrolü
    existing = await db.execute(select(ProjectDB).where(ProjectDB.slug == slug))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{slug}' slug'ı zaten kullanılıyor. Lütfen farklı bir slug belirleyin.",
        )

    clean_readme = normalize_markdown(data.readme_markdown)
    now = datetime.now(timezone.utc)
    readme_updated = now if clean_readme else None

    # Eğer sort_order verilmediyse en sona ekle
    max_order_result = await db.execute(select(ProjectDB.sort_order).order_by(ProjectDB.sort_order.desc()).limit(1))
    current_max = max_order_result.scalar() or 0
    sort_order = data.sort_order if data.sort_order > 0 else current_max + 1

    project = ProjectDB(
        slug=slug,
        repo_name=data.repo_name.strip(),
        title_tr=data.title_tr.strip(),
        title_en=data.title_en.strip() if data.title_en else None,
        description_tr=data.description_tr.strip() if data.description_tr else None,
        description_en=data.description_en.strip() if data.description_en else None,
        category=data.category or "software-algo",
        tags=data.tags or [],
        github_url=data.github_url.strip(),
        demo_url=data.demo_url.strip() if data.demo_url else None,
        cover_image_url=data.cover_image_url.strip() if data.cover_image_url else None,
        stars=data.stars,
        forks=data.forks,
        sort_order=sort_order,
        is_published=data.is_published,
        readme_markdown=clean_readme,
        readme_updated_at=readme_updated,
        created_at=now,
        updated_at=now,
    )

    db.add(project)
    await db.flush()
    if clean_readme and not data.readme_from_github:
        await content.set_manual(db, [project.id], True)
    await content.set_extras(db, project.id, {"features_tr": _clean_lines(data.features_tr), "features_en": _clean_lines(data.features_en), "own": True})
    await db.commit()
    await db.refresh(project)
    logger.info(f"Admin created project: {project.slug} (ID: {project.id})")

    return _admin_view(project, await content.extras(db))


@router.get("/github-sync")
async def github_sync_status(_admin: dict = Depends(require_admin)):
    """Son GitHub eşitlemesinin sonucu (hiç yapılmadıysa null)."""
    return {"last": await github_sync.last_result()}


@router.post("/github-sync")
async def run_github_sync(_admin: dict = Depends(require_admin_csrf)):
    """Günlük eşitlemeyi beklemeden hemen çalıştırır."""
    try:
        # shield: panel kapatılsa bile yarıda kesilmesin
        return {"last": await asyncio.shield(asyncio.create_task(github_sync.sync_now(force=True)))}
    except github_sync.SyncBusy:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Eşitleme zaten sürüyor, birazdan tekrar bakın.")


@router.put("/reorder", status_code=status.HTTP_200_OK)
async def reorder_projects(
    req: ReorderRequest,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin_csrf),
):
    """Projelerin sıralamasını günceller."""
    for item in req.items:
        await db.execute(
            update(ProjectDB)
            .where(ProjectDB.id == item.id)
            .values(sort_order=item.sort_order, updated_at=datetime.now(timezone.utc))
        )
    await db.commit()
    return {"message": "Sıralama başarıyla kaydedildi."}


@router.put("/{project_id}", response_model=ProjectAdmin)
async def update_project(
    project_id: int,
    data: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin_csrf),
):
    """Mevcut projeyi günceller."""
    result = await db.execute(select(ProjectDB).where(ProjectDB.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ID {project_id} olan proje bulunamadı.",
        )

    # Slug değiştiyse benzersizliği doğrula
    if data.slug and data.slug != project.slug:
        clean_slug = slugify(data.slug)
        existing = await db.execute(
            select(ProjectDB).where(ProjectDB.slug == clean_slug, ProjectDB.id != project_id)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"'{clean_slug}' slug'ı başka bir projede kullanılıyor.",
            )
        project.slug = clean_slug

    # Formda boşaltılan alan null gelir, gönderilmeyen alan ise bu kümede yer almaz
    sent = data.model_fields_set

    if data.repo_name is not None:
        project.repo_name = data.repo_name.strip()
    if data.title_tr is not None:
        project.title_tr = data.title_tr.strip()
    if "title_en" in sent:
        project.title_en = (data.title_en or "").strip() or None
    if "description_tr" in sent:
        project.description_tr = (data.description_tr or "").strip() or None
    if "description_en" in sent:
        project.description_en = (data.description_en or "").strip() or None
    if data.category is not None:
        project.category = data.category
    if data.tags is not None:
        project.tags = data.tags
    if data.github_url is not None:
        project.github_url = data.github_url.strip()
    if "demo_url" in sent:
        project.demo_url = (data.demo_url or "").strip() or None
    if "cover_image_url" in sent:
        project.cover_image_url = (data.cover_image_url or "").strip() or None
    if data.stars is not None:
        project.stars = data.stars
    if data.forks is not None:
        project.forks = data.forks
    if data.sort_order is not None:
        project.sort_order = data.sort_order
    if data.is_published is not None:
        project.is_published = data.is_published

    # Maddeler yalnızca tam form kaydında gelir; yayın düğmesi gibi kısmi kayıtlar metinleri sahiplenmez
    if data.features_tr is not None:
        await content.set_extras(
            db, project.id, {"features_tr": _clean_lines(data.features_tr), "features_en": _clean_lines(data.features_en), "own": True}
        )

    now = datetime.now(timezone.utc)
    # README güncellendiyse
    if "readme_markdown" in sent:
        clean_readme = normalize_markdown(data.readme_markdown) or None
        if clean_readme != project.readme_markdown:
            project.readme_markdown = clean_readme
            project.readme_updated_at = now
            # Elle yazılan README'yi günlük eşitleme ezmesin; boşaltılırsa yine GitHub'dan dolsun
            await content.set_manual(db, [project.id], bool(clean_readme))

    project.updated_at = now

    await db.commit()
    await db.refresh(project)
    logger.info(f"Admin updated project: {project.slug} (ID: {project.id})")

    return _admin_view(project, await content.extras(db))


class ReadmeSource(BaseModel):
    manual: bool


@router.put("/{project_id}/readme-source")
async def set_readme_source(
    project_id: int,
    data: ReadmeSource,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin_csrf),
):
    """
    manual=true: README bundan sonra elle yönetilir, eşitleme dokunmaz.
    manual=false: README şimdi GitHub'dan alınır ve her gün güncellenmeye devam eder.
    """
    project = await db.get(ProjectDB, project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proje bulunamadı.")
    if not data.manual:
        try:
            readme = await github_sync.pull_readme(project)
        except RuntimeError:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="GitHub yanıt vermedi, README değişmedi. Birazdan tekrar deneyin.")
        if readme is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="GitHub'da bu repo açık değil veya README'si yok. README değişmedi.")
        if readme != project.readme_markdown:
            project.readme_markdown = readme
            project.readme_updated_at = datetime.now(timezone.utc)
    await content.set_manual(db, [project_id], data.manual)
    await db.commit()
    return {"manual": data.manual, "readme_markdown": project.readme_markdown}


@router.delete("/{project_id}", status_code=status.HTTP_200_OK)
async def delete_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin_csrf),
):
    """Projeyi veritabanından kalıcı olarak siler."""
    result = await db.execute(select(ProjectDB).where(ProjectDB.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ID {project_id} olan proje bulunamadı.",
        )

    await content.set_manual(db, [project_id], False)
    await content.set_extras(db, project_id, None)
    await db.delete(project)
    await db.commit()
    logger.info(f"Admin deleted project ID: {project_id}")
    return {"message": "Proje başarıyla silindi.", "id": project_id}


@router.post("/import-github-meta/{repo_name}")
async def import_github_meta(repo_name: str, _admin: dict = Depends(require_admin_csrf)):
    """Formu doldurmak için reponun bilgilerini ve README'sini GitHub'dan getirir; hiçbir şey kaydetmez."""
    name = repo_name.strip()
    if not re.fullmatch(r"[\w.-]{1,100}", name, re.ASCII):
        raise HTTPException(status_code=422, detail="Geçersiz repo adı.")
    try:
        card = await github_sync.read_repo(name)
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))
    if card is None:
        raise HTTPException(status_code=404, detail="GitHub deposu bulunamadı.")
    return card


class ReadmeText(BaseModel):
    markdown: str
    repo_name: str = ""


@router.post("/parse-readme")
async def parse_readme(data: ReadmeText, _admin: dict = Depends(require_admin_csrf)):
    """Yapıştırılan README'den form alanlarını çıkarır; hiçbir şey kaydetmez."""
    return await github_sync.read_readme(data.markdown, data.repo_name.strip())
