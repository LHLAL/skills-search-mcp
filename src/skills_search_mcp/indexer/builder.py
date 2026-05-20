"""索引构建器模块"""

from pathlib import Path
from typing import Optional
from dataclasses import dataclass
import asyncio

from ..storage.database import SkillsDatabase, Skill
from ..fetcher.ccswitch import CCSwitchFetcher
from ..fetcher.skills_sh import SkillsShClient
from ..fetcher.github import GitHubClient
from ..embedding.provider import EmbeddingProvider


@dataclass
class IndexConfig:
    """索引配置"""
    use_ccswitch: bool = True
    use_skills_sh: bool = True
    use_github: bool = False
    github_repos: list[tuple[str, str]] = None
    embedding_batch_size: int = 32
    max_concurrent_fetches: int = 5


class IndexBuilder:
    """索引构建器"""

    DEFAULT_REPOS = [
        ("anthropics", "skills"),
        ("ComposioHQ", "awesome-claude-skills"),
    ]

    def __init__(
        self,
        db: SkillsDatabase,
        embedding_provider: EmbeddingProvider,
        config: Optional[IndexConfig] = None,
    ):
        self.db = db
        self.embedding = embedding_provider
        self.config = config or IndexConfig()

        if self.config.github_repos is None:
            self.config.github_repos = self.DEFAULT_REPOS

        self.ccswitch = CCSwitchFetcher()
        self.skills_sh = SkillsShClient()
        self.github = GitHubClient()

    async def build_index(self) -> dict:
        """
        构建完整索引

        Returns:
            索引构建结果统计
        """
        all_skills: list[Skill] = []
        ccswitch_count = 0
        skills_sh_count = 0
        github_count = 0

        # 1. 从 CC-Switch 获取
        if self.config.use_ccswitch:
            try:
                ccswitch_skills = await self.ccswitch.fetch_all()
                all_skills.extend(ccswitch_skills)
                ccswitch_count = len(ccswitch_skills)
            except Exception:
                pass

        # 2. 从 skills.sh 获取
        if self.config.use_skills_sh:
            skills_sh_skills = await self._fetch_from_skills_sh()
            all_skills.extend(skills_sh_skills)
            skills_sh_count = len(skills_sh_skills)

        # 3. 从 GitHub 获取
        if self.config.use_github:
            github_skills = await self._fetch_from_github()
            all_skills.extend(github_skills)
            github_count = len(github_skills)

        # 4. 去重
        seen = set()
        unique_skills = []
        for skill in all_skills:
            if skill.id not in seen:
                seen.add(skill.id)
                unique_skills.append(skill)

        # 5. 存储 skills
        for skill in unique_skills:
            self.db.upsert_skill(skill)

        # 6. 批量生成嵌入
        indexed_count = await self._index_embeddings(unique_skills)

        # 7. 更新配置
        self.db.set_config("last_index_time", str(int(asyncio.get_event_loop().time())))
        self.db.set_config("index_version", "1")

        return {
            "total_skills": len(unique_skills),
            "indexed_skills": indexed_count,
            "from_ccswitch": ccswitch_count,
            "from_skills_sh": skills_sh_count,
            "from_github": github_count,
        }

    async def _fetch_from_skills_sh(self) -> list[Skill]:
        """从 skills.sh 获取"""
        all_skills = []
        queries = [
            "development", "coding", "web", "api", "database",
            "file", "git", "testing", "deployment", "security",
        ]

        for query in queries:
            try:
                skills, _ = await self.skills_sh.search(query, limit=50)

                for skill in skills:
                    all_skills.append(
                        Skill(
                            id=f"skillssh:{skill.id}",
                            name=skill.name,
                            description=skill.description,
                            directory=skill.skill_id,
                            source="skillssh",
                            installs=skill.installs,
                            readme_url=f"https://github.com/{skill.source}",
                        )
                    )
            except Exception:
                pass

        return all_skills

    async def _fetch_from_github(self) -> list[Skill]:
        """从 GitHub 获取"""
        all_skills = []
        semaphore = asyncio.Semaphore(self.config.max_concurrent_fetches)

        async def fetch_repo(owner: str, repo: str) -> list[Skill]:
            async with semaphore:
                try:
                    return await self.github.discover_skills(owner, repo)
                except Exception:
                    return []

        tasks = [
            fetch_repo(owner, repo)
            for owner, repo in self.config.github_repos
        ]

        results = await asyncio.gather(*tasks)
        for repo_skills in results:
            all_skills.extend(repo_skills)

        return all_skills

    async def _index_embeddings(self, skills: list[Skill]) -> int:
        """批量生成并存储嵌入"""
        texts = []
        skill_ids = []

        for skill in skills:
            text = f"{skill.name} {skill.description}"
            texts.append(text)
            skill_ids.append(skill.id)

        batch_size = self.config.embedding_batch_size
        indexed_count = 0

        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i + batch_size]
            batch_ids = skill_ids[i:i + batch_size]

            try:
                embeddings = await self.embedding.embed_batch(batch_texts)

                for skill_id, embedding in zip(batch_ids, embeddings):
                    self.db.upsert_embedding(skill_id, embedding)
                    indexed_count += 1
            except Exception:
                pass

        return self.db.rebuild_vector_index()

    async def close(self) -> None:
        await self.skills_sh.close()
        await self.github.close()