"""LLM 调用封装（本地 Ollama 小模型）。

供分析引擎层（语义分析）与内容生成层（笔记生成）复用。
不依赖任何 API key，通过 Ollama 本地 HTTP 接口（http://127.0.0.1:11434）调用。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("llm")


def _call_once(settings, payload: dict) -> str:
    """单次调用 Ollama，返回响应文本。"""
    req = urllib.request.Request(
        f"{settings.ollama_base_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=settings.llm_timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["message"]["content"]


def call_llm(
    system: str,
    user: str,
    *,
    json_mode: bool = True,
) -> dict | str:
    """调用本地 Ollama 模型并返回结果（带失败重试）。

    Args:
        system: 系统提示词。
        user: 用户提示词。
        json_mode: True 时使用 JSON 输出模式并解析为 dict。

    说明:
      - 调用 Ollama /api/chat，system/user 映射为 messages。
      - json_mode=True 时通过 format="json" 强制 JSON 输出，
        此时提示词中需包含 "JSON" 字样（调用方提示词均已满足）。
      - 失败重试 llm_max_retries 次：网络错误 / 超时 / JSON 解析失败均重试，
        重试间隔递增（1s, 2s, ...）。
    """
    settings = get_settings()

    payload: dict = {
        "model": settings.ollama_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        # 限制输出长度，避免本地模型生成过长内容导致推理超时
        "options": {"num_predict": 280, "temperature": 0.7},
    }
    if json_mode:
        payload["format"] = "json"

    last_error: Exception | None = None
    for attempt in range(settings.llm_max_retries + 1):
        t0 = time.time()
        try:
            text = _call_once(settings, payload)
            elapsed = time.time() - t0
            logger.info(f"LLM 调用成功 model={settings.ollama_model} 耗时={elapsed:.1f}s 尝试={attempt+1}")
            if json_mode:
                return json.loads(text)
            return text
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
            last_error = exc
            elapsed = time.time() - t0
            logger.warning(f"LLM 调用失败 model={settings.ollama_model} 尝试={attempt+1} 耗时={elapsed:.1f}s 错误={exc}")
            if attempt < settings.llm_max_retries:
                time.sleep(attempt + 1)  # 递增重试间隔
    raise RuntimeError(f"LLM 调用失败（重试 {settings.llm_max_retries} 次后）: {last_error}")
