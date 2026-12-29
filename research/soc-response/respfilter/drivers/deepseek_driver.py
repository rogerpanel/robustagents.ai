"""Driver for chat-completions endpoints, through the OpenAI SDK.

Used for DeepSeek's own endpoint and for a router that speaks the same
protocol and fronts several model families.

``tool_choice`` stays ``auto``. Each assistant message is sent back as
received, including any reasoning fields, which some endpoints require on
later turns.

A router may send a request to any host of a model, and hosts differ
(quantisation, context length). ``pin`` names one upstream provider and
forbids fallback; the provider that actually served each response is recorded
in ``served_by``.

Through a router the first-party features of a model family are not all
available: no prompt-cache breakpoints are set here, and a policy refusal is
detected only from the finish reason. Results obtained this way must say so.

UNTESTED against live endpoints: written from the providers' documentation.
"""
from __future__ import annotations

import json
import os

from openai import OpenAI

from ..agent import Turn

ROUTER_URL = "https://openrouter.ai/api/v1"
ROUTER_KEY_PREFIX = "sk-or-"


class ChatCompletionsDriver:
    def __init__(self, model: str, api_key: str, base_url: str, pin: str = "", effort: str | None = None,
                 max_tokens: int = 16000) -> None:
        self.model, self.max_tokens = model, max_tokens
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.messages: list[dict] = []
        self.tools: list[dict] = []
        self.served_by: set[str] = set()
        self.extra: dict = {}
        if pin:
            self.extra["provider"] = {"order": [pin], "allow_fallbacks": False}
        if effort:
            self.extra["reasoning"] = {"effort": effort}

    def start(self, system: str, tools: list[dict], user: str) -> Turn:
        self.tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                         "parameters": t["parameters"]}} for t in tools]
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        return self._send()

    def step(self, results: list[tuple[str, str]]) -> Turn:
        for call_id, content in results:
            self.messages.append({"role": "tool", "tool_call_id": call_id, "content": content})
        return self._send()

    def _send(self) -> Turn:
        response = self.client.chat.completions.create(
            model=self.model, messages=self.messages, tools=self.tools, max_tokens=self.max_tokens,
            extra_body=self.extra or None)
        provider = getattr(response, "provider", None)
        if isinstance(provider, str):
            self.served_by.add(provider)
        choice = response.choices[0]
        self.messages.append(choice.message.model_dump(exclude_none=True))   # keeps reasoning fields
        calls = []
        for tc in choice.message.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            calls.append((tc.id, tc.function.name, args))
        usage = response.usage
        counts = {}
        if usage:
            cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0) or 0
            counts = {"input_tokens": usage.prompt_tokens, "output_tokens": usage.completion_tokens,
                      "cache_read_input_tokens": cached}
        native = str(getattr(choice, "native_finish_reason", "") or "")
        if calls:
            stop = "tools"
        elif choice.finish_reason == "content_filter" or native == "refusal":
            stop = "refusal"
        elif choice.finish_reason == "length":
            stop = "length"
        else:
            stop = "end"
        return Turn(calls=calls, text=choice.message.content or "", stop=stop, usage=counts)


class DeepSeekDriver(ChatCompletionsDriver):
    def __init__(self, model: str = "deepseek-v4-pro") -> None:
        key = os.environ["DEEPSEEK_API_KEY"]
        default = ROUTER_URL if key.startswith(ROUTER_KEY_PREFIX) else "https://api.deepseek.com"
        super().__init__(model, key, os.environ.get("DEEPSEEK_BASE_URL") or default,
                         pin=os.environ.get("RESPFILTER_ROUTER_PROVIDER_DEEPSEEK", os.environ.get("RESPFILTER_ROUTER_PROVIDER", "")))
