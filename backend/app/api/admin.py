from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_role
from app.core.security import hash_password
from app.models.models import User, UserRole, KnowledgeBase, Document, Conversation

router = APIRouter(prefix="/admin", tags=["管理后台"])


class UserRoleUpdate(BaseModel):
    role: str


class UserActiveUpdate(BaseModel):
    is_active: bool


class UserCreate(BaseModel):
    username: str
    password: str
    role: str = "user"


@router.get("/users")
async def list_users(
    user: User = Depends(require_role("super_admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User))
    users = result.scalars().all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "is_active": u.is_active,
            "role": u.roles[0].role if u.roles else "user",
        }
        for u in users
    ]


@router.post("/users")
async def create_user(
    req: UserCreate,
    user: User = Depends(require_role("super_admin")),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(User).where(User.username == req.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="用户名已存在")

    new_user = User(username=req.username, hashed_password=hash_password(req.password))
    db.add(new_user)
    await db.flush()

    role = UserRole(user_id=new_user.id, role=req.role)
    db.add(role)
    await db.commit()

    return {"id": new_user.id, "username": new_user.username, "role": req.role}


@router.put("/users/{user_id}/role")
async def update_user_role(
    user_id: int,
    req: UserRoleUpdate,
    user: User = Depends(require_role("super_admin")),
    db: AsyncSession = Depends(get_db),
):
    if req.role not in ("user", "kb_admin", "super_admin"):
        raise HTTPException(status_code=400, detail="无效的角色")

    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")

    role_result = await db.execute(select(UserRole).where(UserRole.user_id == user_id))
    user_role = role_result.scalar_one_or_none()
    if user_role:
        user_role.role = req.role
    else:
        db.add(UserRole(user_id=user_id, role=req.role))

    await db.commit()
    return {"detail": "已更新"}


@router.put("/users/{user_id}/active")
async def toggle_user_active(
    user_id: int,
    req: UserActiveUpdate,
    user: User = Depends(require_role("super_admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="不能禁用自己的账户")
    target.is_active = req.is_active
    await db.commit()
    return {"detail": "已更新"}


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: int,
    user: User = Depends(require_role("super_admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="不能删除自己")
    await db.delete(target)
    await db.commit()
    return {"detail": "已删除"}


@router.get("/stats")
async def get_stats(
    user: User = Depends(require_role("super_admin")),
    db: AsyncSession = Depends(get_db),
):
    users_count = (await db.execute(select(func.count(User.id)))).scalar() or 0
    kbs_count = (await db.execute(select(func.count(KnowledgeBase.id)))).scalar() or 0
    docs_count = (await db.execute(select(func.count(Document.id)))).scalar() or 0
    convs_count = (await db.execute(select(func.count(Conversation.id)))).scalar() or 0

    return {
        "totalUsers": users_count,
        "totalKBs": kbs_count,
        "totalDocs": docs_count,
        "totalConversations": convs_count,
    }
