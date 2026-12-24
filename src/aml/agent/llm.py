"""Model clients with one interface, so the same agent and gold set can compare a
hosted model with a small open-weight model running on your own computer.

Every client returns a list of content blocks in one shape:
    {"type": "text", "text": ...}
    {"type": "tool_use", "id": ..., "name": ..., "input": {...}}
No third-party packages are needed; requests use the standard library.
"""
from __future__ import annotations

import json
import os
import urllib.request


class AnthropicClient:
    """Claude through the Anthropic Messages API. Needs ANTHROPIC_API_KEY."""

    url = "https://api.anthropic.com/v1/messages"

    def __init__(self, model: str | None = None, max_tokens: int = 1500):
        self.api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise RuntimeError("Set ANTHROPIC_API_KEY to run the agent with Claude.")
        self.model = model or os.environ.get("AML_AGENT_MODEL", "claude-sonnet-5-5")
        self.max_tokens = max_tokens
        self.name = f"anthropic:{self.model}"

    def respond(self, system: str, messages: list, tools: list) -> tuple[list, dict]:
        body = {"model": self.model, "max_tokens": self.max_tokens, "system": system,
                "messages": messages, "tools": tools, "temperature": 0}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), method="POST",
                                     headers={"x-api-key": self.api_key,
                                              "anthropic-version": "2023-06-01",
                                              "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
        return data["content"], data.get("usage", {})


class OllamaClient:
    """A local open-weight model served by Ollama (http://localhost:11434).
    Data never leaves the computer. Pick a model that supports tool calling.
    Set AML_OLLAMA_THINK=0 to turn off a reasoning model's thinking step, which
    makes small models practical on a laptop. AML_OLLAMA_NUM_PREDICT caps the
    length of each reply, so a model that rambles cannot stall a run."""

    def __init__(self, model: str | None = None, host: str = "http://localhost:11434"):
        self.model = model or os.environ.get("AML_LOCAL_MODEL", "qwen3:8b")
        self.url = host.rstrip("/") + "/api/chat"
        self.name = f"ollama:{self.model}"

    @staticmethod
    def _to_ollama(system: str, messages: list) -> list:
        out = [{"role": "system", "content": system}]
        names = {}   # tool_use id -> tool name, so results can be labelled for Ollama
        for m in messages:
            if isinstance(m["content"], str):
                out.append({"role": m["role"], "content": m["content"]})
                continue
            text = "".join(b.get("text", "") for b in m["content"] if b["type"] == "text")
            calls = [{"function": {"name": b["name"], "arguments": b["input"]}}
                     for b in m["content"] if b["type"] == "tool_use"]
            names.update({b["id"]: b["name"] for b in m["content"] if b["type"] == "tool_use"})
            results = [b for b in m["content"] if b["type"] == "tool_result"]
            if results:
                for b in results:
                    out.append({"role": "tool", "content": b["content"],
                                "tool_name": names.get(b["tool_use_id"], "")})
            else:
                msg = {"role": m["role"], "content": text}
                if calls:
                    msg["tool_calls"] = calls
                out.append(msg)
        return out

    def respond(self, system: str, messages: list, tools: list) -> tuple[list, dict]:
        options = {"temperature": 0}
        if os.environ.get("AML_OLLAMA_NUM_PREDICT"):
            options["num_predict"] = int(os.environ["AML_OLLAMA_NUM_PREDICT"])
        body = {"model": self.model, "stream": False, "options": options,
                **({"think": False} if os.environ.get("AML_OLLAMA_THINK") == "0" else {}),
                "messages": self._to_ollama(system, messages),
                "tools": [{"type": "function", "function": {
                    "name": t["name"], "description": t["description"],
                    "parameters": t["input_schema"]}} for t in tools]}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), method="POST",
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            data = json.loads(r.read())
        msg = data["message"]
        blocks = []
        if msg.get("content"):
            blocks.append({"type": "text", "text": msg["content"]})
        for i, c in enumerate(msg.get("tool_calls") or []):
            args = c["function"]["arguments"]
            if isinstance(args, str):
                args = json.loads(args)
            blocks.append({"type": "tool_use", "id": f"call_{len(messages)}_{i}",
                           "name": c["function"]["name"], "input": args})
        usage = {"input_tokens": data.get("prompt_eval_count"), "output_tokens": data.get("eval_count")}
        return blocks, usage


class ScriptedClient:
    """A fake model for tests: replays prepared responses, so the agent loop,
    tools and checker can be tested without a network or an API key."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.name = "scripted"

    def respond(self, system, messages, tools):
        import copy
        self.calls.append(copy.deepcopy(messages))
        step = self.script.pop(0)
        return (step(messages) if callable(step) else step), {}
