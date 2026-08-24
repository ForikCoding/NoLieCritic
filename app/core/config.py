"""应用配置。

- 模型配置（OpenAI）：从 .env 读取（pydantic-settings）
- 数据库配置：从 database.ini 读取（configparser）
"""
from __future__ import annotations

import configparser
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（app/core/config.py 上溯两级），确保从任意 cwd 运行都能读到配置
_BASE_DIR = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _BASE_DIR / ".env"
_DB_FILE = _BASE_DIR / "database.ini"


def _load_env_file() -> dict:
    """手动解析 .env 文件（.env 优先于系统环境变量）。

    pydantic-settings 默认优先级：系统环境变量 > .env。
    系统可能设置 ANTHROPIC_BASE_URL 等代理变量干扰，这里强制用 .env 的值覆盖。
    """
    values: dict = {}
    if _ENV_FILE.exists():
        for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            values[key.strip()] = val.strip()
    return values


@lru_cache
def _load_db_config() -> dict[str, str]:
    """从 database.ini 读取数据库配置（[mysql] 段）。"""
    parser = configparser.ConfigParser()
    if _DB_FILE.exists():
        parser.read(_DB_FILE, encoding="utf-8")
    if parser.has_section("mysql"):
        return dict(parser.items("mysql"))
    return {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
    )

    # ---------- 模型（LLM 供应商），从 .env 读取 ----------
    llm_provider: str = "ollama"   # ollama（本地）/ openai（云端）/ anthropic（Anthropic 兼容接口）

    # Ollama 本地模型
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"  # 中文小模型，可换 qwen2.5:3b 等

    # OpenAI 云端模型
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = ""         # 可选：自定义 base_url（代理/兼容服务），空 = 官方

    # Anthropic 兼容接口（从环境变量读取）
    anthropic_base_url: str = ""
    anthropic_auth_token: str = ""
    anthropic_model: str = ""

    llm_timeout: float = 420.0         # 本地模型大输出较慢，单次调用给足时间避免超时重试
    llm_max_retries: int = 2

    # ---------- 分析 / 任务参数（可选，可在 .env 覆盖） ----------
    # 真实性评分 6 维权重（对应 authenticity_scores.weights）
    score_weights: dict[str, float] = {
        "behavior": 0.25,
        "content_quality": 0.25,
        "time_distribution": 0.15,
        "ratio": 0.15,
        "repurchase": 0.10,
        "listing_months": 0.10,
    }
    # 虚假评论识别阈值
    suspect_threshold: float = 0.5
    # 任务 worker 轮询间隔（秒）
    worker_poll_interval: float = 2.0

    @model_validator(mode="after")
    def _apply_env_file_override(self):
        """强制 .env 优先于系统环境变量（避免系统代理变量干扰 LLM 配置）。"""
        env = _load_env_file()
        for field, key in (
            ("llm_provider", "LLM_PROVIDER"),
            ("anthropic_base_url", "ANTHROPIC_BASE_URL"),
            ("anthropic_auth_token", "ANTHROPIC_AUTH_TOKEN"),
            ("anthropic_model", "ANTHROPIC_MODEL"),
            ("openai_base_url", "OPENAI_BASE_URL"),
        ):
            if key in env and env[key]:
                setattr(self, field, env[key])
        return self

    @property
    def db_url(self) -> str:
        """由 database.ini 拼装 SQLAlchemy 连接串（用户名/密码做 URL 编码）。"""
        db = _load_db_config()
        host = db.get("host", "127.0.0.1")
        port = db.get("port", "3306")
        user = quote_plus(db.get("user", "root"))
        password = quote_plus(db.get("password", ""))
        name = db.get("database", "noliecritic")
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{host}:{port}/{name}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    """进程内缓存配置单例。"""
    return Settings()
