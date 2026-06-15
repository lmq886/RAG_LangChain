from typing import AsyncGenerator

from app.rag.llm import get_llm
from app.rag.retriever import Retriever
from app.core.desensitize import desensitize_engine
from app.core.config import settings

SYSTEM_PROMPT = """你是一个智能问答助手。请基于以下参考资料回答用户的问题。

规则：
1. 仅基于提供的参考资料回答，不要编造信息
2. 如果参考资料中没有相关信息，请明确说明
3. 回答时标注引用来源
4. 使用中文回答"""


def build_context(results: list[dict]) -> str:
    parts = []
    for i, r in enumerate(results, 1):
        source = r["metadata"].get("source_file", f"文档{r['doc_id']}")
        page = r["metadata"].get("page", "")
        page_info = f" (第{page}页)" if page else ""
        parts.append(f"[{i}] 来源: {source}{page_info}\n{r['content']}")
    return "\n\n".join(parts)


async def rag_stream(
    query: str,
    accessible_kb_ids: list[int],
    history: list[dict] | None = None,
    user_id: int | None = None,
) -> AsyncGenerator[str, None]:
    all_results = []
    for kb_id in accessible_kb_ids:
        collection_name = f"kb_{kb_id}"
        try:
            retriever = Retriever(collection_name, top_k=settings.RETRIEVAL_TOP_K)
            results = retriever.retrieve(query)
            all_results.extend(results)
        except Exception:
            continue

    all_results.sort(key=lambda x: x["score"], reverse=True)
    all_results = all_results[:settings.RETRIEVAL_TOP_K]

    context = build_context(all_results) if all_results else "暂无相关参考资料。"

    history_text = ""
    if history:
        for msg in history[-5:]:
            role = "用户" if msg["role"] == "user" else "助手"
            history_text += f"{role}: {msg['content']}\n"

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

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]
    if history_text:
        messages.append({"role": "system", "content": f"对话历史:\n{history_text}"})
    messages.append({"role": "system", "content": f"参考资料:\n{context_masked}"})
    messages.append({"role": "user", "content": query_masked})

    from langchain_core.messages import HumanMessage, SystemMessage

    lc_messages = []
    for m in messages:
        if m["role"] == "system":
            lc_messages.append(SystemMessage(content=m["content"]))
        else:
            lc_messages.append(HumanMessage(content=m["content"]))

    full_response = ""
    async for chunk in llm.astream(lc_messages):
        token = chunk.content
        full_response += token
        if merged_map:
            restored = desensitize_engine.restore(token, merged_map)
            yield restored
        else:
            yield token
