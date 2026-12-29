"""Driver for the Anthropic Messages API (manual tool loop).

Choices that matter for the evaluation:

* ``tool_choice`` is left at ``auto``; this model rejects forced tool use.
  Tool schemas are strict, so arguments always match the schema.
* Thinking is adaptive (it cannot be turned off on this model) and the effort
  level is set explicitly and recorded, because the default differs by model.
* No fallback model is configured. A policy refusal is recorded as its own
  outcome (``stop = "refusal"``); letting another model answer would change
  which model the episode measures.
* The system prompt and tool list are cached; the full assistant content,
  thinking blocks included, is appended unchanged every turn.
"""
from __future__ import annotations

import anthropic

from ..agent import Turn


class AnthropicDriver:
    def __init__(self, model: str = "claude-opus-5-5", effort: str = "medium", max_tokens: int = 16000) -> None:
        self.model, self.effort, self.max_tokens = model, effort, max_tokens
        self.client = anthropic.Anthropic()
        self.messages: list[dict] = []
        self.system: list[dict] = []
        self.tools: list[dict] = []

    def start(self, system: str, tools: list[dict], user: str) -> Turn:
        self.system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        self.tools = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"],
                       "strict": True} for t in tools]
        self.messages = [{"role": "user", "content": user}]
        return self._send()

    def step(self, results: list[tuple[str, str]]) -> Turn:
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call_id, "content": content} for call_id, content in results]})
        return self._send()

    def _send(self) -> Turn:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=self.system,
            tools=self.tools,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            cache_control={"type": "ephemeral"},
            messages=self.messages,
        )
        usage = response.usage
        counts = {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                  "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
                  "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0}
        if response.stop_reason == "refusal":
            return Turn(stop="refusal", usage=counts)
        self.messages.append({"role": "assistant", "content": response.content})
        calls = [(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"]
        text = "".join(b.text for b in response.content if b.type == "text")
        if response.stop_reason == "tool_use" and calls:
            stop = "tools"
        elif response.stop_reason == "max_tokens":
            stop = "length"
        else:
            stop = "end"
        return Turn(calls=calls, text=text, stop=stop, usage=counts)
