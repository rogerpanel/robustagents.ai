"""Model drivers. Each one is imported only when it is used, so the core needs no SDK.

A key that starts with ``sk-or-`` is a router key. The provider is then reached
through the router's chat-completions endpoint, pinned to that provider, instead
of through the provider's own API.
"""
from __future__ import annotations

import os

DEFAULT_MODEL = {"anthropic": "claude-opus-5-5", "openai": "gpt-6.3-astra", "deepseek": "deepseek-v4-pro"}


def load_env(path: str = ".env") -> None:
    """Read KEY=VALUE lines from ``path`` into the environment, without overriding it."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def make_driver(provider: str, effort: str | None = None):
    if provider not in DEFAULT_MODEL:
        raise ValueError(f"unknown provider {provider!r}")
    upper = provider.upper()
    model = os.environ.get(f"RESPFILTER_MODEL_{upper}") or DEFAULT_MODEL[provider]
    key = os.environ.get(f"{upper}_API_KEY", "")
    if not key:
        raise RuntimeError(f"{upper}_API_KEY is not set (see .env.example)")
    if provider == "deepseek":
        from .deepseek_driver import DeepSeekDriver
        return DeepSeekDriver(model)
    from .deepseek_driver import ROUTER_KEY_PREFIX, ROUTER_URL, ChatCompletionsDriver
    if key.startswith(ROUTER_KEY_PREFIX):
        pin = os.environ.get(f"RESPFILTER_ROUTER_PROVIDER_{upper}", provider)
        return ChatCompletionsDriver(model, key, ROUTER_URL, pin=pin, effort=effort)
    if provider == "anthropic":
        from .anthropic_driver import AnthropicDriver
        return AnthropicDriver(model, effort or "medium")
    from .openai_driver import OpenAIDriver
    return OpenAIDriver(model, effort)
