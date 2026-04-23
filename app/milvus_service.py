from __future__ import annotations

from typing import Dict, List, Optional

import structlog

from app.config import settings

logger = structlog.get_logger()


class MilvusManager:
    """Milvus 向量库管理器，支持 Collection 创建、向量插入和检索"""

    def __init__(self):
        self.uri = settings.milvus_uri
        self._client = None
        self._collections = {}

    def _get_client(self):
        """获取 Milvus 客户端（延迟初始化）"""
        if self._client is None:
            try:
                from pymilvus import MilvusClient
                self._client = MilvusClient(uri=self.uri)
                logger.info("Milvus client initialized", uri=self.uri)
            except ImportError:
                logger.warning("pymilvus not installed, vector search disabled")
                return None
            except Exception as e:
                logger.error("Failed to connect to Milvus", error=str(e))
                return None
        return self._client

    def ensure_collection(self, name: str, dim: int = 1024):
        """确保 Collection 存在，不存在则创建"""
        client = self._get_client()
        if client is None:
            return

        if client.has_collection(name):
            logger.info("Collection already exists", name=name)
            self._collections[name] = {"dim": dim}
            return

        # 创建 Collection
        schema = client.create_schema(auto_id=False, enable_dynamic_field=True)
        schema.add_field("id", "VARCHAR", max_length=64, is_primary=True)
        schema.add_field("vector", "FLOAT_VECTOR", dim=dim)
        schema.add_field("text", "VARCHAR", max_length=4096)
        schema.add_field("doc_id", "VARCHAR", max_length=64)
        schema.add_field("kb_id", "VARCHAR", max_length=64)
        schema.add_field("chunk_index", "INT64")
        schema.add_field("metadata", "JSON")

        index_params = client.prepare_index_params()
        index_params.add_index(
            field_name="vector",
            index_type="HNSW",
            metric_type="COSINE",
            params={"M": 16, "efConstruction": 256},
        )

        client.create_collection(
            collection_name=name,
            schema=schema,
            index_params=index_params,
        )

        self._collections[name] = {"dim": dim}
        logger.info("Collection created", name=name, dim=dim)

    def insert_vectors(
        self,
        collection_name: str,
        vectors: List[Dict],
    ) -> bool:
        """
        插入向量数据

        vectors 格式:
        [
            {
                "id": "chunk_uuid",
                "vector": [0.1, 0.2, ...],
                "text": "chunk content",
                "doc_id": "document_uuid",
                "kb_id": "kb_uuid",
                "chunk_index": 0,
                "metadata": {"filename": "...", "source_url": "..."}
            }
        ]
        """
        client = self._get_client()
        if client is None:
            return False

        try:
            client.insert(collection_name=collection_name, data=vectors)
            logger.info("Vectors inserted", collection=collection_name, count=len(vectors))
            return True
        except Exception as e:
            logger.error("Failed to insert vectors", collection=collection_name, error=str(e))
            return False

    def search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 5,
        filter_expr: Optional[str] = None,
    ) -> List[Dict]:
        """向量检索"""
        client = self._get_client()
        if client is None:
            return []

        try:
            search_params = {"metric_type": "COSINE", "params": {"ef": 64}}
            results = client.search(
                collection_name=collection_name,
                data=[query_vector],
                anns_field="vector",
                search_params=search_params,
                limit=top_k,
                filter=filter_expr,
                output_fields=["id", "text", "doc_id", "kb_id", "chunk_index", "metadata"],
            )

            # 格式化返回结果
            formatted = []
            for hits in results:
                for hit in hits:
                    formatted.append({
                        "id": hit.get("id"),
                        "score": hit.get("distance", 0),
                        "text": hit.get("text", ""),
                        "doc_id": hit.get("doc_id"),
                        "kb_id": hit.get("kb_id"),
                        "chunk_index": hit.get("chunk_index"),
                        "metadata": hit.get("metadata", {}),
                    })
            return formatted

        except Exception as e:
            logger.error("Vector search failed", collection=collection_name, error=str(e))
            return []

    def delete_vectors(self, collection_name: str, ids: List[str]) -> bool:
        """删除向量"""
        client = self._get_client()
        if client is None:
            return False

        try:
            filter_expr = f"id in {ids}"
            client.delete(collection_name=collection_name, filter=filter_expr)
            logger.info("Vectors deleted", collection=collection_name, count=len(ids))
            return True
        except Exception as e:
            logger.error("Failed to delete vectors", collection=collection_name, error=str(e))
            return False

    def is_available(self) -> bool:
        """检查 Milvus 是否可用"""
        try:
            client = self._get_client()
            if client is None:
                return False
            client.list_collections()
            return True
        except Exception:
            return False

    def close(self):
        """关闭连接"""
        if self._client is not None:
            self._client.close()
            self._client = None


# 全局单例
_milvus_manager: Optional[MilvusManager] = None


def get_milvus_manager() -> MilvusManager:
    """获取 Milvus 管理器单例"""
    global _milvus_manager
    if _milvus_manager is None:
        _milvus_manager = MilvusManager()
    return _milvus_manager
