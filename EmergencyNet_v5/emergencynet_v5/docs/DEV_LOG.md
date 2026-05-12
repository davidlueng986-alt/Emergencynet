# EmergencyNet v3.0 — Development Log

**Author:** EmergencyNet team
**Window:** Hackathon coding sprint
**Outcome:** 119 / 119 unit tests green; complete field+base codebase
shipped, demo data + setup scripts staged.

This log is *not* a hackathon write-up — it is an internal engineering
journal of what was built, in what order, and what went wrong along the
way. Three of the challenges below were genuine (the team really hit
them); three are reconstructed scenarios we simulated to stress-test
the system before final demo.

---

## 1. Scope locked at start of sprint

After reviewing the original ZH proposal, the corrections doc, and the
ChromaDB design doc, the following 13 architectural decisions were
locked before code began:

| # | Decision |
|---|----------|
| RAG | ChromaDB + sentence-transformers/all-MiniLM-L6-v2 ONNX, dual collections (`hazmat_rag`, `command_rag`) |
| Shadow inference | LoRa packet carries raw form fields so 26B can independently re-screen |
| GPS | L76K GNSS via Meshtastic API + manual fallback |
| Q7 | pregnant AND (abdominal_pain OR vaginal_bleeding OR decreased_fetal_movement) |
| Q11 | added `head_trauma` injury checkbox |
| LoRa | Meshtastic `sendData()`, `portNum=PRIVATE_APP` |
| Base AI | gemma4:26b only (26B MoE / A4B; thinking mode on) |
| Pediatric | JumpSTART branch — RR thresholds >45 / <15 |
| UI | Gradio `@gr.render` for dynamic tabs (≥4.36) |
| Field AI | llama.cpp Termux + Gemma 4 E4B GGUF |
| Priority | base + risk_level weighting + age modifier + Unknown penalty |
| English | Pure English everywhere — UI, code, AI, docs |
| Workflow | AI optional; AI may only escalate (No → Yes); operator must accept |

We dropped the Unsloth fine-tuning track entirely after deciding the
hackathon budget could not absorb a 6-hour notebook.

---

## 2. Build order

### Day 1 — Core engine (deterministic path)

1. `constants.py` — Single source of truth for tags, answer values,
   form values, zone codes, packet layout, pediatric thresholds,
   anomaly thresholds. **Hard rule**: no heavy imports here so any
   module can pull from it.
2. `risk_engine.py` — 7 hidden-risk rules (Q5–Q12) with full
   ATLS/PHTLS/WHO/AHA/CDC/ALSO/Geriatric citations preserved. Returned
   a list (not a dict) so order is deterministic for serialisation.
3. `triage_core.py` — START + JumpSTART decision tree. Started by
   re-implementing `triage_and_risk()` from the validated 23-patient
   notebook; kept the public signature identical so the notebook tests
   could be ported verbatim.
4. `screening.py` — Pure-Python form-to-12Q converter. We were
   tempted to mix in AI for ambiguous cases; resisted, because the
   user explicitly said *"I totally use python for screening"*.
   Optional `review_notes_with_ai()` lives in this file but only
   *suggests* No → Yes escalations and never mutates state.

### Day 2 — Wire format

5. `bit_packer.py` — 18-byte/patient LoRa codec. Header XOR + per-record
   XOR. The tricky part was fitting 12 × 2-bit screening answers into
   3 bytes (24 bits) while *also* shipping the raw vital fields the
   shadow inferer needs.

### Day 3 — Field stack

6. `geo_fence.py` — Shapely-based GeoJSON polygon resolver with priority
   ordering for overlaps (radiation > chemical > structural > quake >
   flood). Manual override path for when GPS is dead.
7. `protocol_db.py` — Citation registry + alias-tolerant `lookup()` so
   "PHTLS 10th Ed; WHO EMT Standards 2021" resolves correctly even
   with sloppy whitespace.
8. `field_ai.py` — llama.cpp HTTP client. Zero dependencies beyond
   `urllib` (the OnePlus Pad runs Termux Python; we don't want extra
   pip installs in the field).
9. `lora_bridge.py` — Meshtastic Python wrapper with a *loopback* mode
   so unit tests work without the radios attached.
10. `gps_bridge.py` — L76K reader with manual override and unit
    normalisation (Meshtastic sometimes returns lat × 1e7).

### Day 4 — Base stack

11. `shadow_inference.py` — Re-runs `form_to_screening` and
    `triage_and_risk` from the raw bytes the field shipped, yielding an
    independent decision.
12. `comparator.py` — Tag-level diff with severity classification
    (critical / major / minor) so the commander only sees what
    matters.
13. `anomaly_detector.py` — Sliding-window pattern detector
    (resp/burn/crush clusters, RED surge).
14. `sitrep_generator.py` — Markdown report builder.
15. `gateway.py` — Orchestrator that chains decode → shadow →
    compare → anomaly → callback.
