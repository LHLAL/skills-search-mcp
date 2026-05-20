# skills-search-mcp 开发设计文档

## 文档信息

| 属性 | 值 |
|------|-----|
| **项目名称** | skills-search-mcp |
| **类型** | MCP Server |
| **版本** | 1.0.0 |
| **语言** | Python 3.10+ |
| **传输协议** | SSE |

---

## 1. 项目概述

skills-search-mcp 是一个独立的 MCP Server，提供 Skills 检索能力。使用向量检索和 BM25 混合检索算法，从多个数据源（CC-Switch、skills.sh、GitHub）获取 Skills 并建立索引。

### 1.1 核心特性

- **混合检索**：结合向量相似度和 BM25 关键词检索
- **轻量存储**：使用 SQLite + FTS5 + sqlite-vss
- **独立运行**：不依赖 CC-Switch 进程
- **多数据源**：支持 CC-Switch、skills.sh、GitHub

### 1.2 技术栈

| 组件 | 选型 |
|------|------|
| MCP Server | mcp[cli] |
| Web Framework | starlette + uvicorn |
| 数据库 | SQLite + FTS5 + sqlite-vss |
| Embedding | openai SDK |

---

## 2. 系统架构

```
┌─────────────────────────────────────────┐
│           Claude Code (MCP Client)      │
└─────────────────┬───────────────────────┘
                  │ SSE
                  ▼
┌─────────────────────────────────────────┐
│        skills-search-mcp Server         │
│                                         │
│  ┌─────────────────────────────────┐  │
│  │      HTTP Endpoints              │  │
│  │  /health, /mcp, /api/*         │  │
│  └─────────────────────────────────┘  │
│                 │                      │
│                 ▼                      │
│  ┌─────────────────────────────────┐  │
│  │     RetrievalEngine            │  │
│  │  BM25 + Vector Search         │  │
│  └─────────────────────────────────┘  │
│                 │                      │
│                 ▼                      │
│  ┌─────────────────────────────────┐  │
│  │      SkillsDatabase            │  │
│  │  SQLite + FTS5 + VSS         │  │
│  └─────────────────────────────────┘  │
└─────────────────────────────────────────┘
                  │
    ┌─────────────┼─────────────┐
    ▼             ▼             ▼
CC-Switch    skills.sh      GitHub
```

---

## 3. 存储设计

### 3.1 数据库表结构

```sql
-- Skills 元数据表
CREATE TABLE skills (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    directory TEXT,
    tags TEXT,          -- JSON 数组
    repo_owner TEXT,
    repo_name TEXT,
    repo_branch TEXT,
    readme_url TEXT,
    content TEXT,
    metadata TEXT,     -- JSON
    source TEXT,       -- ccswitch/skillssh/github
    installs INTEGER,
    created_at INTEGER,
    updated_at INTEGER
);

-- FTS5 全文检索表
CREATE VIRTUAL TABLE skills_fts USING fts5(
    name, description, tags, content
);

-- 向量索引表
CREATE VIRTUAL TABLE skills_vss USING vss0(
    embedding(1536)
);

-- 配置表
CREATE TABLE config (
    key TEXT PRIMARY KEY,
    value TEXT
);
```

### 3.2 数据来源

| 来源 | 标识格式 | 说明 |
|------|----------|------|
| CC-Switch | `ccswitch:{id}` | 已安装 Skills |
| skills.sh | `skillssh:{id}` | 公共注册表 |
| GitHub | `github:{owner}/{repo}:{dir}` | 仓库发现 |

---

## 4. 检索算法

### 4.1 混合检索流程

```
用户查询
    │
    ▼
┌───────────────┐     ┌───────────────┐
│  BM25 检索   │     │  向量检索     │
│  FTS5 MATCH  │     │  VSS search   │
└───────┬───────┘     └───────┬───────┘
        │                     │
        ▼                     ▼
┌───────────────┐     ┌───────────────┐
│ 归一化 BM25   │     │ 相似度分数   │
│ score = 1-rank│     │ 0-1          │
└───────┬───────┘     └───────┬───────┘
        │                     │
        └──────────┬──────────┘
                   ▼
         ┌─────────────────┐
         │  分数融合       │
         │ 0.3*BM25 +     │
         │ 0.7*Vector    │
         └────────┬────────┘
                  ▼
           排序返回 Top-K
```

### 4.2 分数计算

