"""Skills 检索引擎模块"""

from typing import Optional
import json
from dataclasses import dataclass

from ..storage.database import SkillsDatabase, Skill
from ..embedding.provider import EmbeddingProvider


@dataclass
class SearchResult:
    """检索结果"""
    skill_id: str
    name: str
    description: str
    directory: str
    tags: list[str]
    repo_owner: Optional[str]
    repo_name: Optional[str]
    readme_url: Optional[str]
    content: str
    source: str
    installs: int

    bm25_score: float = 0.0
    vector_score: float = 0.0
    combined_score: float = 0.0


class RetrievalEngine:
    """
    检索引擎

    组合 BM25 和向量检索，提供混合检索能力
    """

    def __init__(
        self,
        db: SkillsDatabase,
        embedding_provider: EmbeddingProvider,
        bm25_weight: float = 0.3,
        vector_weight: float = 0.7,
    ):
        self.db = db
        self.embedding = embedding_provider
        self.bm25_weight = bm25_weight
        self.vector_weight = vector_weight

    async def search(
        self,
        query: str,
        top_k: int = 8,
        bm25_top_k: int = 50,
        vector_top_k: int = 50,
    ) -> list[SearchResult]:
        """
        搜索 skills (混合检索)

        Args:
            query: 搜索查询
            top_k: 返回数量
            bm25_top_k: BM25 候选数量
            vector_top_k: 向量候选数量

        Returns:
            排序后的检索结果
        """
        # 1. BM25 检索
        bm25_raw = self.db.search_bm25(query, limit=bm25_top_k)
        bm25_map = {
            row["id"]: self._row_to_result(row, is_bm25=True)
            for row in bm25_raw
        }

        # 2. 向量检索
        vector_raw = []
        try:
            query_embedding = await self.embedding.embed(query)
            vector_raw = self.db.search_vector(query_embedding, limit=vector_top_k)
        except Exception:
            pass

        vector_map = {
            row["id"]: self._row_to_result(row, is_vector=True)
            for row in vector_raw
        }

        # 3. 合并结果
        all_ids = set(bm25_map.keys()) | set(vector_map.keys())
        results = []

        for skill_id in all_ids:
            bm25_r = bm25_map.get(skill_id)
            vector_r = vector_map.get(skill_id)

            # 计算归一化分数
            bm25_norm = 0.0
            vector_norm = 0.0

            if bm25_r:
                # BM25 分数越低越好，转换为 0-1
                bm25_norm = max(0, 1.0 - bm25_r.bm25_score / 50.0)

            if vector_r:
                vector_norm = vector_r.vector_score

            # 组合分数
            combined = (
                self.bm25_weight * bm25_norm +
                self.vector_weight * vector_norm
            )

            result = bm25_r if bm25_r else vector_r
            if result:
                result = SearchResult(
                    skill_id=result.skill_id,
                    name=result.name,
                    description=result.description,
                    directory=result.directory,
                    tags=result.tags,
                    repo_owner=result.repo_owner,
                    repo_name=result.repo_name,
                    readme_url=result.readme_url,
                    content=result.content,
                    source=result.source,
                    installs=result.installs,
                    bm25_score=bm25_norm,
                    vector_score=vector_norm,
                    combined_score=combined,
                )
                results.append(result)

        # 4. 排序并返回 top_k
        results.sort(key=lambda r: r.combined_score, reverse=True)
        return results[:top_k]

    def _row_to_result(
        self,
        row: dict,
        is_bm25: bool = False,
        is_vector: bool = False,
    ) -> SearchResult:
        """将数据库行转换为结果对象"""
        tags = []
        if row.get("tags"):
            try:
                tags = json.loads(row["tags"])
            except (json.JSONDecodeError, TypeError):
                tags = []

        return SearchResult(
            skill_id=row["id"],
            name=row["name"],
            description=row.get("description", ""),
            directory=row.get("directory", ""),
            tags=tags,
            repo_owner=row.get("repo_owner"),
            repo_name=row.get("repo_name"),
            readme_url=row.get("readme_url"),
            content=row.get("content", ""),
            source=row.get("source", "unknown"),
            installs=row.get("installs", 0),
            bm25_score=row.get("bm25_rank", 1.0) if is_bm25 else 0.0,
            vector_score=row.get("similarity", 0.0) if is_vector else 0.0,
        )