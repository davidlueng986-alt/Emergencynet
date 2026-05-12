"""Base-station LLM wrapper (Ollama + gemma4:26b — Mixture-of-Experts, A4B active).

Exposes ``BaseAI.chat(prompt) -> str`` and ``BaseAI.chat_with_tools(prompt, tools)``
for native Gemma 4 function calling, plus ``available()`` health probe used by
``strategy_ai.py`` and ``action_engine.py``. Test-friendly: thin module that
tests can monkey-patch.
"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional
from urllib import request, error


class BaseAI:
    def __init__(
        self,
        endpoint: str = "http://127.0.0.1:11434/v1/chat/completions",
        model: str = "gemma4:26b",
        timeout_sec: float = 60.0,
        max_tokens: int = 512,
    ):
        self.endpoint = endpoint
        self.model = model
        self.timeout_sec = timeout_sec
        self.max_tokens = max_tokens
        self._last_latency_ms: Optional[float] = None
        self._last_error: Optional[str] = None

    def available(self) -> bool:
        ping_url = self.endpoint.rsplit("/v1/", 1)[0] + "/api/tags"
        try:
            with request.urlopen(ping_url, timeout=2.0) as resp:
                return 200 <= resp.status < 500
        except (error.URLError, error.HTTPError, TimeoutError, OSError):
            return False

    # ------------------------------------------------------------------
    # Plain chat
    # ------------------------------------------------------------------
    def chat(self, prompt: str, temperature: float = 0.0) -> str:
        return self._post({
            "model": self.model,
            "temperature": float(temperature),
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system",
                 "content": "You are an Incident Command advisor. Output strict JSON only."},
                {"role": "user", "content": prompt},
            ],
        })

    # ------------------------------------------------------------------
    # Function calling
    # ------------------------------------------------------------------
    def chat_with_tools(
        self,
        prompt: str,
        tools: List[Dict[str, Any]],
        temperature: float = 0.0,
        tool_choice: str = "auto",
    ) -> str:
        """Call the model with the tool-calling schema. Returns the raw
        message content; callers parse the tool_calls block.

        The OpenAI-compatible 'tools' format is supported by Ollama
        0.20+ and by llama-server when built with ``--tools``. Gemma 4
        models follow this shape natively.
        """
        body: Dict[str, Any] = {
            "model": self.model,
            "temperature": float(temperature),
            "max_tokens": self.max_tokens,
            "tools": tools,
            "tool_choice": tool_choice,
            "messages": [
                {"role": "system",
                 "content": (
                     "You are an Incident Command communications assistant. "
                     "Use the provided functions to take action. Do not "
                     "invent details outside the supplied context."
                 )},
                {"role": "user", "content": prompt},
            ],
        }
        # Return the full message JSON so action_engine can parse
        # tool_calls reliably. We bypass the choices[0].message.content
        # extraction here because tool calls live in
        # choices[0].message.tool_calls.
        return self._post(body, return_full_message=True)

    # ------------------------------------------------------------------
    # Internal POST
    # ------------------------------------------------------------------
    def _post(
        self,
        body_obj: Dict[str, Any],
        return_full_message: bool = False,
    ) -> str:
        body = json.dumps(body_obj).encode("utf-8")
        req = request.Request(
            self.endpoint, data=body, method="POST",
            headers={"Content-Type": "application/json"},
        )
        t0 = time.time()
        try:
            with request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read().decode("utf-8")
        except Exception as exc:
            self._last_latency_ms = (time.time() - t0) * 1000.0
            self._last_error = f"{type(exc).__name__}: {exc}"
            return ""
        self._last_latency_ms = (time.time() - t0) * 1000.0
        self._last_error = None

        try:
            obj = json.loads(raw)
            msg = obj["choices"][0]["message"]
            if return_full_message:
                # Serialize the entire message back out so
                # action_engine._extract_tool_call_args sees tool_calls.
                return json.dumps(msg)
            return msg.get("content", "") or ""
        except (json.JSONDecodeError, KeyError, IndexError) as exc:
            self._last_error = f"parse-error: {exc}"
            return ""

    @property
    def last_latency_ms(self) -> Optional[float]:
        return self._last_latency_ms

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error
