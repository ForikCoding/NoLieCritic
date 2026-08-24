"""LLM 调用封装：支持本地 Ollama 与 OpenAI 双供应商，按配置切换。

- llm_provider="ollama"：调用本地 Ollama /api/chat（无需 API key）
- llm_provider="openai"：调用 OpenAI Chat Completions（需 API key，快且稳定）

供分析引擎层（语义分析）与内容生成层（笔记生成）复用。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("llm")


def _call_ollama_once(settings, payload: dict) -> str:
    """单次调用本地 Ollama，返回响应文本。"""
    req = urllib.request.Request(
        f"{settings.ollama_base_url}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=settings.llm_timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["message"]["content"]


def _call_ollama(settings, system: str, user: str, json_mode: bool) -> str:
    """调用本地 Ollama，带失败重试。"""
    payload: dict = {
        "model": settings.ollama_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        # 输出上限：语义分析放宽后需输出完整 JSON
        "options": {"num_predict": 800, "temperature": 0.7},
    }
    if json_mode:
        payload["format"] = "json"

    last_error: Exception | None = None
    for attempt in range(settings.llm_max_retries + 1):
        t0 = time.time()
        try:
            text = _call_ollama_once(settings, payload)
            elapsed = time.time() - t0
            logger.info(f"Ollama 调用成功 model={settings.ollama_model} 耗时={elapsed:.1f}s 尝试={attempt+1}")
            return text
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
            last_error = exc
            elapsed = time.time() - t0
            logger.warning(f"Ollama 调用失败 model={settings.ollama_model} 尝试={attempt+1} 耗时={elapsed:.1f}s 错误={exc}")
            if attempt < settings.llm_max_retries:
                time.sleep(attempt + 1)
    raise RuntimeError(f"Ollama 调用失败（重试 {settings.llm_max_retries} 次后）: {last_error}")


def _call_openai(settings, system: str, user: str, json_mode: bool) -> str:
    """调用 OpenAI，SDK 内置重试。"""
    from openai import OpenAI

    kwargs = {
        "api_key": settings.openai_api_key,
        "max_retries": settings.llm_max_retries,
        "timeout": settings.llm_timeout,
    }
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    client = OpenAI(**kwargs)

    req: dict = {
        "model": settings.openai_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": 2000,
    }
    if json_mode:
        req["response_format"] = {"type": "json_object"}

    t0 = time.time()
    resp = client.chat.completions.create(**req)
    elapsed = time.time() - t0
    logger.info(f"OpenAI 调用成功 model={settings.openai_model} 耗时={elapsed:.1f}s")
    return resp.choices[0].message.content or ""


def _call_anthropic(settings, system: str, user: str, json_mode: bool) -> str:
    """调用 Anthropic 兼容接口（/v1/messages）。

    认证头兼容 x-api-key 与 Authorization: Bearer（部分代理服务用后者）。
    """
    import urllib.request

    url = f"{settings.anthropic_base_url.rstrip('/')}/v1/messages"
    # json_mode 不使用 assistant prefill（实测部分代理模型把 prefill 当成"说完了"，立刻停止输出）。
    # 改由强化系统提示词（不要 markdown 包裹）+ 兜底 _parse_json_robust 双保险。
    payload: dict = {
        "model": settings.anthropic_model,
        # 默认 2000：带 thinking 的代理模型（如 MiniMax-M2.7）会先把配额耗在
        # thinking 块上，800 经常不够输出 JSON 文本，导致 stop_reason=max_tokens + text_len=0
        "max_tokens": 2000,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {
        "Content-Type": "application/json",
        "x-api-key": settings.anthropic_auth_token,
        "Authorization": f"Bearer {settings.anthropic_auth_token}",
        "anthropic-version": "2023-06-01",
    }
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=headers
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=settings.llm_timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed = time.time() - t0

    # 兼容多种 content 形态：
    # - 标准 Anthropic：content=[{type:"text", text:"..."}]
    # - 带 thinking 的版本：content=[{type:"thinking", thinking:"..."}, {type:"text", text:"..."}]
    # - 某些代理把所有内容放字符串字段
    text_parts: list[str] = []
    content = data.get("content") or []
    block_types = []
    for block in content:
        if isinstance(block, dict):
            block_types.append(block.get("type"))
            if block.get("type") == "text" and block.get("text"):
                text_parts.append(block["text"])
    if not text_parts and content and isinstance(content[0], dict):
        # 兜底：取第一个块的 text 字段（兼容非标准格式）
        first_text = content[0].get("text")
        if first_text:
            text_parts.append(first_text)
    text = "\n".join(text_parts).strip()

    # 记录响应结构，便于排查空响应 / 异常格式
    logger.info(
        f"Anthropic 调用成功 model={settings.anthropic_model} 耗时={elapsed:.1f}s "
        f"content_blocks={len(content)} block_types={block_types} "
        f"text_len={len(text)} stop_reason={data.get('stop_reason')}"
    )
    return text


def _parse_json_robust(text: str) -> dict | list:
    """宽松 JSON 解析：纯 JSON、markdown 代码块、首尾杂讯都兼容。

    主防线是 `_call_anthropic` 的 assistant prefill（强制模型从 { 开始输出），
    本函数只是兜底：找到第一个 {/[ 与最后一个 }/] 之间的内容解析。
    """
    if not text:
        raise json.JSONDecodeError("empty LLM response", "", 0)

    s = text.strip()

    # 定位首个 JSON 对象/数组起点
    start = -1
    for i, ch in enumerate(s):
        if ch in "[{":
            start = i
            break
    # 定位末尾 JSON 闭合点
    end = len(s)
    for i in range(len(s) - 1, (start if start != -1 else 0) - 1, -1):
        if s[i] in "}]":
            end = i + 1
            break

    if start == -1:
        # 没有任何 JSON 符号，直接让 json.loads 抛标准错误
        parsed = json.loads(s)
    else:
        # 截掉首尾杂讯（含 markdown 包裹、前缀说明、后缀解释）
        stripped_head = start
        stripped_tail = len(s) - end
        if stripped_head > 0 or stripped_tail > 0:
            logger.warning(
                f"LLM 返回含杂讯（prefill 可能失效），已自动剥离: "
                f"head={stripped_head} chars tail={stripped_tail} chars "
                f"raw_preview={s[:80]!r}..."
            )
        candidate = s[start:end]
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError as exc:
            # JSON 内容本身有语法错误（LLM 输出非法 JSON），详细记录现场便于排查
            logger.error(
                f"LLM 返回 JSON 语法错误: pos={exc.pos} msg={exc.msg} "
                f"length={len(candidate)} preview={candidate[:120]!r}... "
                f"err_ctx={candidate[max(0, exc.pos-30):exc.pos+30]!r}"
            )
            raise
    return parsed


def call_llm(
    system: str,
    user: str,
    *,
    json_mode: bool = True,
) -> dict | str:
    """调用 LLM 并返回结果（按 llm_provider 选择 Ollama / OpenAI / Anthropic）。

    Args:
        system: 系统提示词。
        user: 用户提示词。
        json_mode: True 时使用 JSON 输出模式并解析为 dict。
    """
    settings = get_settings()

    if settings.llm_provider == "openai":
        text = _call_openai(settings, system, user, json_mode)
    elif settings.llm_provider == "anthropic":
        text = _call_anthropic(settings, system, user, json_mode)
    else:
        text = _call_ollama(settings, system, user, json_mode)

    if json_mode:
        return _parse_json_robust(text)
    return text
