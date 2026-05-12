"""Base-station strategy advisor.

Takes a SITREP-style query plus the dual-collection RAG store and
produces a structured advice block:

    {
      "summary":      "one-paragraph overview",
      "hazmat":       "PPE / decontamination / hazard advice",
      "command":      "ICS / coordination advice",
      "citations":    [ {"source": "ERG 2024", "section": "..."} ],
      "raw":          "<full LLM response>"
    }

The advisor calls a local Ollama server (default ``gemma4:26b`` — the
26B Mixture-of-Experts model with 4B active parameters) over the
OpenAI-compatible HTTP API. Thinking mode is enabled by injecting the
``<|think|>`` token at the start of the system prompt (see
https://ai.google.dev/gemma/docs/capabilities/thinking). If Ollama is
unreachable, the advisor returns a deterministic best-effort summary
using only retrieved chunks — the system continues to function offline.
"""
from __future__ import annotations

import json
from typing import Dict, Any, List, Optional
from urllib import request, error

from .strategy_rag import RAGStore

DEFAULT_OLLAMA = "http://127.0.0.1:11434/v1/chat/completions"
DEFAULT_MODEL = "gemma4:26b"
# Gemma 4 thinking-mode trigger token. Prepending this to the system
# prompt makes the 26B/31B model emit a <|channel>thought ... <channel|>
# block before its final answer. We only need the final answer, but the
# extra reasoning measurably improves protocol citation accuracy.
GEMMA4_THINK_TOKEN = "<|think|>"


class StrategyAI:
    def __init__(
        self,
        rag: Optional[RAGStore] = None,
        endpoint: str = DEFAULT_OLLAMA,
        model: str = DEFAULT_MODEL,
        timeout_sec: float = 60.0,
    ):
        self.rag = rag or RAGStore()
        self.endpoint = endpoint
        self.model = model
        self.timeout_sec = timeout_sec

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------
    def advise(
        self,
        sitrep_text: str,
        hazmat_query: Optional[str] = None,
        command_query: Optional[str] = None,
        k: int = 4,
    ) -> Dict[str, Any]:
        hazmat_q = hazmat_query or sitrep_text
        command_q = command_query or sitrep_text

        try:
            hz = self.rag.query("hazmat", hazmat_q, k=k)
        except Exception:
            hz = []
        try:
            cm = self.rag.query("command", command_q, k=k)
        except Exception:
            cm = []

        context = self._format_context(hz, cm)
        prompt = self._build_prompt(sitrep_text, context)

        raw = self._call_llm(prompt)
        if not raw:
            return self._fallback(sitrep_text, hz, cm)

        return self._parse(raw, hz, cm)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _build_prompt(self, sitrep: str, context: str) -> str:
        return (
            "You are an Incident Command advisor. Use ONLY the supplied protocol\n"
            "excerpts. Cite sources by their tag (e.g. ERG_2024). Output JSON ONLY.\n\n"
            f"SITREP:\n{sitrep}\n\n"
            f"PROTOCOL EXCERPTS:\n{context}\n\n"
            "OUTPUT JSON SHAPE:\n"
            '{"summary":"...","hazmat":"...","command":"...",'
            '"citations":[{"source":"ERG_2024","section":"..."}]}\n'
        )

    def _format_context(self, hz: List[Dict[str, Any]], cm: List[Dict[str, Any]]) -> str:
        parts: List[str] = []
        for label, rows in (("HAZMAT", hz), ("COMMAND", cm)):
            for r in rows:
                meta = r.get("metadata") or {}
                src = meta.get("source", "?")
                sec = meta.get("section") or meta.get("page") or ""
                parts.append(
                    f"[{label}] source={src} section={sec}\n{r.get('text','').strip()}"
                )
        return "\n\n".join(parts) or "(no protocol excerpts retrieved)"

    def _call_llm(self, prompt: str) -> str:
        # Enable Gemma 4 thinking mode by prepending <|think|> to the
        # system prompt. The model will internally reason before answering;
        # we strip the <|channel>thought ...<channel|> block in _parse().
        system_prompt = (
            f"{GEMMA4_THINK_TOKEN}Respond with strict JSON only. No prose."
        )
        body = json.dumps({
            "model": self.model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
        }).encode("utf-8")
        try:
            req = request.Request(
                self.endpoint, data=body, method="POST",
                headers={"Content-Type": "application/json"},
            )
            with request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read().decode("utf-8")
        except (error.URLError, error.HTTPError, TimeoutError, OSError):
            return ""
        try:
            obj = json.loads(raw)
            return obj["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError):
            return ""

    def _parse(self, raw: str, hz, cm) -> Dict[str, Any]:
        import re
        # Strip Gemma 4 thinking-channel block, if present.
        text = re.sub(
            r"<\|channel\|?>\s*thought.*?<\|?channel\|>",
            "",
            raw,
            flags=re.DOTALL,
        )
        text = re.sub(r"```(?:json)?\s*", "", text)
        text = re.sub(r"```\s*", "", text)
        try:
            start = text.index("{")
            depth = 0
            for j in range(start, len(text)):
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                    if depth == 0:
                        obj = json.loads(text[start:j + 1])
                        break
            else:
                return self._fallback("", hz, cm)
        except (ValueError, json.JSONDecodeError):
            return self._fallback("", hz, cm)

        return {
            "summary": str(obj.get("summary", ""))[:1200],
            "hazmat": str(obj.get("hazmat", ""))[:1200],
            "command": str(obj.get("command", ""))[:1200],
            "citations": obj.get("citations", []) or [],
            "raw": raw,
        }

    def _fallback(self, sitrep: str, hz, cm) -> Dict[str, Any]:
        cit = []
        for r in (hz + cm):
            meta = r.get("metadata") or {}
            cit.append({"source": meta.get("source", "?"),
                        "section": meta.get("section", "")})
        return {
            "summary": "(LLM offline) Showing retrieved protocol excerpts only.",
            "hazmat": "\n\n".join(r["text"] for r in hz)[:1200],
            "command": "\n\n".join(r["text"] for r in cm)[:1200],
            "citations": cit,
            "raw": "",
        }
