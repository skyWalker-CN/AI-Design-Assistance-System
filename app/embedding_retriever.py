from __future__ import annotations

import math
import json
import os
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import structlog

logger = structlog.get_logger()


class LocalVectorStore:
    """本地向量存储，使用 SQLite + JSON 文件存储向量"""

    def __init__(self, db_dir: str = "data/vectors"):
        self.db_dir = db_dir
        Path(db_dir).mkdir(parents=True, exist_ok=True)

    def _get_store_path(self, kb_id: str) -> str:
        return os.path.join(self.db_dir, f"{kb_id}.json")

    def save_vector(self, kb_id: str, chunk_id: str, vector: List[float], metadata: Dict):
        """保存向量到本地文件"""
        path = self._get_store_path(kb_id)
        store = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                store = json.load(f)
        store[chunk_id] = {"vector": vector, "metadata": metadata}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False)

    def load_vectors(self, kb_id: str) -> Dict[str, Dict]:
        """加载知识库的所有向量"""
        path = self._get_store_path(kb_id)
        if not os.path.exists(path):
            return {}
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def delete_vectors(self, kb_id: str, chunk_ids: Optional[List[str]] = None):
        """删除向量"""
        path = self._get_store_path(kb_id)
        if chunk_ids is None:
            if os.path.exists(path):
                os.remove(path)
            return
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                store = json.load(f)
            for cid in chunk_ids:
                store.pop(cid, None)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(store, f, ensure_ascii=False)


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """计算两个向量的余弦相似度"""
    if not vec_a or not vec_b:
        return 0.0
    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot_product / (norm_a * norm_b)


class EmbeddingRetriever:
    """基于 Embedding 向量的检索器"""

    def __init__(self, db_session, vector_store: LocalVectorStore, ollama_client):
        self.db = db_session
        self.vector_store = vector_store
        self.ollama = ollama_client

    async def search(
        self,
        kb_ids: List[str],
        query: str,
        top_k: int = 5,
    ) -> List[Dict]:
        """基于向量相似度的检索"""
        try:
            # 1. 获取查询向量
            query_vectors = await self.ollama.embed([query])
            if not query_vectors:
                return []
            query_vec = query_vectors[0]
        except Exception as e:
            logger.warning("Embedding search failed, falling back to keyword", error=str(e))
            return []

        # 2. 加载所有相关向量
        all_chunks = []
        for kb_id in kb_ids:
            vectors = self.vector_store.load_vectors(kb_id)
            for chunk_id, data in vectors.items():
                all_chunks.append({
                    "chunk_id": chunk_id,
                    "vector": data["vector"],
                    **data["metadata"],
                })

        # 3. 计算相似度并排序
        scored = []
        for chunk in all_chunks:
            score = cosine_similarity(query_vec, chunk["vector"])
            if score > 0:
                scored.append({"score": round(score, 4), **chunk})

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    async def index_chunk(
        self,
        kb_id: str,
        chunk_id: str,
        content: str,
        metadata: Dict,
    ):
        """为单个 chunk 生成向量并存储"""
        try:
            vectors = await self.ollama.embed([content])
            if vectors:
                self.vector_store.save_vector(kb_id, chunk_id, vectors[0], metadata)
                logger.info("Chunk indexed", chunk_id=chunk_id, kb_id=kb_id)
        except Exception as e:
            logger.warning("Failed to index chunk", chunk_id=chunk_id, error=str(e))
