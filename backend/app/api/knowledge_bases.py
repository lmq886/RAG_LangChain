import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_role
from app.core.permissions import permission_engine
from app.core.config import settings
from app.rag.vectorstore import create_collection_if_not_exists, drop_collection
from app.models.models import User, KnowledgeBase, KBPermission

router = APIRouter(prefix="/kbs", tags=["知识库"])


class KBCreate(BaseModel):
    name: str
    description: str = ""
    is_public: bool = False
    chunk_size: int = 500


class KBUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    is_public: bool | None = None
    chunk_size: int | None = None


class KBResponse(BaseModel):
    id: int
    name: str
    description: str | None
    is_public: bool
    owner_id: int
    chunk_size: int

    class Config:
        from_attributes = True


class PermissionGrant(BaseModel):
    user_id: int | None = None
    role: str | None = None
    permission: str = "read"


@router.post("", response_model=KBResponse)
async def create_kb(
    req: KBCreate,
    user: User = Depends(require_role("super_admin", "kb_admin")),
    db: AsyncSession = Depends(get_db),
):
    import time
    collection_name = f"kb_{int(time.time() * 1000)}"
    create_collection_if_not_exists(collection_name)

    kb = KnowledgeBase(
        name=req.name,
        description=req.description,
        owner_id=user.id,
        is_public=req.is_public,
        milvus_collection=collection_name,
        chunk_size=req.chunk_size,
    )
    db.add(kb)
    await db.flush()

    perm = KBPermission(kb_id=kb.id, user_id=user.id, permission="admin", granted_by=user.id)
    db.add(perm)
    await db.commit()
    await db.refresh(kb)
    return kb


@router.get("", response_model=list[KBResponse])
async def list_kbs(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    kb_ids = await permission_engine.get_accessible_kb_ids(user, db)
    if not kb_ids:
        return []
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id.in_(kb_ids)))
    return result.scalars().all()


@router.get("/{kb_id}", response_model=KBResponse)
async def get_kb(kb_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if not await permission_engine.can_access_kb(user, kb_id, db):
        raise HTTPException(status_code=403, detail="无权访问此知识库")
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return kb


@router.put("/{kb_id}", response_model=KBResponse)
async def update_kb(
    kb_id: int, req: KBUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await permission_engine.can_admin_kb(user, kb_id, db):
        raise HTTPException(status_code=403, detail="无管理权限")
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    for field, value in req.model_dump(exclude_unset=True).items():
        setattr(kb, field, value)
    await db.commit()
    await db.refresh(kb)
    return kb


@router.delete("/{kb_id}")
async def delete_kb(kb_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if not await permission_engine.can_admin_kb(user, kb_id, db):
        raise HTTPException(status_code=403, detail="无管理权限")
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    drop_collection(kb.milvus_collection)

    upload_dir = Path(settings.UPLOAD_DIR) / str(kb_id)
    if upload_dir.exists():
        shutil.rmtree(upload_dir, ignore_errors=True)

    await db.delete(kb)
    await db.commit()
    return {"detail": "已删除"}


@router.post("/{kb_id}/permissions")
async def grant_permission(
    kb_id: int, req: PermissionGrant,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await permission_engine.can_admin_kb(user, kb_id, db):
        raise HTTPException(status_code=403, detail="无管理权限")
    if not req.user_id and not req.role:
        raise HTTPException(status_code=400, detail="必须指定 user_id 或 role")

    perm = KBPermission(
        kb_id=kb_id,
        user_id=req.user_id,
        role=req.role,
        permission=req.permission,
        granted_by=user.id,
    )
    db.add(perm)
    await db.commit()
    return {"detail": "授权成功"}


@router.delete("/{kb_id}/permissions/{perm_id}")
async def revoke_permission(
    kb_id: int, perm_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await permission_engine.can_admin_kb(user, kb_id, db):
        raise HTTPException(status_code=403, detail="无管理权限")
    result = await db.execute(select(KBPermission).where(KBPermission.id == perm_id, KBPermission.kb_id == kb_id))
    perm = result.scalar_one_or_none()
    if not perm:
        raise HTTPException(status_code=404, detail="权限不存在")
    await db.delete(perm)
    await db.commit()
    return {"detail": "已撤销授权"}
