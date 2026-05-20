"""配置管理模块"""

import json
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


# 模型配置目录
CONFIG_DIR = Path(__file__).parent.parent.parent / "config"
MODELS_CONFIG = CONFIG_DIR / "models.json"


def load_models_config() -> dict:
    """从 models.json 加载模型配置"""
    default_config = {
        "provider": "openai",
        "active_model": "text-embedding-3-small",
        "models": [
            {
                "name": "text-embedding-3-small",
                "display_name": "Embedding 3 Small",
                "dimensions": 1536,
                "api_key_env": "OPENAI_API_KEY",
                "base_url": "https://api.openai.com/v1",
            }
        ],
    }
    
    if MODELS_CONFIG.exists():
        try:
            with open(MODELS_CONFIG, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default_config


def get_active_model_config() -> dict:
    """获取当前激活的模型配置"""
    config = load_models_config()
    active_name = config.get("active_model", "text-embedding-3-small")
    
    for model in config.get("models", []):
        if model["name"] == active_name:
            return model
    
    return {
        "name": active_name,
        "dimensions": 1536,
        "api_key_env": "OPENAI_API_KEY",
        "base_url": "https://api.openai.com/v1",
    }


class Settings(BaseSettings):
    """应用配置"""

    model_config = SettingsConfigDict(
        env_prefix="SKILLS_SEARCH_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server
    host: str = "127.0.0.1"
    port: int = 9876
    log_level: str = "INFO"

    # Storage
    db_path: Path = Path.home() / ".skills-search-mcp" / "skills.db"

    # CC-Switch (可选，自动发现)
    ccswitch_db: Path = Path.home() / ".cc-switch" / "cc-switch.db"
    ccswitch_skills: Path = Path.home() / ".cc-switch" / "skills"

    # Embedding (支持 env 覆盖或从 models.json 读取)
    embedding_model: str = ""
    embedding_dim: int = 0
    embedding_api_key: str = ""
    embedding_base_url: str = ""

    # OpenAI (env 覆盖)
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"

    # OpenRouter (可选)
    openrouter_api_key: str = ""

    # Retrieval
    bm25_weight: float = 0.3
    vector_weight: float = 0.7
    top_k: int = 8
    bm25_top_k: int = 50
    vector_top_k: int = 50

    # Data sources
    use_ccswitch: bool = True
    use_skills_sh: bool = True
    use_github: bool = False
    github_repos: list[str] = [
        "anthropics/skills",
        "ComposioHQ/awesome-claude-skills",
    ]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._resolve_embedding_config()

    def _resolve_embedding_config(self):
        """从 models.json 或环境变量解析 embedding 配置"""
        model_config = get_active_model_config()
        
        # 优先级: env > models.json > defaults
        if not self.embedding_model:
            self.embedding_model = model_config.get("name", "text-embedding-3-small")
        
        if not self.embedding_dim:
            self.embedding_dim = model_config.get("dimensions", 1536)
        
        if not self.embedding_api_key:
            api_key_env = model_config.get("api_key_env", "OPENAI_API_KEY")
            self.embedding_api_key = self.openai_api_key
        
        if not self.embedding_base_url:
            self.embedding_base_url = model_config.get("base_url", "https://api.openai.com/v1")


settings = Settings()