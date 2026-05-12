# EmergencyNet v5 — Offline Disaster-Triage Mesh with Civilian Intake

> Submitted to **The Gemma 4 Good Hackathon** (Google DeepMind × Kaggle,
> Apr 2 – May 18, 2026, $200,000 prize pool).
> **Primary track:** Global Resilience.
> **Secondary technical tracks:** llama.cpp ($10k) + Ollama ($10k).

EmergencyNet is an **offline-first** disaster-triage system spanning **three
tiers**, each running a Gemma 4 model sized for its compute budget:

1. **Civilian self-help app** (Gemma 4 E2B / E4B on phone, sibling project) —
   always-offline first-aid AI. The "Call Rescue" button is internet-dependent:
   if online, it POSTs to base immediately; if offline, the message **queues
   in the phone's outbox** and flushes when connectivity returns. Timestamps
   preserve when the incident happened vs. when base received it.
2. **Field rescue team** (Gemma 4 E4B on OnePlus Pad via Termux + llama.cpp) —
   deterministic 12-question START/JumpSTART screening + 8 hidden-risk rules,
   with AI as an **escalate-only** advisor for free-text notes, multilingual
   translation (14 languages), and (POC) wound-photo vision.
3. **Command base** (Gemma 4 26B-A4B via Ollama on Colab L4, with local E4B
   fallback) — shadow inference, anomaly detection, dual-collection RAG
   advisor with thinking mode, function-calling for mesh-broadcast alerts.

The three tiers talk over **3 × Heltec WiFi LoRa 32 V4** radios
(923-925 MHz, AS923-HK band) plus an optional internet uplink for the
26B tier (Starlink-class — matching real disaster-command deployments
since 2022).

## Design philosophy: deterministic core, AI advisor

The 12-question screening, 8 hidden-risk rules, and START/JumpSTART tag
assignment are **pure Python** — no LLM in the loop. AI only enters where
it adds value (translation, free-text understanding, vision, strategic
summarisation, alert composition) and **can never override the
deterministic engine**. Every AI escalation path runs the same
`_filter_safe_suggestions` contract: No → Yes is acceptable; Yes / Unknown
can never be downgraded.

This matches FDA-cleared medical-AI deployment doctrine (decision support,
not decision maker) and matches the Global Resilience track's literal
meaning: **every AI tier can die and the system still triages correctly**.

## Architecture

```
┌─────────────────┐  HTTP (when up)  /  outbox flush (delayed)
│ Civilian app    │ ──────────────────────────────────┐
│ Gemma 4 E2B/E4B │                                    ▼
│ "Call Rescue"   │                  ┌──────────────────────────────┐
└─────────────────┘                  │ Command base (this system)   │
                                     │ ┌──────────────────────────┐ │
┌─────────────────┐                  │ │ Base PC + RTX 5060 8GB   │ │
│ OnePlus Pad     │ ───LoRa 226 B───▶│ │ Ollama: Gemma 4 E4B fb   │ │
│ Termux+llama.cpp│                  │ │ Gateway+shadow+anomaly   │ │
│ Gemma 4 E4B     │   923-925 MHz    │ │ Civilian intake + map    │ │
│ field UI        │                  │ │ Action engine            │ │
└─────────────────┘                  │ └──────────────────────────┘ │
        ▲                            │            │                 │
        │ mesh-broadcast alerts      │ Starlink   ▼                 │
        │ (Meshtastic text channel)  │ ┌──────────────────────────┐ │
        │                            │ │ Colab L4 24 GB           │ │
        └─────── mesh return ────────│ │ Ollama: Gemma 4 26B-A4B  │ │
                                     │ │ +thinking +function-call │ │
                                     │ │ Strategy advisor + RAG   │ │
                                     │ └──────────────────────────┘ │
                                     └──────────────────────────────┘
```

## Quickstart (no hardware, all loopback)

```bash
git clone <repo> EmergencyNet && cd EmergencyNet
python3 -m pip install -r requirements.txt

# 1) Self-tests
python scripts/run_tests.py
# Expected: 186 passed (192 if shapely is installed for geo_fence)

# 2) End-to-end demos (no LoRa needed; loopback transports)
python scripts/demo_e2e.py     # v3 baseline: 12 patients → SITREP
python scripts/demo_v4_e2e.py  # v4 path: multilingual + anomaly + mesh alert
python scripts/demo_v5_e2e.py  # v5 path: civilian intake + GPS map

# 3) Build RAG ChromaDB (one-time)
python scripts/build_rag_db.py --src data/json_cleaned

# 4) Run the UIs
python -m emergencynet.gradio_app        # field UI  → http://localhost:7860
python -m emergencynet.base_dashboard    # base UI   → http://localhost:7861
```

## Real-hardware setup

- **English:** `docs/DEPLOYMENT_GUIDE.md` — full step-by-step (Heltec V4 flashing, Meshtastic region setup, Termux + llama.cpp build, Ollama install, Colab L4 tunnel, range testing)
- **繁體中文(完整零準備假設版):** `docs/FIELD_BASE_SETUP_zh-TW.md` — 從沒做過任何準備開始,把 OnePlus Pad 前線端 + Base PC 基地端雙端跑通的完整流程
- **Helper scripts:**
  - `scripts/setup_field_pad.sh` — run inside Termux on the Pad; auto-builds llama.cpp + downloads Gemma 4 E4B + installs deps
  - `scripts/setup_base_pc.sh` — run on Linux/macOS base PC; auto-sets up venv + Ollama + pulls E4B + env vars

## What's new in v5

See **`docs/WHATS_NEW_v5.md`** and **`CHANGELOG.md`**. Headline:

- Civilian-app intake with **store-and-forward** (`civilian_intake.py`)
- Field-team **GPS via Meshtastic POSITION_APP** (`mesh_positions.py`)
- Live operations map combining radios + civilian distress + patient zones (`map_widget.py`)
- Base dashboard gets new **Map** and **Civilian intake** tabs
- 30 new tests (4 of them specifically for queued-offline behaviour)

## Test summary

```
=========================================================
Tests: 186 passed, 0 failed, 0 skipped
=========================================================
```

(Plus 6 geo_fence tests that pass once `shapely` is installed — they
require a native C extension that isn't available in every sandbox.)

## Hackathon proposal

Full Traditional-Chinese proposal in **`docs/PROPOSAL_v3_zh-TW.md`**.

## License

**Apache 2.0** — see `LICENSE`. Matches Gemma 4's own licence.

## Disclaimer

**Research / hackathon prototype. Not a medical device.** Not clinically
validated. AI outputs are decision support, not clinical orders. Final
triage decisions rest with qualified human clinicians.
