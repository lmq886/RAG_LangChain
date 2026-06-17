import os
import re
import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.permissions import permission_engine
from app.core.config import settings
from app.models.models import User, Document, KnowledgeBase
from app.document.indexer import index_document

router = APIRouter(tags=["文档"])

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".md", ".txt", ".csv", ".xlsx"}


def sanitize_filename(filename: str) -> str:
    filename = re.sub(r'[/\\:*?"<>|]', '_', filename)
    return filename[:255]


class DocResponse(BaseModel):
    id: int
    kb_id: int
    filename: str
    file_type: str
    file_size: int | None
    status: str
    chunk_count: int

    class Config:
        from_attributes = True


@router.post("/kbs/{kb_id}/docs", response_model=DocResponse)
async def upload_doc(
    kb_id: int,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await permission_engine.can_admin_kb(user, kb_id, db):
        raise HTTPException(status_code=403, detail="无管理权限")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: {suffix}，允许: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    content = await file.read()
    if len(content) > settings.max_file_size_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"文件过大: {len(content) / 1024 / 1024:.1f}MB，最大: {settings.MAX_FILE_SIZE_MB}MB"
        )

    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = result.scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    safe_name = sanitize_filename(file.filename)
    upload_dir = Path(settings.UPLOAD_DIR) / str(kb_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    file_path = upload_dir / safe_name
    file_path.write_bytes(content)

    doc = Document(
        kb_id=kb_id,
        filename=safe_name,
        file_type=suffix.lstrip("."),
        file_size=len(content),
        status="processing",
        uploaded_by=user.id,
    )
    db.add(doc)
    await db.flush()

    try:
        chunk_count = await asyncio.to_thread(
            index_document, doc.id, str(file_path), kb_id, kb.chunk_size
        )
        doc.status = "ready"
        doc.chunk_count = chunk_count
    except Exception as e:
        doc.status = "failed"
        doc.chunk_count = 0

    await db.commit()
    await db.refresh(doc)
    return doc


@router.get("/kbs/{kb_id}/docs", response_model=list[DocResponse])
async def list_docs(
    kb_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await permission_engine.can_access_kb(user, kb_id, db):
        raise HTTPException(status_code=403, detail="无权访问此知识库")
    result = await db.execute(select(Document).where(Document.kb_id == kb_id))
    return result.scalars().all()


@router.get("/docs/{doc_id}/preview")
async def preview_doc(
    doc_id: int,
    offset: int = 0,
    limit: int = 10000,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    if not await permission_engine.can_admin_kb(user, doc.kb_id, db):
        raise HTTPException(status_code=403, detail="无管理权限")

    file_path = Path(settings.UPLOAD_DIR) / str(doc.kb_id) / doc.filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="文件不存在")

    file_size = file_path.stat().st_size
    content = file_path.read_text(encoding="utf-8", errors="ignore")
    content = content[offset:offset + limit]

    return {
        "filename": doc.filename,
        "content": content,
        "total_size": file_size,
        "offset": offset,
        "has_more": offset + limit < file_size,
    }


@router.delete("/docs/{doc_id}")
async def delete_doc(
    doc_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    if not await permission_engine.can_admin_kb(user, doc.kb_id, db):
        raise HTTPException(status_code=403, detail="无管理权限")

    from app.rag.vectorstore import delete_by_doc_id
    try:
        delete_by_doc_id(f"kb_{doc.kb_id}", doc_id)
    except Exception:
        pass

    file_path = Path(settings.UPLOAD_DIR) / str(doc.kb_id) / doc.filename
    if file_path.exists():
        file_path.unlink()

    await db.delete(doc)
    await db.commit()
    return {"detail": "已删除"}
