"""Multilingual translation + screening review.

Wraps the field LLM (Gemma 4 E4B locally on Termux, or a base / Colab
endpoint) with a single bilingual prompt that:

  1. Detects the source language of operator-entered notes
  2. Translates to English while preserving medical terms verbatim
  3. Suggests Yes/No escalations for the 7 hidden-risk questions

The output is consumed by ``screening.apply_suggestions`` exactly like
the existing English-only ``review_notes_with_ai`` flow — the parser
preserves the "AI may only escalate No -> Yes, never override Yes or
Unknown" safety property.

Design constraints follow ``field_ai.py``:
    - Network failure or model offline returns an empty result, never
      throws — caller falls back to the deterministic pipeline.
    - Output is strict JSON; parser is defensive against
      hallucinated keys.

The same prompt template is used for E4B (on-device) and 26B (base
station) — only the endpoint differs. This keeps a single source of
truth for the translation contract.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

from .constants import (
    ANSWER_YES, ANSWER_NO, ANSWER_UNKNOWN,
    SCREENING_QUESTIONS,
)


# ---------------------------------------------------------------------------
# Languages the system advertises support for. Gemma 4 supports 35+ out of the
# box per Google's release notes; this list is the *operator-facing* short
# list shown in the UI dropdown. Auto-detect handles anything else.
# ---------------------------------------------------------------------------
SUPPORTED_LANGUAGES = (
    ("auto", "Auto-detect"),
    ("en",   "English"),
    ("zh",   "Mandarin Chinese (中文)"),
    ("zh-tw","Traditional Chinese (繁體)"),
    ("ja",   "Japanese (日本語)"),
    ("ko",   "Korean (한국어)"),
    ("vi",   "Vietnamese (Tiếng Việt)"),
    ("id",   "Indonesian (Bahasa Indonesia)"),
    ("tl",   "Filipino (Tagalog)"),
    ("th",   "Thai (ภาษาไทย)"),
    ("ms",   "Malay (Bahasa Melayu)"),
    ("ar",   "Arabic (العربية)"),
    ("es",   "Spanish (Español)"),
    ("fr",   "French (Français)"),
)


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------
_SYSTEM_PROMPT = (
    "You are a multilingual disaster-triage screening reviewer. Your job is "
    "twofold:\n"
    "  1. Translate any non-English notes to English, preserving medical terms "
    "     and units verbatim. Do NOT paraphrase clinical findings.\n"
    "  2. Evaluate whether the notes mention symptoms that warrant ANSWERING "
    "     YES on any of the 7 hidden-risk screening questions. You may ONLY "
    "     suggest changing No -> Yes. You may NEVER override Yes or Unknown.\n"
    "\n"
    "The 7 hidden-risk questions are:\n"
    "  q5 — Entrapment >30 min (crush syndrome risk)\n"
    "  q6 — Distended/rigid abdomen (occult internal hemorrhage)\n"
    "  q7 — Pregnancy abdominal pain or bleeding\n"
    "  q8 — New-onset altered mental status post-trauma (head injury)\n"
    "  q9 — Airway-burn signs (singed nasal hair, soot, hoarse, stridor)\n"
    "  q11 — Elderly (>=65) with head impact and confusion\n"
    "  q12 — Close-range blast exposure (blast lung risk)\n"
    "\n"
    "Output STRICT JSON ONLY. No prose. No markdown. Schema:\n"
    "  {\n"
    '    "detected_lang": "<ISO 639-1 code or \\"unknown\\">",\n'
    '    "translation_en": "<English translation; identical to input if already English>",\n'
    '    "suggestions": [\n'
    '      {"q": "q9", "from": "No", "to": "Yes", '
    '       "rationale": "<short clinical justification>"}\n'
    "    ]\n"
    "  }\n"
    "\n"
    "If notes do not warrant any escalation, return suggestions: []."
)


_USER_TEMPLATE = (
    "Operator notes (any language):\n"
    "<<<\n"
    "{notes}\n"
    ">>>\n"
    "\n"
    "Current screening answers (for context — do not modify Yes or Unknown):\n"
    "{current_answers}\n"
    "\n"
    "Return JSON only."
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def translate_and_review(
    notes: str,
    current_answers: Dict[str, str],
    ai_callable: Callable[[str], str],
    source_lang_hint: str = "auto",
) -> Dict[str, Any]:
    """Run translation + escalation review.

    Args:
        notes:           free-text operator notes in any supported language
        current_answers: dict q1..q12 -> Yes/No/Unknown (current screening)
        ai_callable:     function(prompt: str) -> str returning model text
        source_lang_hint: ISO code or "auto" (auto-detect)

    Returns dict with:
        ok:             True if call succeeded and JSON parsed
        detected_lang:  ISO code or "unknown"
        translation_en: English text (== notes if already English)
        suggestions:    list of {q, from, to, rationale} for No -> Yes only
        raw:            raw model output for audit
        error:          error message if not ok
    """
    if not notes or not notes.strip():
        return {
            "ok": True,
            "detected_lang": "n/a",
            "translation_en": "",
            "suggestions": [],
            "raw": "",
            "error": None,
        }

    answers_text = "\n".join(
        f"  {q}: {current_answers.get(q, ANSWER_UNKNOWN)}"
        for q in SCREENING_QUESTIONS
    )
    user = _USER_TEMPLATE.format(notes=notes, current_answers=answers_text)
    if source_lang_hint != "auto":
        user = f"(Hint: source language is {source_lang_hint})\n\n" + user
    prompt = f"{_SYSTEM_PROMPT}\n\n{user}"

    try:
        raw = ai_callable(prompt)
    except Exception as exc:
        return _err(str(exc), "")

    if not raw or not raw.strip():
        return _err("empty model output", raw or "")

    parsed = _parse_strict_json(raw)
    if parsed is None:
        return _err("could not parse JSON", raw)

    suggestions = _filter_safe_suggestions(
        parsed.get("suggestions", []),
        current_answers,
    )
    return {
        "ok": True,
        "detected_lang": str(parsed.get("detected_lang", "unknown")).strip()[:8],
        "translation_en": str(parsed.get("translation_en", notes)).strip(),
        "suggestions": suggestions,
        "raw": raw,
        "error": None,
    }


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------
_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
_VALID_QS = set(SCREENING_QUESTIONS)


def _parse_strict_json(raw: str) -> Optional[Dict[str, Any]]:
    """Defensive JSON extractor — pulls the first {...} block if the model
    wraps prose around it.
    """
    raw = raw.strip()
    # strip code fences if present
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = _JSON_BLOCK_RE.search(raw)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None


def _filter_safe_suggestions(
    raw_suggestions: Any,
    current_answers: Dict[str, str],
) -> List[Dict[str, str]]:
    """Enforce the safety contract — only No -> Yes, only valid q keys.

    This is the same shape the existing `screening.apply_suggestions`
    consumer expects. Anything that fails validation is silently dropped;
    the model cannot trick the system into downgrading.
    """
    out: List[Dict[str, str]] = []
    if not isinstance(raw_suggestions, list):
        return out

    for s in raw_suggestions:
        if not isinstance(s, dict):
            continue
        q = str(s.get("q", "")).lower().strip()
        frm = str(s.get("from", "")).strip()
        to = str(s.get("to", "")).strip()
        rationale = str(s.get("rationale", ""))[:300]

        if q not in _VALID_QS:
            continue
        if frm != ANSWER_NO or to != ANSWER_YES:
            continue
        # Refuse to override the operator's current Yes/Unknown
        if current_answers.get(q) != ANSWER_NO:
            continue

        out.append({
            "q": q,
            "from": ANSWER_NO,
            "to": ANSWER_YES,
            "rationale": rationale,
        })
    return out


def _err(msg: str, raw: str) -> Dict[str, Any]:
    return {
        "ok": False,
        "detected_lang": "unknown",
        "translation_en": "",
        "suggestions": [],
        "raw": raw,
        "error": msg,
    }
