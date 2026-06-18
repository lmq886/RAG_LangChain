from typing import AsyncGenerator

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from sqlalchemy import select
from app.rag.llm import get_llm
from app.rag.retriever import Retriever
from app.core.desensitize import desensitize_engine, StreamingRestorer
from app.core.config import settings
from app.core.permissions import permission_engine
from app.models.models import User

SYSTEM_PROMPT = """你是一个智能问答助手。请基于以下参考资料回答用户的问题。

规则：
1. 仅基于提供的参考资料回答，不要编造信息
2. 如果参考资料中没有相关信息，请明确说明
3. 回答时标注引用来源
4. 使用中文回答"""

QUERY_REWRITE_PROMPT = """基于以下对话历史，将用户的最新问题改写为一个独立、完整的检索查询。

要求：
1. 如果问题已经很完整，直接返回原问题
2. 如果问题包含代词（它、这个、那个等）或省略，根据历史补全
3. 只返回改写后的查询，不要添加任何解释

对话历史：
{history}

最新问题：{query}

改写后的查询："""


async def rewrite_query(query: str, history: list[dict] | None = None) -> str:
    if not history or len(history) < 2:
        return query

    history_text = ""
    for msg in history[-6:]:
        role = "用户" if msg["role"] == "user" else "助手"
        history_text += f"{role}: {msg['content']}\n"

    if not history_text.strip():
        return query

    llm = get_llm(streaming=False)
    prompt = QUERY_REWRITE_PROMPT.format(history=history_text, query=query)

    try:
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        rewritten = response.content.strip()
        if rewritten and len(rewritten) > 5:
            return rewritten
    except Exception:
        pass

    return query


def build_context(results: list[dict]) -> str:
    parts = []
    for i, r in enumerate(results, 1):
        source = r["metadata"].get("source_file", f"文档{r['doc_id']}")
        page = r["metadata"].get("page", "")
        page_info = f" (第{page}页)" if page else ""
        parts.append(f"[{i}] 来源: {source}{page_info}\n{r['content']}")
    return "\n\n".join(parts)


def build_sources(results: list[dict]) -> list[dict]:
    sources = []
    for r in results:
        sources.append({
            "doc_id": r["doc_id"],
            "chunk_index": r["chunk_index"],
            "score": r["score"],
            "source_file": r["metadata"].get("source_file", ""),
            "page": r["metadata"].get("page"),
        })
    return sources


async def rag_stream(
    query: str,
    accessible_kb_ids: list[int],
    history: list[dict] | None = None,
    user_id: int | None = None,
    db = None,
    user: User = None,
) -> AsyncGenerator[tuple[str, list[dict]], None]:
    search_query = await rewrite_query(query, history)

    all_results = []
    for kb_id in accessible_kb_ids:
        collection_name = f"kb_{kb_id}"
        try:
            retriever = Retriever(collection_name, top_k=settings.RETRIEVAL_TOP_K)
            results = retriever.retrieve(search_query)
            all_results.extend(results)
        except Exception:
            continue

    # 文档级权限过滤
    if user and db:
        filtered_results = []
        for result in all_results:
            doc_id = result.get("doc_id")
            if doc_id and not await permission_engine.is_doc_denied(user, doc_id, db):
                filtered_results.append(result)
        all_results = filtered_results

    all_results.sort(key=lambda x: x["score"], reverse=True)
    all_results = all_results[:settings.RETRIEVAL_TOP_K]

    sources = build_sources(all_results)
    context = build_context(all_results) if all_results else "暂无相关参考资料。"

    history_messages = []
    if history:
        for msg in history[-5:]:
            if msg["role"] == "user":
                history_messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                history_messages.append(AIMessage(content=msg["content"]))

    llm = get_llm(streaming=True)

    if desensitize_engine.should_mask(settings.LLM_PROVIDER):
        q_result = desensitize_engine.mask(query)
        c_result = desensitize_engine.mask(context)
        merged_map = {**q_result.mapping, **c_result.mapping}
        query_masked = q_result.text
        context_masked = c_result.text
    else:
        query_masked = query
        context_masked = context
        merged_map = {}

    lc_messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        *history_messages,
        SystemMessage(content=f"参考资料:\n{context_masked}"),
        HumanMessage(content=query_masked),
    ]

    full_response = ""
    restorer = StreamingRestorer(merged_map) if merged_map else None

    async for chunk in llm.astream(lc_messages):
        token = chunk.content
        full_response += token
        if restorer:
            yield restorer.process(token), sources
        else:
            yield token, sources

    if restorer:
        remaining = restorer.flush()
        if remaining:
            yield remaining, sources