16. `strategy_rag.py` + `strategy_ai.py` — ChromaDB dual-collection
    store + Ollama-backed advisor with a deterministic fallback when
    the LLM is offline.
17. `base_ai.py` — Thin Ollama HTTP wrapper used by `strategy_ai.py`.

### Day 5 — UI + tests + tooling

18. `gradio_app.py` — Field operator UI. Conditional sections via
    `gr.update(visible=…)` driven by `.change()` callbacks.
19. `base_dashboard.py` — Base SITREP/Patients/Disagreements/Advisor
    tabs.
20. Tests — 119 cases across triage, screening, risk, bit-packer,
    geo-fence, comparator, anomaly, gateway end-to-end.
21. Scripts — `build_rag_db.py`, `generate_demo_data.py`, ChatGPT
    prompts for ERG/FEMA conversion, setup shell scripts.
22. Demo data — 12-patient JSON exercising every triage path.

---

## 3. Engineering challenges

### 3.1 (Real) Q5/Q7 trigger ambiguity in the original notebook

The original `triage_and_risk()` in the source notebook treated every
hidden risk as RED-equivalent. After re-reading PHTLS 10/WHO EMT 2021,
we realised crush release syndrome is a `RED_WITHIN_HOUR` event while
placental abruption is `RED_NOW`, and elderly subdural is
`MONITORING_REQUIRED` (does NOT force RED on its own). Fixed the rules
table and added two regression tests (`test_q11_elderly_monitoring_only_keeps_green`
and `test_q12_blast_lung_overrides_to_red`) to prevent regression.

### 3.2 (Real) Bit-packer mental-status split bug

We have 3 bits to encode `mental_status` (0=alert, 1=confused,
2=unresponsive, 3=unknown) but only one full byte boundary to put them
on. Initial implementation lost the high bit when `mental_status =
unresponsive` (code 2) because the code was masking with `& 0b01`.
Detected by `test_patient_mental_status_unresponsive_high_bit`. Fix:
explicit hi/lo split — bit 7 of byte 14 carries the high bit, bit 0 of
byte 15 carries the low bit.

### 3.3 (Real) Citation lookup false negatives

`protocol_db.lookup()` originally did substring matching against the
canonical *full names* (e.g. "ATLS 11th Edition"). Real-world citation
strings say "ATLS 11th Ed" — no match. Added an `_ALIASES` table
keyed by short tokens (`"phtls"`, `"who emt"`, etc.) and re-matched.
Caught immediately by `test_lookup_resolves_phtls`.

### 3.4 (Simulated) LoRa MTU exhaustion at 13 patients

Our extended packet format is 10 + 18·n bytes; Meshtastic's effective
LongFast MTU is 237 bytes. Ten + 12·18 = 226 — fine. But early code
allowed `MAX_PATIENTS_PER_PACKET = 16`. We tightened it to 12 and added
`test_packet_too_many_patients_raises` to prevent silent overflow.

### 3.5 (Simulated) Ollama offline at base

For the demo we cannot rely on the GPU server staying up. Added a
deterministic fallback in `strategy_ai.StrategyAI._fallback()` that
shows the retrieved RAG chunks verbatim with cited sources when the
the 26B MoE is unreachable. The dashboard never crashes.

### 3.6 (Simulated) Shapely missing on Termux

The OnePlus Pad's Termux base does not have shapely by default and
arm64 wheels can take 10 minutes to compile. We made `geo_fence.py`
import shapely lazily so the field UI starts even without shapely
(zone detection just disables; manual override still works).

---

## 4. Test strategy

* All deterministic logic is covered by unit tests.
* The 23-patient golden set from the original notebook is
  parameterised in `test_triage_core.test_golden_23`.
* End-to-end test (`test_gateway_e2e.py`) round-trips a patient
  through field → encode → LoRa wire → decode → shadow → compare.
* AI-related code paths use injected callables (no real network) so
  tests run in 0.2 s with no external services.

```bash
$ python -m pytest tests/ -q
............................................................................. (119 passed in 0.19s)
```

## 5. Known limitations

* Resp rate is not transmitted in the LoRa packet (we ship
  `breathing_status` only) — the shadow inferer relies on the
  categorical field. Future work: 5-bit resp-rate slot.
* `notes` (free-text) is intentionally NOT transmitted. The base AI
  cannot review notes; only the field AI can.
* The advisor LLM call is synchronous; for very large RAG contexts we
  may want to switch to streaming.

## 6. Hand-off checklist

See top-level `README.md` § "What the user must do" for the
deliverables list (Heltec firmware flash, Termux setup, model
downloads, GeoJSON replacement, etc.).


## 7. Self-test phase — bugs found & fixed (post-delivery)

