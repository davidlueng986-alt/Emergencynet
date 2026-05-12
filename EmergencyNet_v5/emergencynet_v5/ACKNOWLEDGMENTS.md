# Acknowledgments

## Hackathon

This project is submitted to **The Gemma 4 Good Hackathon**, hosted by
**Kaggle in partnership with Google DeepMind**.

- **Competition page:** <https://www.kaggle.com/competitions/gemma-4-good-hackathon>
- **Start date:** April 2, 2026
- **Final submission deadline:** May 18, 2026 (23:59 UTC)
- **Prize pool:** USD 200,000 (across general, impact-focused, and technical categories)
- **License of Gemma 4:** Apache 2.0 (open weights, commercial use permitted)
- **Track focus for this submission:** **Global Resilience** (disaster
  response) — with secondary technical-track relevance to **llama.cpp**
  (on-device E4B) and **Ollama** (base-station 26B-A4B).

### Hackathon focus areas (5 categories)

1. Future of Education
2. Health and Sciences
3. Digital Equity
4. **Global Resilience** ← EmergencyNet's primary track
5. Safety

### Submission requirements (per Kaggle)

- Working demo
- Public code repository
- Technical write-up describing how Gemma 4 has been applied
- Short video demonstrating real-world use

This repo provides the working demo + code + technical write-up.
The video is to be produced before the deadline.

## Models

This project uses **Gemma 4** (Google DeepMind, April 2026), specifically:

- **Gemma 4 E4B** (~5 B effective parameters, edge-optimized) for
  on-device inference on the field tablet (OnePlus Pad, llama.cpp +
  Termux). Same family also runs in the sibling civilian self-help app.
- **Gemma 4 26B-A4B** (Mixture-of-Experts, 26 B total / 4 B active)
  for the base-station strategy advisor and function-calling tier
  (Ollama on Colab L4 reached over Starlink-equivalent uplink).

Both models are released under **Apache 2.0** by Google DeepMind.
Native function calling (used in `action_engine.py`) and multimodal
capability (used in `multimodal.py`) are documented features of Gemma 4.

## Gemma 4 feature inventory (honest pinpoint)

EmergencyNet calls Gemma 4 at **5 code locations** doing **5 user-facing
features**. Other inference paths in the codebase use deterministic
Python or other models — accurately disclosed below.

| Module | Calls Gemma 4? | Which model | Feature |
|---|---|---|---|
| `field_ai.py` | ✅ yes | Gemma 4 E4B (llama.cpp on Termux) | Free-text notes review (escalate-only) |
| `multilingual.py` | ✅ yes (via field_ai) | Gemma 4 E4B | 14-language translation + notes review |
| `multimodal.py` | ✅ yes (POC) | Gemma 4 E4B vision | Wound-photo / scene-photo escalation |
| `strategy_ai.py` | ✅ yes | Gemma 4 26B-A4B + thinking | RAG-grounded strategic advisor |
| `action_engine.py` | ✅ yes (via base_ai) | Gemma 4 26B-A4B + function calling | Compose mesh-broadcast alerts |
| `strategy_rag.py` | ❌ no | sentence-transformers MiniLM-L6-v2 ONNX | RAG retrieval (Chroma default) |
| `sitrep_generator.py` | ❌ no | pure-Python markdown template | SITREP rendering |
| `comparator.py` | ❌ no (rule-based) | — | Field vs shadow diff detection |
| `shadow_inference.py` | ❌ no | — | Re-screening from wire-decoded fields |
| `risk_engine.py`, `triage_core.py`, `screening.py` | ❌ no | — | Deterministic 12-Q + 8 hidden-risk rules + START/JumpSTART |
| `bit_packer.py`, `lora_bridge.py`, `geo_fence.py`, `meshtastic_broadcaster.py`, `mesh_positions.py`, `civilian_intake.py`, `map_widget.py` | ❌ no | — | Networking / GPS / storage / rendering |

## Reference protocols and standards

EmergencyNet's deterministic triage core implements algorithms from:

- **START** (Simple Triage and Rapid Treatment) — Hoag Hospital + Newport Beach Fire Department, 1983
- **JumpSTART** (pediatric variant) — Lou Romig MD, 2002
- **ATLS 11th Edition** (Advanced Trauma Life Support) — American College of Surgeons Committee on Trauma, 2025
- **PHTLS 10th Edition** (Pre-Hospital Trauma Life Support) — NAEMT
- **2024 AHA / Red Cross First Aid Guidelines** — AHA + American Red Cross
- **WHO EMT Standards 2021** — World Health Organization
- **CDC Blast Injury Guidelines** — Centers for Disease Control and Prevention
- **ALSO** (Advanced Life Support in Obstetrics) — American Academy of Family Physicians
- **ERG 2024** (Emergency Response Guidebook) — US DOT PHMSA + Transport Canada + SCT Mexico
- **NIMS / FEMA** — IS-100.c, IS-200.c, IS-700.b — Federal Emergency Management Agency
- **JESIP** (Joint Emergency Services Interoperability Programme) — United Kingdom
- **INSARAG Guidelines V2** — International Search and Rescue Advisory Group (UN OCHA)

These are cited in code comments, RAG chunks, and triage rationales.

## Open-source dependencies

- **Gradio** — Hugging Face (Apache 2.0)
- **ChromaDB** — Chroma (Apache 2.0)
- **shapely** — Shapely contributors (BSD-3-Clause)
- **Meshtastic** — Meshtastic project (GPL-3.0) *(transport-only; no derivative-work concerns since we link to it as an optional driver)*
- **llama.cpp** — Georgi Gerganov + contributors (MIT)
- **Ollama** — Ollama (MIT)
- **Folium** — python-visualization (MIT) — optional, for live map
- **sentence-transformers** — UKP Lab + contributors (Apache 2.0)

## RAG corpus disclosure

The 120 RAG chunks in `data/json_cleaned/` are **AI-generated reference
material with citation tags** pointing to the canonical sources listed
above. The PDFs themselves were not extracted into this repo — see
`docs/RAG_INVENTORY.md` for the full inventory and `docs/MASTER_RAG_PROMPT.md`
for the prompt to upgrade to real PDF-extracted chunks. Recommended first
upgrade target: ERG 2024 (free, 392 pages, ~80 high-fidelity chunks).

## Tooling acknowledgment

Substantial code and documentation drafts during this hackathon sprint
were produced with assistance from **Anthropic Claude** via the public
chat interface. All design decisions, deterministic triage logic,
hardware integration choices, clinical citations, and final code review
remained with the EmergencyNet team. Drafted artifacts were tested,
reviewed, and modified by the team before inclusion.

## Disclaimer

EmergencyNet is a **research / hackathon prototype**. It is **not a
medical device** and has **not been clinically validated**. The
deterministic triage core implements published algorithms but has not
been tested in real disaster operations. The advisor outputs from the
LLM are **decision support, not clinical orders** — final triage
decisions rest with qualified human clinicians. Do not deploy in real
mass-casualty operations without appropriate clinical validation,
regulatory approval (where applicable), and integration with local
incident command structures.
