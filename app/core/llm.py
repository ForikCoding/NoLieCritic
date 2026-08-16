"""LLM 调用封装（OpenAI）。

供分析引擎层（语义分析）与内容生成层（笔记生成）复用。
"""
from __future__ import annotations

import json

from openai import OpenAI

from app.core.config import get_settings


def _get_client() -> OpenAI:
    settings = get_settings()
    kwargs = {
        "api_key": settings.openai_api_key,
        "max_retries": settings.llm_max_retries,
        "timeout": settings.llm_timeout,
    }
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    return OpenAI(**kwargs)


def call_llm(
    system: str,
    user: str,
    *,
    json_mode: bool = True,
) -> dict | str:
    """调用 LLM 并返回结果。

    Args:
        system: 系统提示词。
        user: 用户提示词。
        json_mode: True 时使用 JSON 输出模式并解析为 dict。

    说明:
      - 使用 OpenAI Chat Completions 接口，system/user 映射为 messages。
      - json_mode=True 时通过 response_format={"type": "json_object"} 强制 JSON 输出，
        此时提示词中需包含 "JSON" 字样（调用方提示词均已满足）。
    """
    settings = get_settings()
    client = _get_client()

    kwargs: dict = {
        "model": settings.openai_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": 4000,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**kwargs)
    text = response.choices[0].message.content or ""

    if json_mode:
        return json.loads(text)
    return text
