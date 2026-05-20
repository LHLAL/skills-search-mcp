"""skills.sh API 客户端模块"""

from typing import Optional
from dataclasses import dataclass
import httpx

from ..storage.database import Skill


@dataclass
class SkillsShSkill:
    """skills.sh 中的 skill"""
    id: str
    name: str
    skill_id: str
    source: str
    installs: int
    description: str = ""


class SkillsShClient:
    """
    skills.sh API 客户端

    API 文档: https://skills.sh/api
    """

    BASE_URL = "https://skills.sh/api"

    def __init__(self):
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                headers={"User-Agent": "skills-search-mcp/1.0"},
            )
        return self._client

    async def search(
        self,
        query: str,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[SkillsShSkill], int]:
        """
        搜索 skills.sh

        Returns:
            (skills, total_count)
        """
        url = f"{self.BASE_URL}/search"
        params = {"q": query, "limit": limit, "offset": offset}

        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            skills = [
                SkillsShSkill(
                    id=item["id"],
                    name=item["name"],
                    skill_id=item.get("skillId", item["id"]),
                    source=item.get("source", ""),
                    installs=item.get("installs", 0),
                    description=item.get("description", ""),
                )
                for item in data.get("skills", [])
            ]

            total = data.get("count", len(skills))
            return skills, total
        except Exception:
            return [], 0

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None