#!/usr/bin/env python3
"""模型配置管理 CLI - 仅查看模式"""

import argparse
import json
import sys
from pathlib import Path

CONFIG_DIR = Path(__file__).parent.parent / "config"
MODELS_CONFIG = CONFIG_DIR / "models.json"


def load_config() -> dict:
    """加载配置"""
    if MODELS_CONFIG.exists():
        with open(MODELS_CONFIG, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"provider": "openai", "active_model": "", "models": []}


def show_current() -> None:
    """显示当前激活的模型"""
    config = load_config()
    active = config.get("active_model", "text-embedding-3-small")
    
    print(f"\n🎯 Active Model: {active}")
    
    for model in config.get("models", []):
        if model["name"] == active:
            print(f"   Dimensions: {model.get('dimensions', 'N/A')}")
            print(f"   Base URL:  {model.get('base_url', 'N/A')}")
            print(f"   API Key:   {model.get('api_key_env', 'N/A')}")
            break
    
    print()


def list_models() -> None:
    """列出所有模型"""
    config = load_config()
    
    print("\n📦 Models Configuration\n" + "=" * 50)
    print(f"Provider: {config.get('provider', 'openai')}")
    print(f"Active:   {config.get('active_model', 'N/A')}\n")
    
    for model in config.get("models", []):
        name = model["name"]
        active = " ✅" if name == config.get("active_model") else ""
        print(f"  • {name}{active}")
        print(f"    Dimensions: {model.get('dimensions', 'N/A')}")
        print(f"    URL: {model.get('base_url', 'N/A')}")
        print(f"    Enabled: {model.get('enabled', True)}")
        print()


def main():
    parser = argparse.ArgumentParser(
        description="View embedding models for skills-search-mcp",
    )
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    subparsers.add_parser("show", help="Show current active model")
    subparsers.add_parser("list", help="List all models")
    
    args = parser.parse_args()
    
    if not args.command or args.command == "show":
        show_current()
    elif args.command == "list":
        list_models()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()