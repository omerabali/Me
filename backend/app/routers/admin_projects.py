import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Optional

import httpx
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


@router.get("", response_model=List[ProjectAdmin])
async def list_admin_projects(
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    """Admin paneli için taslaklar dahil tüm projeleri getirir."""
    stmt = select(ProjectDB).order_by(ProjectDB.sort_order.asc(), ProjectDB.id.desc())
    result = await db.execute(stmt)
    projects = result.scalars().all()

    admin_projects = []
    for p in projects:
        has_readme = bool(p.readme_markdown and p.readme_markdown.strip())
        admin_projects.append(
            ProjectAdmin(
                id=p.id,
                slug=p.slug,
                repo_name=p.repo_name,
                title_tr=p.title_tr,
                title_en=p.title_en,
                description_tr=p.description_tr,
                description_en=p.description_en,
                category=p.category,
                tags=p.tags or [],
                github_url=p.github_url,
                demo_url=p.demo_url,
                cover_image_url=p.cover_image_url,
                stars=p.stars,
                forks=p.forks,
                sort_order=p.sort_order,
                is_published=p.is_published,
                has_readme=has_readme,
                readme_markdown=p.readme_markdown,
                readme_updated_at=p.readme_updated_at,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
        )
    return admin_projects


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
    if clean_readme:
        await content.set_manual(db, [project.id], True)
    await db.commit()
    await db.refresh(project)
    logger.info(f"Admin created project: {project.slug} (ID: {project.id})")

    return ProjectAdmin(
        id=project.id,
        slug=project.slug,
        repo_name=project.repo_name,
        title_tr=project.title_tr,
        title_en=project.title_en,
        description_tr=project.description_tr,
        description_en=project.description_en,
        category=project.category,
        tags=project.tags or [],
        github_url=project.github_url,
        demo_url=project.demo_url,
        cover_image_url=project.cover_image_url,
        stars=project.stars,
        forks=project.forks,
        sort_order=project.sort_order,
        is_published=project.is_published,
        has_readme=bool(project.readme_markdown),
        readme_markdown=project.readme_markdown,
        readme_updated_at=project.readme_updated_at,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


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

    return ProjectAdmin(
        id=project.id,
        slug=project.slug,
        repo_name=project.repo_name,
        title_tr=project.title_tr,
        title_en=project.title_en,
        description_tr=project.description_tr,
        description_en=project.description_en,
        category=project.category,
        tags=project.tags or [],
        github_url=project.github_url,
        demo_url=project.demo_url,
        cover_image_url=project.cover_image_url,
        stars=project.stars,
        forks=project.forks,
        sort_order=project.sort_order,
        is_published=project.is_published,
        has_readme=bool(project.readme_markdown),
        readme_markdown=project.readme_markdown,
        readme_updated_at=project.readme_updated_at,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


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
    await db.delete(project)
    await db.commit()
    logger.info(f"Admin deleted project ID: {project_id}")
    return {"message": "Proje başarıyla silindi.", "id": project_id}


@router.post("/import-github-meta/{repo_name}")
async def import_github_meta(
    repo_name: str,
    _admin: dict = Depends(require_admin_csrf),
):
    """
    GitHub'dan yalnızca form alanlarını (açıklama, topics, diller, yıldız)
    tek seferlik doldurmak için yardımcı endpoint. README çekmez.
    """
    from app.core.config import settings
    owner = getattr(settings, "GITHUB_OWNER", "omerabali")
    url = f"https://api.github.com/repos/{owner}/{repo_name.strip()}"
    headers = {"User-Agent": "portfolio-admin"}
    if settings.GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {settings.GITHUB_TOKEN}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(url, headers=headers)
            if res.status_code == 404:
                raise HTTPException(status_code=404, detail="GitHub deposu bulunamadı.")
            if res.status_code != 200:
                raise HTTPException(
                    status_code=res.status_code,
                    detail=f"GitHub API hatası: {res.status_code}",
                )
            data = res.json()

            # Dilleri çek
            langs_res = await client.get(f"{url}/languages", headers=headers)
            languages = list(langs_res.json().keys()) if langs_res.status_code == 200 else []

            return {
                "repo_name": data.get("name", repo_name),
                "title": data.get("name", repo_name),
                "description": data.get("description", ""),
                "github_url": data.get("html_url", f"https://github.com/{owner}/{repo_name}"),
                "demo_url": data.get("homepage", None),
                "stars": data.get("stargazers_count", 0),
                "forks": data.get("forks_count", 0),
                "tags": languages or (data.get("topics") or []),
            }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Meta verisi alınamadı: {str(e)}")
