"""Multimodal wound-photo review (Gemma 4 vision).

Hackathon POC: photo + form data -> structured escalation suggestions.

Deployment context for the demo:
    - Local field device (8 GB OnePlus Pad) does NOT have enough RAM to
      run E4B + BF16 mmproj (~5.2 GB resident) alongside Gradio + the
      Termux base OS. We host the multimodal model on Colab and route
      the photo + form data through an HTTPS endpoint over the field
      device's tethered base-station Internet (Starlink-equivalent in
      production deployment scenario).
    - This module provides the same OUTPUT CONTRACT as multilingual.py
      so downstream code (screening.apply_suggestions, gradio_app render)
      sees a uniform suggestion shape regardless of source modality.

Safety contract (preserved from text-only field_ai):
    - Vision model may ONLY suggest No -> Yes escalations on the 7
      hidden-risk questions.
    - Yes / Unknown are never overridden.
    - Photo never traverses LoRa — only the resulting text suggestions
      are eligible for inclusion in the patient record sent to base.
    - Photo is stored locally with the patient record for forensic
      review (same volume as the patient JSON).

The multimodal endpoint speaks the OpenAI-compatible Vision API shape
because Ollama, llama-server, and Colab-hosted vLLM all support it.
Image is sent base64-encoded; the prompt places the image BEFORE the
text per Gemma 4 multimodal ordering requirement (see HuggingFace model
card — text-before-image causes GGML_ASSERT failures in older builds).
"""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib import request, error

from .constants import (
    ANSWER_YES, ANSWER_NO,
    SCREENING_QUESTIONS,
)
from .multilingual import _parse_strict_json, _filter_safe_suggestions  # reuse


_SYSTEM_PROMPT = (
    "You are a disaster-triage visual reviewer. Given a single photo of a "
    "patient or wound and a structured form summary, suggest whether any of "
    "the 7 hidden-risk screening questions should escalate from No to Yes "
    "based on visual findings.\n"
    "\n"
    "You may ONLY suggest No -> Yes. You may NEVER override Yes or Unknown. "
    "If the image is uninformative, low-light, blurred, or shows nothing "
    "clinically relevant, return suggestions: [].\n"
    "\n"
    "Visual signs that justify each escalation:\n"
    "  q5  — visible compression by debris, ischemic limb appearance, "
    "         compartment swelling — suggest ONLY if form indicates entrapment\n"
    "  q6  — distended abdomen, visible bruising over flank/torso\n"
    "  q9  — facial burn, singed nasal hair, soot in mouth/nostril, "
    "         carbonaceous sputum, swelling of lips/tongue\n"
    "  q11 — elderly patient with visible head impact (raccoon eyes, "
    "         Battle's sign, scalp laceration in elderly per form)\n"
    "  q12 — close-range blast pattern (powder burns, peppering, tympanic "
    "         injury suggested by ear bleeding, reported enclosed-space exposure)\n"
    "\n"
    "Output STRICT JSON only. Schema:\n"
    "  {\n"
    '    "image_useful": true|false,\n'
    '    "visual_findings": "<2-3 sentence description of what is seen>",\n'
    '    "suggestions": [\n'
    '      {"q": "q9", "from": "No", "to": "Yes", '
    '       "rationale": "<short visual+clinical justification>"}\n'
    "    ]\n"
    "  }"
)


