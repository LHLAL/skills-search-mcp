"""skills-search-mcp 主入口"""

import asyncio
import logging
import sys
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Route
from sse_starlette import EventSourceResponse
from starlette.responses import JSONResponse

from .config import settings
from .storage.database import SkillsDatabase
from .embedding.provider import EmbeddingProvider
from .indexer.builder import IndexBuilder, IndexConfig
from .retrieval.engine import RetrievalEngine
from . import tools

logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("skills_search_mcp")

# 全局状态
_state: dict = {}


async def sse_endpoint(request):
    """MCP SSE 端点"""
    async def event_generator():
        yield {"event": "message", "data": "ready"}
        while True:
            await asyncio.sleep(60)
            yield {"event": "ping", "data": ""}

    return EventSourceResponse(event_generator())


async def health_endpoint(request):
    """健康检查端点"""
    return JSONResponse({
        "status": "ok",
        "version": "1.0.0",
    })


async def search_skills_endpoint(request):
    """搜索端点"""
    try:
        body = await request.json()
        query = body.get("query", "")
        max_results = body.get("max_results", 8)

        engine = _state.get("engine")
        if not engine:
            return JSONResponse({"error": "Engine not initialized"}, status_code=500)

        results = await engine.search(query, top_k=max_results)

        return JSONResponse({
            "query": query,
            "total": len(results),
            "results": [
                {
                    "skill_id": r.skill_id,
                    "name": r.name,
                    "description": r.description,
                    "source": r.source,
                    "score": r.combined_score,
                    "tags": r.tags,
                }
                for r in results
            ],
        })
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def list_skills_endpoint(request):
    """列表端点"""
    try:
        params = request.query_params
        limit = int(params.get("limit", 50))
        offset = int(params.get("offset", 0))
        source = params.get("source")

        db = _state.get("db")
        if not db:
            return JSONResponse({"error": "Database not initialized"}, status_code=500)

        skills = db.get_all_skills(limit=limit, offset=offset, source=source)

        return JSONResponse({
            "total": len(skills),
            "skills": skills,
        })
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def status_endpoint(request):
    """状态端点"""
    try:
        db = _state.get("db")
        if not db:
            return JSONResponse({"error": "Database not initialized"}, status_code=500)

        stats = db.get_stats()
        return JSONResponse(stats)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)





async def startup():
    """启动时初始化"""
    logger.info("Initializing skills-search-mcp...")

    # 确保目录存在
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)

    # 初始化数据库
    db = SkillsDatabase(settings.db_path)
    db.initialize()
    _state["db"] = db
    logger.info(f"Database initialized at {settings.db_path}")

    # 初始化嵌入模型
    embedding = EmbeddingProvider(
        api_key=settings.embedding_api_key or None,
        base_url=settings.embedding_base_url or None,
        model=settings.embedding_model,
    )
    _state["embedding"] = embedding
    logger.info(f"Embedding provider initialized: {settings.embedding_model}")

    # 初始化检索引擎
    engine = RetrievalEngine(
        db=db,
        embedding_provider=embedding,
        bm25_weight=settings.bm25_weight,
        vector_weight=settings.vector_weight,
    )
    _state["engine"] = engine

    # 检查是否需要构建索引
    last_index = db.get_config("last_index_time")
    if not last_index:
        logger.info("Index not found, building index...")
        config = IndexConfig(
            use_ccswitch=settings.use_ccswitch,
            use_skills_sh=settings.use_skills_sh,
            use_github=settings.use_github,
            github_repos=[
                tuple(r.split("/")) for r in settings.github_repos
            ],
        )
        builder = IndexBuilder(db, embedding, config)
        result = await builder.build_index()
        logger.info(f"Index built: {result}")
        _state["builder"] = builder

    logger.info("skills-search-mcp initialized successfully")


def create_app() -> Starlette:
    """创建 Starlette 应用"""
    app = Starlette(
        routes=[
            Route("/health", health_endpoint, methods=["GET"]),
            Route("/mcp", sse_endpoint, methods=["GET", "POST"]),
            Route("/api/search", search_skills_endpoint, methods=["POST"]),
            Route("/api/skills", list_skills_endpoint, methods=["GET"]),
            Route("/api/status", status_endpoint, methods=["GET"]),
            
        ],
    )

    @app.on_event("startup")
    async def on_startup():
        await startup()

    @app.on_event("shutdown")
    async def on_shutdown():
        if "db" in _state:
            _state["db"].close()
        logger.info("skills-search-mcp shutdown complete")

    return app


def main():
    """主入口"""
    logger.info("Starting skills-search-mcp...")
    logger.info(f"Server will listen on {settings.host}:{settings.port}")

    try:
        app = create_app()

        uvicorn.run(
            app,
            host=settings.host,
            port=settings.port,
            log_level=settings.log_level.lower(),
        )
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()