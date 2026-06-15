import json
from typing import Any

from app.rag.vectorstore import get_collection, create_collection_if_not_exists
from app.rag.embeddings import get_embeddings


class Retriever:

    def __init__(self, collection_name: str, top_k: int = 5):
        self.collection_name = collection_name
        self.top_k = top_k
        self._embeddings = get_embeddings()

    def retrieve(self, query: str) -> list[dict[str, Any]]:
        create_collection_if_not_exists(self.collection_name)
        col = get_collection(self.collection_name)

        query_vec = self._embeddings.embed_query(query)

        results = col.search(
            data=[query_vec],
            anns_field="embedding",
            param={"metric_type": "COSINE", "params": {"nprobe": 16}},
            limit=self.top_k,
            output_fields=["content", "doc_id", "chunk_index", "metadata"],
        )

        hits = []
        for hit in results[0]:
            meta = {}
            try:
                meta = json.loads(hit.entity.get("metadata") or "{}")
            except (json.JSONDecodeError, TypeError):
                pass
            hits.append({
                "id": hit.id,
                "score": hit.score,
                "content": hit.entity.get("content", ""),
                "doc_id": hit.entity.get("doc_id"),
                "chunk_index": hit.entity.get("chunk_index"),
                "metadata": meta,
            })
        return hits
