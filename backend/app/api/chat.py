import json
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.permissions import permission_engine
from app.core.rate_limit import rate_limiter
from app.models.models import User, Conversation, Message
from app.rag.chain import rag_stream

router = APIRouter(prefix="/chat", tags=["对话"])


class ChatRequest(BaseModel):
    message: str
    conversation_id: int | None = None
    kb_ids: list[int] | None = None


@router.post("")
async def chat(req: ChatRequest, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await rate_limiter(request)
    if req.conversation_id:
        result = await db.execute(
            select(Conversation).where(Conversation.id == req.conversation_id, Conversation.user_id == user.id)
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise HTTPException(status_code=404, detail="对话不存在")
    else:
        conversation = Conversation(user_id=user.id, title=req.message[:50], kb_ids=json.dumps(req.kb_ids or []))
        db.add(conversation)
        await db.flush()

    if req.kb_ids:
        accessible_kb_ids = req.kb_ids
    else:
        accessible_kb_ids = await permission_engine.get_accessible_kb_ids(user, db)

    history_result = await db.execute(
        select(Message).where(Message.conversation_id == conversation.id).order_by(desc(Message.id)).limit(10)
    )
    history_msgs = list(reversed(history_result.scalars().all()))
    history = [{"role": m.role, "content": m.content} for m in history_msgs]

    user_msg = Message(conversation_id=conversation.id, role="user", content=req.message)
    db.add(user_msg)
    await db.commit()

    conversation_id = conversation.id

    async def event_stream():
        from app.core.database import async_session

        full_response = ""
        sources = []
        async for chunk, chunk_sources in rag_stream(req.message, accessible_kb_ids, history, user.id, db, user):
            full_response += chunk
            if chunk_sources and not sources:
                sources = chunk_sources
            yield f"data: {json.dumps({'type': 'chunk', 'content': chunk}, ensure_ascii=False)}\n\n"

        async with async_session() as new_db:
            assistant_msg = Message(
                conversation_id=conversation_id,
                role="assistant",
                content=full_response,
                sources=json.dumps(sources, ensure_ascii=False),
            )
            new_db.add(assistant_msg)
            await new_db.commit()

        yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
