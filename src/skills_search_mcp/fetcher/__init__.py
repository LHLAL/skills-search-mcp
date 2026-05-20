"""fetcher 模块"""

from .ccswitch import CCSwitchFetcher
from .skills_sh import SkillsShClient
from .github import GitHubClient

__all__ = ["CCSwitchFetcher", "SkillsShClient", "GitHubClient"]