"""
backends/clients.py — LLM 客户端（DeepSeek）

被测Agent: deepseek-v4-flash
Judge:    deepseek-v4-pro（DeepSeek-V4-Pro）
都是 OpenAI 兼容端点。
"""
from __future__ import annotations
import os
from dotenv import dotenv_values
from pathlib import Path

_root = Path(__file__).resolve().parents[2]
_cfg = dotenv_values(_root / ".env")

DEEPSEEK_API_KEY = _cfg.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = _cfg.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

_AGENT_MODEL = "deepseek-v4-flash"
_JUDGE_MODEL = "deepseek-v4-pro"


def get_model_client(model: str = _AGENT_MODEL):
    """返回 autogen 用的 OpenAIChatCompletionClient。"""
    from autogen_ext.models.openai import OpenAIChatCompletionClient
    return OpenAIChatCompletionClient(
        model=model,
        base_url=DEEPSEEK_BASE_URL,
        api_key=DEEPSEEK_API_KEY,
        model_info={"function_calling": False, "json_output": False,
                    "vision": False, "family": "unknown", "structured_output": False},
    )


def get_agent_client():
    """被测Agent的 model client。"""
    return get_model_client(_AGENT_MODEL)


def get_judge_client():
    """Judge的 model client。"""
    return get_model_client(_JUDGE_MODEL)


def call_judge(prompt: str, system: str = "", max_tokens: int = 8192) -> str:
    """直接调 Judge 模型（非 autogen 场景，如打分）。返回文本。"""
    from openai import OpenAI
    client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    r = client.chat.completions.create(
        model=_JUDGE_MODEL, messages=msgs,
        max_tokens=max_tokens, temperature=0.0,
    )
    return r.choices[0].message.content or ""
