import json
import math
from collections import defaultdict
from typing import Any

from rank_bm25 import BM25Okapi

from app.rag.vectorstore import get_collection, create_collection_if_not_exists
from app.rag.embeddings import get_embeddings
from app.core.config import settings


class Retriever:

    def __init__(self, collection_name: str, top_k: int = None):
        self.collection_name = collection_name
        self.top_k = top_k or settings.RETRIEVAL_TOP_K
        self._embeddings = None

    @property
    def embeddings(self):
        if self._embeddings is None:
            self._embeddings = get_embeddings()
        return self._embeddings

    def retrieve(self, query: str, mode: str = None) -> list[dict[str, Any]]:
        mode = mode or settings.RETRIEVAL_MODE
        create_collection_if_not_exists(self.collection_name)
        col = get_collection(self.collection_name)

        if mode == "hybrid":
            return self._hybrid_retrieve(query, col)
        elif mode == "bm25":
            return self._bm25_retrieve(query, col)
        else:
            return self._vector_retrieve(query, col)

    def _vector_retrieve(self, query: str, col) -> list[dict[str, Any]]:
        query_vec = self.embeddings.embed_query(query)
        results = col.search(
            data=[query_vec],
            anns_field="embedding",
            param={"metric_type": "COSINE", "params": {"nprobe": 16}},
            limit=self.top_k,
            output_fields=["content", "doc_id", "chunk_index", "metadata"],
        )
        return self._parse_hits(results[0])

    def _bm25_retrieve(self, query: str, col) -> list[dict[str, Any]]:
        col.load()
        all_data = col.query(
            output_fields=["content", "doc_id", "chunk_index", "metadata"],
            limit=10000,
        )

        if not all_data:
            return []

        corpus = [item["content"] for item in all_data]
        tokenized_corpus = [list(doc) for doc in corpus]

        bm25 = BM25Okapi(tokenized_corpus)
        tokenized_query = list(query)
        scores = bm25.get_scores(tokenized_query)

        scored_items = list(zip(all_data, scores))
        scored_items.sort(key=lambda x: x[1], reverse=True)

        hits = []
        for item, score in scored_items[:self.top_k]:
            meta = {}
            try:
                meta = json.loads(item.get("metadata") or "{}")
            except (json.JSONDecodeError, TypeError):
                pass
            hits.append({
                "id": None,
                "score": float(score),
                "content": item.get("content", ""),
                "doc_id": item.get("doc_id"),
                "chunk_index": item.get("chunk_index"),
                "metadata": meta,
            })
        return hits

    def _hybrid_retrieve(self, query: str, col) -> list[dict[str, Any]]:
        vector_results = self._vector_retrieve(query, col)
        bm25_results = self._bm25_retrieve(query, col)

        return self._rrf_fusion(vector_results, bm25_results)

    def _rrf_fusion(self, list_a: list[dict], list_b: list[dict], k: int = 60) -> list[dict[str, Any]]:
        score_map: dict[str, dict] = {}

        for rank, item in enumerate(list_a):
            key = self._item_key(item)
            if key not in score_map:
                score_map[key] = {**item, "rrf_score": 0}
            score_map[key]["rrf_score"] += 1.0 / (k + rank + 1)

        for rank, item in enumerate(list_b):
            key = self._item_key(item)
            if key not in score_map:
                score_map[key] = {**item, "rrf_score": 0}
            score_map[key]["rrf_score"] += 1.0 / (k + rank + 1)

        results = list(score_map.values())
        results.sort(key=lambda x: x["rrf_score"], reverse=True)

        for item in results:
            item["score"] = item.pop("rrf_score")

        return results[:self.top_k]

    def _item_key(self, item: dict) -> str:
        doc_id = item.get("doc_id")
        chunk_index = item.get("chunk_index")
        content = item.get("content", "")[:50]
        return f"{doc_id}:{chunk_index}:{content}"

    def _parse_hits(self, hits) -> list[dict[str, Any]]:
        results = []
        for hit in hits:
            meta = {}
            try:
                meta = json.loads(hit.entity.get("metadata") or "{}")
            except (json.JSONDecodeError, TypeError):
                pass
            results.append({
                "id": hit.id,
                "score": hit.score,
                "content": hit.entity.get("content", ""),
                "doc_id": hit.entity.get("doc_id"),
                "chunk_index": hit.entity.get("chunk_index"),
                "metadata": meta,
            })
        return results
