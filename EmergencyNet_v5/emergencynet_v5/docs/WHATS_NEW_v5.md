# What's New in v5

v5 closes the loop between the **separate civilian self-help app** (sibling
project, not in this repo) and the EmergencyNet base station, and adds
live operational GPS map.

The civilian app already runs Gemma 4 E2B / E4B locally on the user's
phone for offline first-aid guidance. What was missing: when the user
taps "Call Rescue", how does the base station receive that message,
especially when network is intermittent?

v5 answers that with three new modules + dashboard wiring.

## Three new modules

### `civilian_intake.py` — store-and-forward HTTP intake

Receives POST requests from civilian phones with this schema:

```json
{
  "incident_id":     "uuid",
  "lat":             22.3193,
  "lon":             114.1694,
  "summary_en":      "person not breathing, suspect cardiac arrest",
  "raw_text":        "<original-language input>",
  "language":        "yue" | "zh" | "en" | "vi" | "id" | "tl" | ...,
  "severity_hint":   "critical" | "high" | "moderate" | "info",
  "phone_id":        "anonymous-hashed-token",
  "ts":              1715420400.0,
  "queued_offline":  true | false
}
```

**Store-and-forward semantics** (the key v5 clarification):

- The civilian app's **offline first-aid guidance** is always available
  (Gemma 4 runs locally on the phone).
- The civilian app's **"Call Rescue" / upload-to-base** button is
  internet-dependent.
- If the phone has internet, the POST hits this endpoint immediately.
- If the phone has no internet (disaster zone), the message is
  **queued in the phone's outbox** with full timestamp + GPS.
- When connectivity returns — passing Wi-Fi, relief-vehicle hotspot,
  Starlink burst at an aid post, partial cell restoration — the outbox
  flushes automatically.
- Delayed messages arrive carrying `queued_offline=true` and the
  **original** `ts`; base records the **arrival** time as `received_ts`.
- Snapshot adds `delayed=True` so the map can render an ⏱ icon.

**Two dedup windows:**
- Short (60 s) — handles live-network retries.
- Long (6 h) — handles outbox retries when the app re-sends the same
  `incident_id` from a slow-flushing queue.

**Deliberate split: civilian data never goes over LoRa.** The 18-byte/patient
LoRa wire format is for trained operators only; mixing in civilian
distress would (a) flood the band, (b) bypass the operator-validation
chain that LoRa packets implicitly carry, (c) require LoRa hardware on
civilian phones (unrealistic).

### `mesh_positions.py` — field-team GPS tracker

Subscribes to Meshtastic **POSITION_APP** (portnum 3) packets coming
through the existing `lora_bridge` and maintains a live dict:

```python
{
  "node_id": "...",
  "name":    "EN-FIELD-01",
  "lat":     22.3193,
  "lon":     114.1694,
  "rssi":    -91,
  "snr":     7.5,
  "last_seen_ts": 1715420400.0,
  "age_s":   12.3,
  ...
}
```

GPS source can be either the Heltec V4's optional GNSS module (L76K via
SH1.25 8-pin) or the paired phone's GPS injected through the Meshtastic
Android app. Auto-normalises `int*1e7` vs `float` degrees.

`attach_to_bridge()` wires this in **without disturbing** the existing
APP_PORT 256 patient-packet pipeline.

### `map_widget.py` — combined live ops map

Renders a self-contained HTML map (Folium-backed) with three marker
classes overlaid:

- 🔵 Field-team radios — blue circles, popup shows RSSI/SNR/last seen
- 🆘 Civilian distress — coloured markers by severity (red/orange/amber/blue)
- 🔴🟡🟢⚫ Patient triage zones — circle markers by START tag colour

Folium missing → graceful plain-HTML fallback so the dashboard never
crashes.

## Base dashboard

Two new tabs alongside existing SITREP / Patients / Disagreements /
Advisor / Inject test packet / Broadcasts:

### Map tab
Auto-refresh every 5 s (graceful when `gr.Timer` not available — manual
refresh button always works).

### Civilian intake tab
- Live feed table (incident_id / severity / lang / summary / delayed / age / acked)
- Hidden Gradio API endpoint: civilian app POSTs to
  `https://<base-host>/gradio_api/call/civilian_distress`
- Manual JSON injection panel for demo / debug

Alternative: `make_flask_blueprint(intake)` in `civilian_intake.py`
exposes the same endpoints on a dedicated Flask port if you'd rather
not use Gradio's API surface.

## Tests

| Test | Count |
|---|---|
| v3 baseline | 119 |
| v4 additions (multilingual / multimodal / action / mesh broadcast / base AI) | 44 |
| **v5 additions (civilian intake / mesh positions / map widget)** | **30** |
| **Total** | **186** |
| Plus shapely-required geo_fence tests (env-dependent) | +6 → 192 |

Of the 30 v5 tests, 4 specifically verify the store-and-forward flow:

- `test_queued_offline_flag_preserved` — outbox message arrives with
  preserved historical timestamp, `delayed=True` exposed in snapshot
- `test_long_dedup_window_for_offline_retries` — outbox retries within
  6 h are deduped, short-window default 60 s does not apply
- `test_long_dedupe_window_constant_is_reasonable` — sanity check
- (plus the existing dedup / acknowledgment / severity / cap tests
  carried over from v4)

## Demo

```bash
python scripts/demo_v5_e2e.py
```

Exercises:
1. Two field-team radios reporting position via Meshtastic mesh
2. Civilian app submits a **live** distress report
3. Civilian app submits a **delayed (queued_offline=true) outbox** report from 47 min ago
4. Civilian app retries the outbox message → long-window dedup catches it
5. Dashboard snapshot shows the delayed marker
6. Commander acknowledges live report
7. Combined live map renders all three marker types

Sample output excerpt (real demo run):

```
A. Civilian app with live internet — distress submitted now:
  → {'ok': True, 'incident_id': 'live-001', 'duplicate': False, 'error': None}

B. Civilian app had no internet when wall collapsed 47 min ago.
   Connectivity returns — outbox flushes the queued message:
  → {'ok': True, 'incident_id': 'outbox-002', 'duplicate': False, 'error': None}

C. Civilian app retries the same outbox message a minute later
   (network blip). Should be deduped (queued_offline → long window):
  → {'ok': True, 'incident_id': 'outbox-002', 'duplicate': True, 'error': None}

  • LONG_DEDUPE_WINDOW_S:        21600s (6h)
```

## Deployment

See **`docs/DEPLOYMENT_GUIDE.md`** for the full setup (Heltec V4
flashing, Termux + llama.cpp, Ollama, Colab L4 tunnel, range testing).

See **`docs/CIVILIAN_APP_INTEGRATION.md`** for civilian-app
integration details (HTTP wire format, outbox retry semantics, the
deliberate "LoRa is operator-only" decision).

## Honest disclosure (carried forward from v4)

- 120 RAG chunks are **AI-generated reference material with citation
  tags**, not PDF-extracted. See `docs/RAG_INVENTORY.md`.
- 26B-A4B Q4_K_M needs ≥16 GB VRAM; base PC 5060 8 GB runs E4B
  locally and reaches 26B via Colab L4 (Starlink-class uplink), with
  automatic fallback to local E4B when the Colab tunnel is down.
- Demo videos use real hardware in airplane mode. No mock outputs are
  passed off as live inference.
