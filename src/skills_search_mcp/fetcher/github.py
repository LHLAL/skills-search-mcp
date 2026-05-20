"""GitHub API 客户端模块"""

from typing import Optional
from dataclasses import dataclass
import re
import httpx

from ..storage.database import Skill


@dataclass
class GitHubSkill:
    """GitHub 仓库中的 skill"""
    name: str
    directory: str
    description: str
    readme_url: str
    content: str


class GitHubClient:
    """GitHub API 客户端，用于发现仓库中的 skills"""

    def __init__(self, token: Optional[str] = None):
        self._client: Optional[httpx.AsyncClient] = None
        self._token = token

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            headers = {"User-Agent": "skills-search-mcp/1.0"}
            if self._token:
                headers["Authorization"] = f"token {self._token}"
            self._client = httpx.AsyncClient(timeout=60.0, headers=headers)
        return self._client

    async def discover_skills(
        self,
        owner: str,
        repo: str,
        branch: str = "main",
    ) -> list[Skill]:
        """发现仓库中的所有 skills"""
        # 1. 获取文件树
        tree = await self._get_file_tree(owner, repo, branch)

        # 2. 找出 SKILL.md 路径
        skill_paths = [
            item["path"]
            for item in tree
            if item["path"].endswith("/SKILL.md") or item["path"] == "SKILL.md"
        ]

        # 3. 读取内容
        skills = []
        for path in skill_paths:
            try:
                skill = await self._read_skill(owner, repo, branch, path)
                if skill:
                    skills.append(skill)
            except Exception:
                pass

        return skills

    async def _get_file_tree(
        self,
        owner: str,
        repo: str,
        branch: str,
    ) -> list[dict]:
        url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}"
        params = {"recursive": "1"}
        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            return response.json().get("tree", [])
        except Exception:
            return []

    async def _read_skill(
        self,
        owner: str,
        repo: str,
        branch: str,
        path: str,
    ) -> Optional[Skill]:
        """读取单个 SKILL.md"""
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
        try:
            response = await self.client.get(url)
            if response.status_code == 404:
                return None

            content = response.text
            name, description, tags = self._parse_frontmatter(content)
            directory = path.rsplit("/", 1)[0] if "/" in path else repo

            return Skill(
                id=f"github:{owner}/{repo}:{directory}",
                name=name or directory,
                directory=directory,
                description=description or "",
                content=content,
                repo_owner=owner,
                repo_name=repo,
                repo_branch=branch,
                readme_url=f"https://github.com/{owner}/{repo}/blob/{branch}/{path}",
                source="github",
                tags=tags,
            )
        except Exception:
            return None

    def _parse_frontmatter(self, content: str) -> tuple[str, str, list[str]]:
        """解析 SKILL.md frontmatter"""
        name, description, tags = "", "", []

        if content.startswith("---"):
            parts = content[3:].split("---", 1)
            if len(parts) == 2:
                for line in parts[0].split("\n"):
                    line = line.strip()
                    if line.startswith("name:"):
                        name = line[5:].strip().strip('"\'')
                    elif line.startswith("description:"):
                        description = line[12:].strip().strip('"\'')
                    elif line.startswith("tags:"):
                        tags = re.findall(r"[-\*]?\s*(\w+)", line[5:])

        return name, description, tags

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None