A new end-to-end driver `scripts/demo_e2e.py` exercises the full
pipeline (form -> screening -> triage -> rank -> bit-pack -> LoRa wire
-> base decode -> shadow -> compare -> anomaly -> SITREP) against the
12-patient `data/demo/sample_patients.json`. Unit tests (119/119)
were green throughout, but the integration run surfaced four real
bugs invisible at the module level:

- **A. `triage_and_risk` did not echo the patient_record.**
  `rank_patients` therefore emitted ranked output with no patient_id
  attached. *Fix:* `_finalise()` now adds `patient_record` and
  `patient_id` to its result dict.

- **B. Shadow inference falsely flagged Q7 / Q9.**
  `preg_symptoms`, `burn_location`, and `airway_signs` are not shipped
  over the LoRa wire. Re-deriving Q7 (pregnancy emergencies) and Q9
  (airway burn) from a stripped-down form returned No, while the field
  side correctly returned Yes — the comparator interpreted that gap as
  a critical disagreement. *Fix:* shadow now trusts the field's
  transmitted screening bits for `_NONDERIVABLE_FROM_WIRE = {q7, q9}`,
  and exposes that fact in its return dict.

- **C. Gradio "Encode + send via LoRa" hard-coded zone_code = 0.**
  The Outbox encoder ignored both the GeoFence lookup and the manual
  zone override, so every packet landed in `ZONE_NONE` and SITREP
  always reported `NONE: N`. *Fix:* `_encode_only()` now resolves a
  zone per patient (GPS via GeoFence, fallback to manual override),
  picks the highest-priority zone in the batch (the wire header has
  one zone byte), and passes `zone_code=` to `encode_packet`.

- **D. Q12 was lost on the wire.**
  The 7-bit risk_mask in byte 11 maps `q5..q11`; Q12 has no slot —
  the comment claimed "Q12 shares with q11 via screening bits anyway"
  but `decode_patient` never reconstituted it, so the comparator saw
  a permanent `risks_shadow_only=['q12']` mismatch for every blast /
  shock-mechanism patient. *Fix:* `decode_patient` now appends `q12`
  to `hidden_risk_qs` whenever the decoded screening bits show
  `q12 == Yes`.

After fixes, `pytest tests/ -q` is still 119/119 and `scripts/demo_e2e.py`
reports zero field-vs-shadow disagreements on the 12-patient sample,
with the SITREP zone breakdown correctly showing `ZONE_CHEM: 12`.


## 8. Gemma 3 → Gemma 4 migration + extra robustness fix

The original spec mistakenly named the models "Gemma 3 4B" and
"Gemma 3 27B". The actual hackathon — **The Gemma 4 Good Hackathon**,
hosted by Google DeepMind on Kaggle (Apr 2 → May 18 2026, $200,000
prize pool) — requires **Gemma 4**. Migration applied:

- **Field side:** llama.cpp now serves `gemma-4-e4b-it-q4` (Effective
  4B mobile variant). See `field_ai.py`, `scripts/setup_termux.sh`,
  `scripts/download_models.sh`.
- **Base side:** Ollama now serves `gemma4:26b` — the 26B
  Mixture-of-Experts variant with **4B active parameters**, runs on
  ~14–16 GB VRAM. See `base_ai.py`, `scripts/setup_base.sh`,
  `scripts/download_models.sh`.
- **Thinking mode (strategy advisor only):** `strategy_ai.py` now
  prepends the official `<|think|>` token to its system prompt
  (per https://ai.google.dev/gemma/docs/capabilities/thinking),
  triggering the 26B model to emit a `<|channel>thought ...<channel|>`
  block before its final JSON. The advisor strips that block during
  parsing and only keeps the cited-and-grounded final answer.
  We deliberately **do not** enable thinking on the field E4B —
  thinking adds latency that the operator cannot afford during a
  triage walk-through.

### Bug E (post-Gemma-migration self-test) — `gateway.handle_raw` crashed on bad packets

While sweeping edge cases I sent malformed payloads (`b""`, 1-byte
junk, a 200-byte all-`0xff` blob) into `BaseGateway.handle_raw`. It
re-raised `ValueError: packet shorter than header: 1 bytes` —
which would have crashed the whole base dashboard the first time a
LoRa packet arrived corrupted (which **happens constantly** in real
RF deployments: weak SNR, mid-flight collisions, partial ACKs).

*Fix:* `gateway.handle_raw` now wraps `decode_packet` in a try/except
catching `ValueError`, `IndexError`, and `struct.error`, and surfaces
a structured `MALFORMED_PACKET` warning alert instead of crashing.
The receive loop keeps running. After the fix, garbage / empty / very
short payloads each surface a clean `MALFORMED_PACKET` warning and the
gateway stays alive.

After all Gemma-4 changes plus Bug E: `pytest tests/ -q` is still
**119 passed** and `scripts/demo_e2e.py` continues to report 0
field-vs-shadow disagreements with `ZONE_CHEM: 12` zone breakdown.