```python
combined_score = bm25_weight * norm_bm25 + vector_weight * vector_score
# 默认: bm25_weight=0.3, vector_weight=0.7
```

---

## 5. 核心模块

### 5.1 模块结构

```
src/skills_search_mcp/
├── __init__.py
├── config.py           # 配置管理
├── main.py             # 主入口
├── storage/
│   ├── __init__.py
│   └── database.py    # SQLite 数据库
├── retrieval/
│   ├── __init__.py
│   └── engine.py       # 检索引擎
├── fetcher/
│   ├── __init__.py
│   ├── ccswitch.py    # CC-Switch 获取
│   ├── skills_sh.py   # skills.sh API
│   └── github.py      # GitHub API
├── indexer/
│   ├── __init__.py
│   └── builder.py      # 索引构建器
├── embedding/
│   ├── __init__.py
│   └── provider.py     # Embedding 提供商
└── tools/
    └── __init__.py    # MCP 工具
```

### 5.2 核心类

| 类 | 模块 | 说明 |
|----|------|------|
| `Skill` | storage | Skill 数据模型 |
| `SkillsDatabase` | storage | 数据库操作 |
| `RetrievalEngine` | retrieval | 检索引擎 |
| `EmbeddingProvider` | embedding | 向量生成 |
| `IndexBuilder` | indexer | 索引构建 |
| `CCSwitchFetcher` | fetcher | CC-Switch 数据 |
| `SkillsShClient` | fetcher | skills.sh API |
| `GitHubClient` | fetcher | GitHub API |

---

## 6. API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/mcp` | GET/POST | MCP SSE 端点 |
| `/api/search` | POST | 搜索 Skills |
| `/api/skills` | GET | 列出 Skills |
| `/api/status` | GET | 索引状态 |

### 6.1 搜索 API

```bash
curl -X POST http://localhost:9876/api/search \
  -H "Content-Type: application/json" \
  -d '{"query": "git commit", "max_results": 5}'
```

响应：
```json
{
  "query": "git commit",
  "total": 5,
  "results": [
    {
      "skill_id": "ccswitch:git-commits",
      "name": "git-commits",
      "description": "Automate Git commits",
      "source": "ccswitch",
      "score": 0.85,
      "tags": ["git", "automation"]
    }
  ]
}
```

---

## 7. 配置管理

### 7.1 环境变量

```bash
# Server
SKILLS_SEARCH_HOST=127.0.0.1
SKILLS_SEARCH_PORT=9876
SKILLS_SEARCH_LOG_LEVEL=INFO

# Storage
SKILLS_SEARCH_DB_PATH=~/.skills-search-mcp/skills.db

# CC-Switch
SKILLS_SEARCH_CCSWITCH_DB=~/.cc-switch/cc-switch.db
SKILLS_SEARCH_CCSWITCH_SKILLS=~/.cc-switch/skills

# Embedding
SKILLS_SEARCH_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.openai.com/v1

# Retrieval
SKILLS_SEARCH_BM25_WEIGHT=0.3
SKILLS_SEARCH_VECTOR_WEIGHT=0.7
SKILLS_SEARCH_TOP_K=8

# Data Sources
SKILLS_SEARCH_USE_CCSWITCH=true
SKILLS_SEARCH_USE_SKILLS_SH=true
SKILLS_SEARCH_USE_GITHUB=false
```

---

## 8. 部署

### 8.1 安装

```bash
pip install skills-search-mcp
```

### 8.2 运行

```bash
skills-search-mcp
```

### 8.3 Claude Code 配置

```json
// ~/.claude.json
{
  "mcpServers": {
    "skills-search": {
      "type": "sse",
      "url": "http://127.0.0.1:9876/mcp"
    }
  }
}
```

---

## 9. 开发计划

| 版本 | 功能 |
|------|------|
| v1.0 | 基础混合检索功能 |
| v1.1 | Graph of Skills 集成 |
| v2.0 | 本地 Embedding 支持 |

---

## 附录

### A. 参考资料

- [MCP 协议](https://modelcontextprotocol.io)
- [SQLite FTS5](https://www.sqlite.org/fts5.html)
- [sqlite-vss](https://github.com/asg017/sqlite-vss)
- [skills.sh](https://skills.sh)

### B. 术语表

| 术语 | 说明 |
|------|------|
| BM25 | 经典信息检索排序算法 |
| HNSW | 分层可导航小世界图 |
| FTS5 | SQLite 全文搜索扩展 |
| SSE | Server-Sent Events |