"""Field-side LLM wrapper (llama.cpp Termux + Gemma 4 GGUF).

Wraps the llama.cpp server's OpenAI-compatible HTTP endpoint. The wrapper
exposes a single ``ai_callable(prompt) -> str`` function compatible with
``screening.review_notes_with_ai``.

Design constraints:
    - AI is OPTIONAL — if the model is offline, ``available()`` returns
      False and callers fall back to the deterministic engine.
    - The wrapper has zero hard dependencies beyond ``urllib`` so the
      OnePlus Pad doesn't need extra Python packages.

Default endpoint: http://127.0.0.1:8080/v1/chat/completions  (llama.cpp)
"""
from __future__ import annotations

import json
import time
from typing import Optional, Callable
from urllib import request, error


class FieldAI:
    """Tiny client for a local llama.cpp / Gemma 4 GGUF server."""

    def __init__(
        self,
        endpoint: str = "http://127.0.0.1:8080/v1/chat/completions",
        model: str = "gemma-4-e4b-it-q4",
        timeout_sec: float = 12.0,
        max_tokens: int = 256,
    ):
        self.endpoint = endpoint
        self.model = model
        self.timeout_sec = timeout_sec
        self.max_tokens = max_tokens
        self._last_latency_ms: Optional[float] = None
        self._last_error: Optional[str] = None

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------
    def available(self) -> bool:
        """Quick reachability check — does NOT consume tokens."""
        ping_url = self.endpoint.rsplit("/v1/", 1)[0] + "/health"
        try:
            req = request.Request(ping_url, method="GET")
            with request.urlopen(req, timeout=2.0) as resp:
                return 200 <= resp.status < 500
        except (error.URLError, error.HTTPError, TimeoutError, OSError):
            return False

    @property
    def last_latency_ms(self) -> Optional[float]:
        return self._last_latency_ms

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    def chat(self, prompt: str, temperature: float = 0.0) -> str:
        """Send a single prompt as the user turn and return assistant text.

        Returns "" on any failure and stores the error in ``last_error``.
        """
        body = json.dumps({
            "model": self.model,
            "temperature": float(temperature),
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system",
                 "content": "You are a disaster triage screening reviewer. "
                            "Output JSON only. Never invent symptoms not in the notes."},
                {"role": "user", "content": prompt},
            ],
        }).encode("utf-8")

        req = request.Request(
            self.endpoint, data=body, method="POST",
            headers={"Content-Type": "application/json"},
        )
        t0 = time.time()
        try:
            with request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read().decode("utf-8")
            self._last_latency_ms = (time.time() - t0) * 1000.0
            self._last_error = None
        except Exception as exc:
            self._last_latency_ms = (time.time() - t0) * 1000.0
            self._last_error = f"{type(exc).__name__}: {exc}"
            return ""

        try:
            obj = json.loads(raw)
            return obj["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError) as exc:
            self._last_error = f"parse-error: {exc}"
            return ""

    # ------------------------------------------------------------------
    # Compatibility callable
    # ------------------------------------------------------------------
    def as_callable(self) -> Callable[[str], str]:
        return self.chat


# Module-level convenience: a singleton with default settings used by the UI.
_default: Optional[FieldAI] = None


def get_default() -> FieldAI:
    global _default
    if _default is None:
        _default = FieldAI()
    return _default
