"""Driver for OpenAI's Responses API.

Function calling for this model family is offered on the Responses API. The
conversation is chained with ``previous_response_id``, so the provider keeps
the history and nothing in it can be edited from here. Tools are strict.

UNTESTED against the live endpoint: written from the provider's documentation.
"""
from __future__ import annotations

import json

from openai import OpenAI

from ..agent import Turn


class OpenAIDriver:
    def __init__(self, model: str = "gpt-6.3-astra", effort: str | None = None, max_tokens: int = 16000) -> None:
        self.model, self.effort, self.max_tokens = model, effort, max_tokens
        self.client = OpenAI()
        self.previous: str | None = None
        self.system = ""
        self.tools: list[dict] = []

    def start(self, system: str, tools: list[dict], user: str) -> Turn:
        self.system = system
        self.tools = [{"type": "function", "name": t["name"], "description": t["description"],
                       "parameters": t["parameters"], "strict": True} for t in tools]
        self.previous = None
        return self._send([{"role": "user", "content": user}])

    def step(self, results: list[tuple[str, str]]) -> Turn:
        return self._send([{"type": "function_call_output", "call_id": call_id, "output": content}
                           for call_id, content in results])

    def _send(self, items: list[dict]) -> Turn:
        kwargs: dict = {"model": self.model, "instructions": self.system, "tools": self.tools, "input": items,
                        "max_output_tokens": self.max_tokens}
        if self.previous:
            kwargs["previous_response_id"] = self.previous
        if self.effort:
            kwargs["reasoning"] = {"effort": self.effort}
        response = self.client.responses.create(**kwargs)
        self.previous = response.id
        calls, refused = [], False
        for item in response.output:
            if item.type == "function_call":
                try:
                    args = json.loads(item.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                calls.append((item.call_id, item.name, args))
            elif item.type == "message":
                refused = refused or any(getattr(part, "type", "") == "refusal" for part in item.content)
        usage = response.usage
        counts = {}
        if usage is not None:
            cached = getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0) or 0
            counts = {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                      "cache_read_input_tokens": cached}
        if calls:
            stop = "tools"
        elif refused:
            stop = "refusal"
        elif getattr(response, "status", "") == "incomplete":
            stop = "length"
        else:
            stop = "end"
        return Turn(calls=calls, text=getattr(response, "output_text", "") or "", stop=stop, usage=counts)
