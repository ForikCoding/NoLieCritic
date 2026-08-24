"""统一日志模块。

对应详细设计文档 8.2 日志：
- 任务 ID 贯穿分析→生成全链路（结构化字段 task_id）
- 接入层记录入库条数、去重命中数、跳过数
- 关键指标埋点：评分耗时、LLM 耗时、生成耗时

控制台 + 文件双输出（output/logs/app.log）。
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_DIR = Path(__file__).resolve().parent.parent.parent / "output" / "logs"
_LOG_FILE = _LOG_DIR / "app.log"

_configured = False


def setup_logging(
    level: int = logging.INFO,
    log_file: Path = _LOG_FILE,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB 轮转
    backup_count: int = 5,
) -> None:
    """初始化根日志配置（幂等，只配置一次）。"""
    global _configured
    if _configured:
        return

    _log_dir = log_file.parent
    _log_dir.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(level)

    # 格式化：时间 | 级别 | 模块 | 消息（含可选 task_id 等 extra 字段）
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 控制台
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    # 文件（轮转）
    file_handler = RotatingFileHandler(
        str(log_file), maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """获取带名字的 logger（自动初始化日志配置）。"""
    setup_logging()
    return logging.getLogger(name)
