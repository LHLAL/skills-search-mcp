"""Embedding 提供商模块"""

from typing import Optional
from pathlib import Path
import json
import hashlib

from openai import AsyncOpenAI

from ..config import settings


class EmbeddingProvider:
    """
    Embedding 提供商

    支持 OpenAI、Azure OpenAI、OpenRouter 等兼容 API
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        cache_dir: Optional[Path] = None,
    ):
        self.api_key = api_key or settings.openai_api_key or ""
        self.base_url = base_url or settings.embedding_base_url or settings.openai_base_url
        self.model = model or settings.embedding_model
        self.embedding_dim = settings.embedding_dim
        self.cache_dir = cache_dir or (Path.home() / ".skills-search-mcp" / "embeddings")
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )
        self._cache: dict[str, list[float]] = {}

    def _cache_key(self, text: str) -> str:
        """生成缓存键"""
        return hashlib.sha256(text.encode()).hexdigest()

    def _load_cache(self) -> None:
        """加载缓存"""
        cache_file = self.cache_dir / "embeddings.json"
        if cache_file.exists():
            try:
                self._cache = json.loads(cache_file.read_text())
            except Exception:
                self._cache = {}

    def _save_cache(self) -> None:
        """保存缓存"""
        cache_file = self.cache_dir / "embeddings.json"
        try:
            cache_file.write_text(json.dumps(self._cache))
        except Exception:
            pass

    async def embed(self, text: str) -> list[float]:
        """
        生成单个文本的嵌入向量

        Args:
            text: 输入文本

        Returns:
            嵌入向量列表
        """
        cache_key = self._cache_key(text)

        # 检查内存缓存
        if cache_key in self._cache:
            return self._cache[cache_key]

        # 检查磁盘缓存
        self._load_cache()
        if cache_key in self._cache:
            return self._cache[cache_key]

        # 调用 API
        response = await self._client.embeddings.create(
            model=self.model,
            input=text,
        )

        embedding = response.data[0].embedding

        # 更新缓存
        self._cache[cache_key] = embedding
        self._save_cache()

        return embedding

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """
        批量生成嵌入向量

        Args:
            texts: 输入文本列表

        Returns:
            嵌入向量列表
        """
        self._load_cache()
        results = []
        uncached_texts = []
        uncached_indices = []

        # 检查缓存
        for i, text in enumerate(texts):
            cache_key = self._cache_key(text)
            if cache_key in self._cache:
                results.append((i, self._cache[cache_key]))
            else:
                uncached_texts.append(text)
                uncached_indices.append(i)

        # 批量获取未缓存的
        if uncached_texts:
            try:
                response = await self._client.embeddings.create(
                    model=self.model,
                    input=uncached_texts,
                )
                new_embeddings = [item.embedding for item in response.data]

                # 更新缓存
                for text, embedding in zip(uncached_texts, new_embeddings):
                    cache_key = self._cache_key(text)
                    self._cache[cache_key] = embedding

                self._save_cache()

                # 合并结果
                for idx, emb in zip(uncached_indices, new_embeddings):
                    results.append((idx, emb))

            except Exception as e:
                # 失败时使用零向量
                for idx in uncached_indices:
                    results.append((idx, [0.0] * self.embedding_dim))

        # 按原始顺序返回
        results.sort(key=lambda x: x[0])
        return [emb for _, emb in results]