"""CC-Switch 数据获取模块"""

from pathlib import Path
from typing import Optional
import sqlite3
import re

from ..storage.database import Skill


class CCSwitchFetcher:
    """
    CC-Switch 数据获取器

    从 CC-Switch 读取已安装的 Skills
    """

    FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

    def __init__(
        self,
        db_path: Optional[Path] = None,
        skills_dir: Optional[Path] = None,
    ):
        self.db_path = db_path or (Path.home() / ".cc-switch" / "cc-switch.db")
        self.skills_dir = skills_dir or (Path.home() / ".cc-switch" / "skills")

    async def fetch_all(self) -> list[Skill]:
        """获取所有 CC-Switch 已安装的 Skills"""
        skills = []

        # 从数据库读取元数据
        db_skills = self._read_from_db()
        
        # 读取 SKILL.md 内容
        for db_skill in db_skills:
            skill = await self._enrich_with_content(db_skill)
            skills.append(skill)

        return skills

    def _read_from_db(self) -> list[Skill]:
        """从 SQLite 读取 skills 元数据"""
        if not self.db_path.exists():
            return []

        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        cursor = conn.execute(
            """
            SELECT id, name, description, directory, repo_owner, repo_name,
                   repo_branch, readme_url, content_hash
            FROM skills
            ORDER BY name
            """
        )

        skills = []
        for row in cursor.fetchall():
            skills.append(
                Skill(
                    id=f"ccswitch:{row[0]}",
                    name=row[1] or row[3],
                    description=row[2] or "",
                    directory=row[3],
                    repo_owner=row[4],
                    repo_name=row[5],
                    repo_branch=row[6] or "main",
                    readme_url=row[7],
                    source="ccswitch",
                )
            )

        conn.close()
        return skills

    async def _enrich_with_content(self, skill: Skill) -> Skill:
        """读取 SKILL.md 内容"""
        skill_md = self.skills_dir / skill.directory / "SKILL.md"

        if skill_md.exists():
            content = skill_md.read_text()
            skill.content = content

            # 解析 frontmatter
            match = self.FRONTMATTER_PATTERN.match(content)
            if match:
                frontmatter = match.group(1)
                for line in frontmatter.split("\n"):
                    if line.startswith("tags:"):
                        tags_str = line[5:].strip()
                        skill.tags = [
                            t.strip().lstrip("-").strip()
                            for t in tags_str.split("\n")
                            if t.strip()
                        ]

        return skill