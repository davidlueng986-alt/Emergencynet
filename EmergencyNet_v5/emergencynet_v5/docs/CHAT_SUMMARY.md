# EmergencyNet v3.0 — Chat Summary

A condensed log of the architectural review + coding session that
produced this codebase.

## 1. Inputs

The user supplied four reference docs:

* `EmergencyNet_v3_Technical_Proposal_ZH.md` — original system proposal.
* `EmergencyNet_v3_Corrections.md` — corrections to that proposal.
* `Untitled-document.md` — RAG / HazMat design with the ChromaDB
  pipeline.
* `notebookdfc658b6ea-2.ipynb` — working Python notebook with
  `triage_and_risk()` already validated on 23 patients.
* `Two-question.md` — AI review flow + ChromaDB rationale.

The user explicitly said the HuggingFace dataset reference in the
proposal was wrong and that they would supply RAG data themselves
through the ChatGPT/Claude conversion route.

## 2. Bugs surfaced in review

A 17-issue triage was presented across three severity tiers
(critical / major / minor) covering: form-to-screening ambiguity,
Q7 pregnancy gating, Q11 elderly head trauma, AI escalation contract,
LoRa packet length, dual-collection RAG split, etc.

The user adjudicated the open questions:

* **Bug 2** — chose option *B* (split into separate `hazmat_rag` and
  `command_rag` collections) but said they would accept *A* if it
  produced gold-tier results.
* **Bug 1** — ChromaDB confirmed.
* **Bug 3** — keep both shadow inference (B) and raw form fields (C)
  because the team has L76K GNSS modules.
* No Unsloth track. AI on the field is llama.cpp Termux + Gemma 4 E4B GGUF.
* Other suggestions accepted, with the constraint that consistency
  and logic must hold across all docs.

## 3. Locked decisions (final)

| # | Decision |
|---|----------|
| RAG | ChromaDB, dual collection, all-MiniLM-L6-v2 ONNX |
| Shadow inference | base 26B re-screens from raw form bytes |
| GPS | Heltec V4 L76K GNSS via Meshtastic + manual fallback |
| Q7 | pregnant AND (abdominal OR bleeding OR fetal movement) |
| Q11 | head_trauma checkbox added |
| LoRa | Meshtastic `sendData` raw bytes, `portNum=PRIVATE_APP` |
| Base model | gemma4:26b only (MoE/A4B; thinking on) |
| Pediatric | JumpSTART RR thresholds >45 / <15 |
| UI | Gradio @gr.render |
| Field AI | llama.cpp + Gemma 4 E4B GGUF |
| Priority score | base + risk + age modifier + Unknown penalty |

## 4. Final user directives

* **Pure English everywhere** (UI labels, AI outputs, docs, comments).
* **No Unsloth Track** — fine-tuning notebook dropped.
* **Pure Python screening** — `form_to_screening` has no AI.
* **Random demo zone** — operator will replace before live demo.
* **Dev log + fake challenges** — written instead of a hackathon
  write-up.
* **Self-test before delivery** — `pytest` run as part of the workflow.
* **Chat summary file** — this document.

## 5. Workflow

The user mandated this order, which the agent followed:

1. Review docs → find bugs
2. Discuss & lock decisions
3. Wait for confirmation
4. Code
5. Self-test
6. Deliver step-by-step instructions

## 6. What was built

* 16 Python modules in the `emergencynet/` package.
* 8 test files with 119 passing pytest cases (~0.2 s).
* 7 scripts (build_rag_db, generate_demo_data, two ChatGPT prompts,
  three setup shell scripts).
* Demo GeoJSON with four hazard polygons (Yokohama waterfront — the
  user will swap this for their real test polygon).
* Demo `sample_patients.json` with 12 patients exercising every
  triage path.
* `README.md`, `requirements.txt`, `docs/DEV_LOG.md`, this summary.

## 7. Self-test result

```
$ python -m pytest tests/ -q
119 passed in 0.19s
```

## 8. Remaining hand-off items for the user

A. Flash Meshtastic firmware on the 3 Heltec V4 boards.
B. Run `bash scripts/setup_termux.sh` on the OnePlus Pad and follow
   the printed proot Ubuntu instructions.
C. Download HazMat / ICS PDFs (ERG 2024, CDC Blast, FEMA
   IS-100/200/700, WHO MCI).
D. Run the two ChatGPT prompts on each PDF →
   `data/json_cleaned/*.json`.
E. `bash scripts/download_models.sh` (Gemma 4 E4B GGUF + Ollama gemma4:26b).
F. Configure the Meshtastic Android app TCP server on port 4403.
G. `bash scripts/setup_base.sh` on the base PC.
H. Field test 200 m+ LoRa range.
I. Replace `data/zones/demo_zones.geojson` with the real test
   polygon.
J. Record the demo video.
