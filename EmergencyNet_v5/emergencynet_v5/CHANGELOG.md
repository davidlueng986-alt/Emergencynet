# Changelog

All notable changes to EmergencyNet.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: hackathon-internal, not semver.

---

## [v5] — 2026-05-12 (current)

### Added
- **`emergencynet/civilian_intake.py`** — HTTP intake endpoint for the
  sibling civilian self-help app's "Call Rescue" button. Schema-validated
  POST with `incident_id`, `lat`/`lon`, `summary_en`, `raw_text`,
  `language`, `severity_hint`, `phone_id` (hashed), `ts`,
  **`queued_offline`** flag.
- **Store-and-forward semantics** — civilian app's outbox queues messages
  when offline; flush on connectivity restore preserves the original
  incident timestamp (`ts`) while recording the base-arrival time
  (`received_ts`). 6-hour long-window dedup catches outbox retries.
- **`emergencynet/mesh_positions.py`** — `MeshPositionTracker` subscribes
  to Meshtastic `POSITION_APP` (portnum 3) packets and maintains a live
  dict of field-team radio positions. Auto-normalises `int*1e7` and
  `float` coordinate formats. Stale-after threshold filters dead nodes.
- **`emergencynet/map_widget.py`** — `render_map_html` produces a
  self-contained Folium HTML map with three layers: 🔵 field radios,
  🆘 civilian distress (severity-colour-coded), 🔴🟡🟢⚫ patient zones
  (triage-tag-colour-coded). Plain-HTML fallback when Folium isn't
  installed.
- **Base dashboard:**
  - New **Map** tab with auto-refresh every 5 s (gracefully degrades if
    `gr.Timer` unsupported)
  - New **Civilian intake** tab with live feed table, hidden Gradio API
    endpoint (`api_name="civilian_distress"`), and manual injection
    panel for debug / demo
- **`scripts/demo_v5_e2e.py`** — end-to-end demo of civilian intake +
  GPS map without hardware (uses loopback transports)
- **30 new tests** in `tests/test_civilian_features.py`:
  - 8 mesh_positions (coord normalise, stale filter, portnum routing, bridge attach)
  - 14 civilian_intake (validation, severity fallback, dedup, ack, max cap, callbacks, queued_offline flow, long-window dedup)
  - 8 map_widget (centre calculation, folium fallback, marker colour mapping)

### Changed
- **`emergencynet/base_dashboard.py`** — `DashboardState` now owns a
  `MeshPositionTracker` and a `CivilianIntake`. New `attach_mesh()`
  method wires the position tracker to a LoRa bridge. Civilian-report
  callback pushes into the existing `broadcast_log` so commanders see a
  unified feed.
- **`scripts/run_tests.py`** — path now relative to `scripts/` (was
  hard-coded to `emergencynet_v4` directory)
- **`README.md`** + **`ACKNOWLEDGMENTS.md`** — refreshed for v5
- **`docs/WHATS_NEW_v4.md`** → **`docs/WHATS_NEW_v5.md`** — superseded

### Removed
- HK-specific demo storyline (`HK_INTEGRATION.md`) replaced by neutral
  `docs/CIVILIAN_APP_INTEGRATION.md`. The technical content
  (deployment, wiring) is preserved; the narrative framing isn't.
- HK-specific test filename (`test_hk_additions.py`) renamed to
  `test_civilian_features.py`.

### Migration notes
- `attach_to_bridge(bridge, tracker)` (from `mesh_positions.py`) must be
  called once after the LoRa bridge is constructed, so the tracker
  subscribes to POSITION_APP packets without disturbing the existing
  APP_PORT 256 patient-packet pipeline.
- The civilian intake's HTTP endpoint is exposed via Gradio's
  `api_name="civilian_distress"` (default; recommended). Optional Flask
  blueprint via `make_flask_blueprint(intake)` if you want a dedicated
  port (deployment guide explains both).
- All v3/v4 tests still pass — additive change, no breaking refactor.

### Test summary
```
Tests: 186 passed, 0 failed, 0 skipped
(192 with shapely installed)
```

---

## [v4] — 2026-05-10

### Added
- `multilingual.py` — 14-language notes review (zh, en, vi, id, tl, ms, th, ja, ko, ar, fr, pt, hi, my)
- `multimodal.py` — Colab POC wound-photo vision review via Gemma 4 E4B
- `base_ai.py` — Ollama wrapper with `chat()` + `chat_with_tools()` (function calling); env-var endpoint override
- `action_engine.py` — function-calling-driven mesh broadcast composer with `BROADCAST_POLICY` + `compose_mesh_alert` schema
- `meshtastic_broadcaster.py` — text-channel alert sender; UTF-8 safe truncation for CJK; rate-limited with critical bypass
- 44 new tests, 30 new RAG chunks (Asia + chemical depth + global MCI + HK + industrial)
- `docs/COVERAGE_AND_HARDWARE.md` — RAG inventory, Colab L4 path explanation
- `docs/RAG_UPGRADE_GUIDE_zh-TW.md` — step-by-step PDF → RAG upgrade
- `docs/TESTING_GUIDE_zh-TW.md` — same-PC field + base test guide
- `scripts/colab_base_setup.py` — Colab L4 + Ollama + ngrok scaffold
- `scripts/demo_v4_e2e.py` — multilingual + anomaly + function-call e2e demo

### Changed
- `gradio_app.py` — added "Multilingual AI review" button
- `base_dashboard.py` — added "Broadcasts" tab + ActionEngine wiring
- Test count: 119 → 163 (added 44)
- Added q10 (neurogenic shock) hidden-risk rule → 7 → **8 rules**

---

## [v3] — 2026-05-08 (pre-hackathon baseline)

Initial offline triage stack:
- 21 production modules
- 119 tests
- Deterministic 12-Q START/JumpSTART + 7 hidden-risk rules
- LoRa wire format (18 B/patient, 226 B/packet)
- ChromaDB dual-collection RAG (hazmat + command)
- 26B-A4B strategy advisor with thinking mode + RAG citations
- Field UI (Gradio) + base dashboard
- Geo-fencing (5 hazard zone types)
- Anomaly detection (RED_SURGE, respiratory cluster, burn cluster)
