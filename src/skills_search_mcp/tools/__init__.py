"""MCP 工具模块"""

from typing import Any


async def search_skills(
    engine: Any,
    query: str,
    max_results: int = 8,
) -> str:
    """
    使用混合检索（向量 + BM25）搜索最相关的 skills。

    Args:
        query: 自然语言查询
        max_results: 返回的最大数量

    Returns:
        格式化的搜索结果
    """
    results = await engine.search(query, top_k=max_results)

    if not results:
        return f"No skills found for query: '{query}'"

    lines = [
        f"## Search Results for: '{query}'",
        f"Found {len(results)} relevant skills:\n",
    ]

    for i, r in enumerate(results, 1):
        lines.append(f"### {i}. {r.name}")
        lines.append(f"**Score**: {r.combined_score:.3f} (BM25: {r.bm25_score:.3f}, Vector: {r.vector_score:.3f})")
        lines.append(f"**Source**: {r.source}")
        if r.description:
            lines.append(f"**Description**: {r.description}")
        if r.tags:
            lines.append(f"**Tags**: {', '.join(r.tags[:5])}")
        lines.append("")

    return "\n".join(lines)


async def retrieve_bundle(
    engine: Any,
    query: str,
    max_results: int = 5,
    max_chars_per_skill: int = 2400,
) -> str:
    """
    获取完整的 agent-ready skill bundle。

    Args:
        query: 自然语言查询
        max_results: 最大 skill 数量
        max_chars_per_skill: 单个 skill 最大字符数

    Returns:
        格式化的 skill bundle
    """
    results = await engine.search(query, top_k=max_results)

    if not results:
        return f"No skills found for query: '{query}'"

    bundles = []
    total_chars = 0

    for r in results:
        content = r.content[:max_chars_per_skill] if r.content else r.description
        if total_chars + len(content) > 12000:
            break
        bundles.append(f"## Skill: {r.name}\n\n{content}")
        total_chars += len(content)

    return "\n\n---\n\n".join(bundles)


def get_skill_detail(db: Any, skill_id: str) -> str:
    """
    获取单个 skill 的详细信息。

    Args:
        skill_id: Skill ID

    Returns:
        格式化的 skill 详情
    """
    skill = db.get_skill(skill_id)

    if not skill:
        return f"Skill not found: {skill_id}"

    import json

    lines = [
        f"# {skill['name']}",
        f"",
        f"**ID**: {skill['id']}",
        f"**Directory**: {skill['directory']}",
        f"**Description**: {skill.get('description', 'N/A')}",
        f"**Source**: {skill.get('source', 'unknown')}",
    ]

    if skill.get('repo_owner') and skill.get('repo_name'):
        lines.append(f"**Repo**: {skill['repo_owner']}/{skill['repo_name']}")

    if skill.get('readme_url'):
        lines.append(f"**URL**: {skill['readme_url']}")

    tags = skill.get('tags', '[]')
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except Exception:
            tags = []

    if tags:
        lines.append(f"**Tags**: {', '.join(tags)}")

    if skill.get('content'):
        lines.append("")
        lines.append("## Content Preview")
        content = skill['content']
        lines.append(content[:1000] + "..." if len(content) > 1000 else content)

    return "\n".join(lines)


def list_skills(
    db: Any,
    limit: int = 50,
    offset: int = 0,
    source: str | None = None,
) -> str:
    """
    列出所有已索引的 Skills。

    Args:
        limit: 返回数量限制
        offset: 分页偏移
        source: 按来源过滤

    Returns:
        格式化的 skills 列表
    """
    skills = db.get_all_skills(limit=limit, offset=offset, source=source)

    if not skills:
        return "No skills indexed yet."

    import json

    lines = [f"## Skills ({len(skills)} total)\n"]

    for skill in skills:
        tags = skill.get('tags', '[]')
        if isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except Exception:
                tags = []

        lines.append(f"- **{skill['name']}** ({skill['source']})")
        if skill.get('description'):
            lines.append(f"  {skill['description'][:100]}")

    return "\n".join(lines)


def get_status(db: Any, embedding_model: str) -> str:
    """
    获取索引状态。

    Args:
        db: 数据库实例
        embedding_model: Embedding 模型名称

    Returns:
        格式化的状态信息
    """
    stats = db.get_stats()

    lines = [
        "# Skills Search MCP Status",
        "",
        "## Index Statistics",
        f"**Total Skills**: {stats['total_skills']}",
        f"**Indexed (with vectors)**: {stats['indexed_skills']}",
        f"**Pending Indexing**: {stats['unindexed_skills']}",
        f"**Database Size**: {stats['db_size_mb']:.2f} MB",
        "",
        "## Source Statistics",
    ]

    source_stats = stats.get('source_stats', {})
    for source, count in source_stats.items():
        lines.append(f"- **{source}**: {count}")

    lines.append("")
    lines.append("## Configuration")
    lines.append(f"**Embedding Model**: {embedding_model}")
    lines.append(f"**Database Path**: {stats['db_path']}")

    last_index = db.get_config("last_index_time")
    if last_index:
        from datetime import datetime
        dt = datetime.fromtimestamp(int(last_index))
        lines.append(f"**Last Index Time**: {dt.strftime('%Y-%m-%d %H:%M:%S')}")

    return "\n".join(lines)


async def refresh_index(
    builder: Any,
    full_rebuild: bool = False,
) -> str:
    """
    刷新 Skills 索引。

    Args:
        full_rebuild: 是否完全重建索引

    Returns:
        刷新结果
    """
    result = await builder.build_index()

    lines = [
        "# Index Refresh Complete",
        "",
        f"**Total Skills**: {result['total_skills']}",
        f"**Indexed Skills**: {result['indexed_skills']}",
        "",
        "## Source Breakdown",
        f"- CC-Switch: {result.get('from_ccswitch', 0)}",
        f"- skills.sh: {result.get('from_skills_sh', 0)}",
        f"- GitHub: {result.get('from_github', 0)}",
    ]

    return "\n".join(lines)