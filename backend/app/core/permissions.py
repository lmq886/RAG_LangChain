from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    User, UserRole, KnowledgeBase, KBPermission, Document, DocumentPermission
)


class PermissionEngine:

    async def get_accessible_kb_ids(self, user: User, db: AsyncSession) -> list[int]:
        user_roles = [r.role for r in user.roles]

        if "super_admin" in user_roles:
            result = await db.execute(select(KnowledgeBase.id))
            return [row[0] for row in result.all()]

        accessible_ids: set[int] = set()

        public_result = await db.execute(
            select(KnowledgeBase.id).where(KnowledgeBase.is_public == True)
        )
        accessible_ids.update(row[0] for row in public_result.all())

        owned_result = await db.execute(
            select(KnowledgeBase.id).where(KnowledgeBase.owner_id == user.id)
        )
        accessible_ids.update(row[0] for row in owned_result.all())

        for role_name in user_roles:
            role_perm_result = await db.execute(
                select(KBPermission.kb_id).where(
                    KBPermission.role == role_name,
                    KBPermission.permission.in_(["read", "admin"]),
                )
            )
            accessible_ids.update(row[0] for row in role_perm_result.all())

        user_perm_result = await db.execute(
            select(KBPermission.kb_id).where(
                KBPermission.user_id == user.id,
                KBPermission.permission.in_(["read", "admin"]),
            )
        )
        accessible_ids.update(row[0] for row in user_perm_result.all())

        return list(accessible_ids)

    async def can_access_kb(self, user: User, kb_id: int, db: AsyncSession) -> bool:
        kb_ids = await self.get_accessible_kb_ids(user, db)
        return kb_id in kb_ids

    async def can_admin_kb(self, user: User, kb_id: int, db: AsyncSession) -> bool:
        user_roles = [r.role for r in user.roles]
        if "super_admin" in user_roles:
            return True

        result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
        kb = result.scalar_one_or_none()
        if kb and kb.owner_id == user.id:
            return True

        admin_perm = await db.execute(
            select(KBPermission).where(
                KBPermission.kb_id == kb_id,
                KBPermission.permission == "admin",
                or_(
                    KBPermission.user_id == user.id,
                    KBPermission.role.in_(user_roles),
                ),
            )
        )
        return admin_perm.scalar_one_or_none() is not None

    async def is_doc_denied(self, user: User, doc_id: int, db: AsyncSession) -> bool:
        result = await db.execute(
            select(DocumentPermission).where(
                DocumentPermission.doc_id == doc_id,
                DocumentPermission.user_id == user.id,
                DocumentPermission.permission == "deny",
            )
        )
        return result.scalar_one_or_none() is not None


permission_engine = PermissionEngine()
