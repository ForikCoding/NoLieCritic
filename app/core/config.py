"""应用配置。

- 模型配置（OpenAI）：从 .env 读取（pydantic-settings）
- 数据库配置：从 database.ini 读取（configparser）
"""
from __future__ import annotations

import configparser
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（app/core/config.py 上溯两级），确保从任意 cwd 运行都能读到配置
_BASE_DIR = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _BASE_DIR / ".env"
_DB_FILE = _BASE_DIR / "database.ini"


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

    # ---------- 模型（OpenAI），从 .env 读取 ----------
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"  # TODO: 确认实际可用模型 ID
    openai_base_url: str = ""     # 可选，自定义 base_url（如代理/兼容服务），默认官方
    llm_timeout: float = 60.0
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
