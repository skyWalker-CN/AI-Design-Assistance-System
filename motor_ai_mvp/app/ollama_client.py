from __future__ import annotations

import json
from typing import AsyncIterator, Dict, Any, List, Optional

import httpx
import structlog

from app.config import settings

logger = structlog.get_logger()


class OllamaClient:
    """Ollama HTTP API 客户端，支持流式对话和 Embedding"""

    def __init__(self):
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model
        self.embed_model = getattr(settings, "ollama_embed_model", "bge-m3")
        self.timeout = settings.ollama_timeout
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.3,
        top_p: float = 0.9,
    ) -> str:
        """非流式对话，返回完整回答"""
        client = await self._get_client()
        payload = {
            "model": model or self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "top_p": top_p},
        }
        resp = await client.post(f"{self.base_url}/api/chat", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data.get("message", {}).get("content", "")

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.3,
        top_p: float = 0.9,
    ) -> AsyncIterator[str]:
        """流式对话，逐块返回回答内容"""
        client = await self._get_client()
        payload = {
            "model": model or self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature, "top_p": top_p},
        }
        async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                    if delta := chunk.get("message", {}).get("content", ""):
                        yield delta
                    if chunk.get("done"):
                        break
                except json.JSONDecodeError:
                    continue

    async def embed(self, texts: List[str], model: Optional[str] = None) -> List[List[float]]:
        """批量文本向量化，返回向量列表"""
        client = await self._get_client()
        vectors = []
        embed_model = model or self.embed_model

        # Ollama embed API 支持批量输入
        payload = {
            "model": embed_model,
            "input": texts,
        }
        resp = await client.post(f"{self.base_url}/api/embed", json=payload)
        resp.raise_for_status()
        data = resp.json()
        vectors = data.get("embeddings", [])
        return vectors

    async def is_available(self) -> bool:
        """检查 Ollama 服务是否可用"""
        try:
            client = await self._get_client()
            resp = await client.get(f"{self.base_url}/api/tags", timeout=5.0)
            return resp.status_code == 200
        except Exception:
            return False

    async def close(self):
        """关闭 HTTP 客户端"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None


# 全局单例（延迟初始化）
_ollama_client: Optional[OllamaClient] = None


def get_ollama_client() -> OllamaClient:
    """获取 Ollama 客户端单例"""
    global _ollama_client
    if _ollama_client is None:
        _ollama_client = OllamaClient()
    return _ollama_client