# ---------------------------------------------------------------------------
# Public client
# ---------------------------------------------------------------------------
class MultimodalReviewer:
    """Client for a remote (or local) Gemma 4 vision endpoint.

    The endpoint must speak the OpenAI vision-chat content-array format
    (works with Ollama 0.20+, llama-server vision build, vLLM, and
    Colab-hosted serving).
    """

    def __init__(
        self,
        endpoint: str = "http://127.0.0.1:8080/v1/chat/completions",
        model: str = "gemma-4-e4b-it-vision",
        timeout_sec: float = 30.0,
        max_tokens: int = 384,
    ):
        self.endpoint = endpoint
        self.model = model
        self.timeout_sec = timeout_sec
        self.max_tokens = max_tokens
        self._last_latency_ms: Optional[float] = None
        self._last_error: Optional[str] = None

    # ------------------------------------------------------------------
    # Health probe — same convention as field_ai/base_ai
    # ------------------------------------------------------------------
    def available(self) -> bool:
        # Try /health first (llama.cpp), fall back to /api/tags (Ollama).
        for sfx in ("/health", "/api/tags"):
            url = self.endpoint.rsplit("/v1/", 1)[0] + sfx
            try:
                with request.urlopen(url, timeout=2.0) as resp:
                    if 200 <= resp.status < 500:
                        return True
            except (error.URLError, error.HTTPError, TimeoutError, OSError):
                continue
        return False

    # ------------------------------------------------------------------
    # Review
    # ------------------------------------------------------------------
    def review_photo(
        self,
        image_path: str | Path | bytes,
        form_summary: Dict[str, Any],
        current_answers: Dict[str, str],
    ) -> Dict[str, Any]:
        """Run a vision review.

        Args:
            image_path:      path to JPG/PNG, OR raw bytes
            form_summary:    dict with form fields (age, sex, mechanism,
                             injury_types, breathing/pulse/mental etc.)
            current_answers: q1..q12 -> Yes/No/Unknown
        """
        try:
            b64 = _encode_image_b64(image_path)
        except Exception as exc:
            return _err(f"image-encode-error: {exc}", "")

        form_text = _format_form_summary(form_summary)
        answer_text = "\n".join(
            f"  {q}: {current_answers.get(q, 'Unknown')}"
            for q in SCREENING_QUESTIONS
        )

        # IMPORTANT: image content block MUST come before the text block
        # per Gemma 4 multimodal ordering requirement.
        body = json.dumps({
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{b64}",
                            },
                        },
                        {
                            "type": "text",
                            "text": (
                                f"Patient form summary:\n{form_text}\n\n"
                                f"Current screening answers (do not override "
                                f"Yes or Unknown):\n{answer_text}\n\n"
                                "Return JSON only."
                            ),
                        },
                    ],
                },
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
        except Exception as exc:
            self._last_latency_ms = (time.time() - t0) * 1000.0
            self._last_error = f"{type(exc).__name__}: {exc}"
            return _err(self._last_error, "")
        self._last_latency_ms = (time.time() - t0) * 1000.0

        try:
            obj = json.loads(raw)
            content = obj["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError) as exc:
            return _err(f"response-parse: {exc}", raw)

        parsed = _parse_strict_json(content)
        if parsed is None:
            return _err("could not parse model JSON", content)

        suggestions = _filter_safe_suggestions(
            parsed.get("suggestions", []), current_answers,
        )
        return {
            "ok": True,
            "image_useful": bool(parsed.get("image_useful", False)),
            "visual_findings": str(parsed.get("visual_findings", ""))[:600],
            "suggestions": suggestions,
            "raw": content,
            "latency_ms": self._last_latency_ms,
            "error": None,
        }

    @property
    def last_latency_ms(self) -> Optional[float]:
        return self._last_latency_ms

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _encode_image_b64(image: str | Path | bytes) -> str:
    if isinstance(image, (bytes, bytearray)):
        data = bytes(image)
    else:
        p = Path(image)
        if not p.exists():
            raise FileNotFoundError(p)
        data = p.read_bytes()
    if len(data) > 8 * 1024 * 1024:
        # Hard cap — Colab/local endpoints choke on very large images,
        # and clinical photos rarely need >8 MB.
        raise ValueError(f"image too large: {len(data)} bytes")
    return base64.b64encode(data).decode("ascii")


def _format_form_summary(form: Dict[str, Any]) -> str:
    """Compact, readable summary for the model."""
    keys = (
        "age", "sex", "mechanism", "zone",
        "injury_types", "burn_location", "airway_signs",
        "breathing_status", "pulse_radial", "mental_status",
        "entrapped_minutes", "is_pregnant", "preg_symptoms",
    )
    lines: List[str] = []
    for k in keys:
        v = form.get(k)
        if v in (None, "", []):
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        lines.append(f"  {k}: {v}")
    return "\n".join(lines) if lines else "  (no form data)"


def _err(msg: str, raw: str) -> Dict[str, Any]:
    return {
        "ok": False,
        "image_useful": False,
        "visual_findings": "",
        "suggestions": [],
        "raw": raw,
        "latency_ms": None,
        "error": msg,
    }
