# EmergencyNet Deployment Guide

3 × Heltec V4 LoRa + OnePlus Pad + RTX 5060 8 GB base PC + (optional)
Colab L4 GPU. This guide covers the **technical** setup; demo-storyline
choices are deliberately left out.

Region defaults in this guide assume **Asia-Pacific 923-925 MHz (AS923)**
because that matches Hong Kong (HKCA 1078 Issue 2, 2026-03 onward).
Region tables for other markets at the end.

---

## ⚖️ Regulatory note (read before powering on hardware)

- **Asia-Pacific (HK / TW / SG / VN / MY / TH / ID / PH / JP-EXT):**
  Use **923-925 MHz** sub-band. Heltec V4 **915 MHz variant** is
  legal and antenna-matched.
- **North America:** Use **902-928 MHz** ISM band. Same hardware
  variant works; set Meshtastic `region` to `US`.
- **Europe / UK:** Use **868 MHz** sub-band. You need the **868 MHz
  Heltec V4 variant** — *not* the 915 — antenna physically differs.
- **Australia / NZ:** Use **915-928 MHz**. Same as US hardware.

⚠️ **Hard rules:**
1. **Buy the right variant.** The boards look identical; only the
   antenna and pre-flashed band differ. Don't swap antennas across
   bands — power amplifier will burn.
2. **Antenna goes on BEFORE power-on.** Powering up without an antenna
   damages the SX1262 PA. Permanent.
3. **Set region BEFORE first range test.** Default firmware sometimes
   ships with unset region → it won't transmit at all.

---

## Hardware shopping list

| Item | Count | Purpose |
|---|---|---|
| Heltec WiFi LoRa 32 V4 (correct band variant) | 3 | Field × 1, Relay × 1, Base × 1 |
| 915 MHz LoRa antenna with SMA-female | 3 | Required before power-on |
| USB-C power / power bank | 3 | At least 5 V 600 mA |
| OnePlus Pad (8 GB or 12 GB) | 1 | Field tier: Gradio + Termux + llama.cpp |
| USB-C OTG cable (or skip — Bluetooth works too) | 1 | Pad → Heltec |
| Base PC (Linux / Windows / macOS) | 1 | Base tier: gateway + dashboard + Ollama |
| Android phone (for Meshtastic Android app first-setup) | 1 | Optional — Pad itself can do this |
| L76K GNSS module (SH1.25 8-pin) | 0–3 | Optional: per-Heltec onboard GPS |
| Solar panel + 18650 battery | 0–1 | Optional: outdoor relay node |

---

## Stage 1 — Flash 3 × Heltec V4

### 1.1 Connect antenna *first*

For every board: screw the antenna onto the SMA connector. Do this
before plugging in USB. Skipping this step damages the PA permanently.

### 1.2 Web-flash Meshtastic firmware

Use **Chrome or Edge** (Firefox / Safari lack the Web Serial API).

1. Open <https://flasher.meshtastic.org/>
2. Connect via USB-C
3. Device menu → **Heltec V4** (if missing, **Heltec V3** is close enough — V4 firmware is V3-compatible)
4. Firmware version → **latest stable** (≥ 2.7.13 for full V4 support)
5. First flash → **Full Erase** (wipe stale settings)
6. Click **Flash**
7. Board OLED shows "Meshtastic" when done
8. Repeat for all 3 boards

### 1.3 Name the three boards

CLI (faster) or Android app. CLI:

```bash
pip install meshtastic

# Per board (Linux): /dev/ttyUSB0, USB1, USB2
# Per board (Windows): COM3 / COM4 / COM5
# Per board (macOS): /dev/cu.usbserial-*

meshtastic --port /dev/ttyUSB0 --set-owner "EN-FIELD-01" --set-owner-short "F01"
meshtastic --port /dev/ttyUSB1 --set-owner "EN-RELAY-01" --set-owner-short "R01"
meshtastic --port /dev/ttyUSB2 --set-owner "EN-BASE-01"  --set-owner-short "B01"
```

### 1.4 Set region

```bash
# Asia-Pacific 923-925 MHz (HK / TW / SG / VN / MY / TH / ID / PH):
meshtastic --port /dev/ttyUSB0 --set lora.region HK     # if firmware supports
# OR fallback (same frequency, also legal):
meshtastic --port /dev/ttyUSB0 --set lora.region TW

# North America:
meshtastic --port /dev/ttyUSB0 --set lora.region US

# Europe / UK:
meshtastic --port /dev/ttyUSB0 --set lora.region EU_868
```

Board reboots automatically.

### 1.5 Set modem preset (all three the same)

```bash
meshtastic --port /dev/ttyUSB0 --set lora.modem_preset LONG_FAST
# LONG_FAST = balance distance vs speed. Use LONG_SLOW for max distance
# (slower; better for stationary relay deployments).
```

### 1.6 Verify mutual visibility

```bash
# Power all three, USB-connect each in turn:
meshtastic --port /dev/ttyUSB0 --info
# Look for "Nodes in mesh:" — should list the other two by short_name.
```

OLED on each board should show "2 nodes" once they discover each other.

### 1.7 (Optional) Wire GNSS module

V4 has an SH1.25 8-pin GNSS port. Attach L76K, then:

```bash
meshtastic --port /dev/ttyUSB0 --set position.gps_enabled true
meshtastic --port /dev/ttyUSB0 --set position.position_broadcast_secs 60
```

Without an L76K module, you can still broadcast GPS by pairing a phone
to the Heltec via Meshtastic Android app — the app injects phone GPS
into the radio.

---

## Stage 2 — OnePlus Pad: Termux + llama.cpp + Gemma 4 E4B

### 2.1 Install Termux (from F-Droid only)

⚠️ **Do not** install from Google Play. The Play Store Termux build
has been unmaintained since 2020.

1. Pad browser → <https://f-droid.org/en/packages/com.termux/>
2. Download APK, install (allow "unknown sources")
3. First launch:
   ```bash
   pkg update && pkg upgrade
   termux-setup-storage   # grants storage permission
   ```

### 2.2 Build deps + Python

```bash
pkg install -y git cmake clang make python python-pip openssl libgmp libmpfr
pip install --upgrade pip
```

### 2.3 Build llama.cpp

```bash
cd ~
git clone --depth 1 https://github.com/ggerganov/llama.cpp
cd llama.cpp
mkdir build && cd build
cmake .. -DGGML_OPENMP=OFF -DGGML_NATIVE=ON
cmake --build . --config Release -j 4
./bin/llama-server --version    # verify
```

### 2.4 Download Gemma 4 E4B GGUF

For 8 GB Pad: use **Q4_K_M** or **Q4_K_S**. For 12 GB Pad: **Q5_K_M**
is feasible.

```bash
mkdir -p ~/models && cd ~/models
pip install huggingface_hub

# Unsloth quants are ~30% faster on mobile; pick those if available:
huggingface-cli download unsloth/gemma-4-e4b-it-GGUF \
  gemma-4-e4b-it-Q4_K_M.gguf --local-dir .
# OR official:
huggingface-cli download ggml-org/gemma-4-e4b-it-GGUF \
  gemma-4-e4b-it-Q4_K_M.gguf --local-dir .
```

Sizes: Q4_K_M ~ 3.0 GB; Q4_K_S ~ 2.7 GB; Q5_K_M ~ 3.7 GB.

### 2.5 Run llama-server

```bash
cd ~/llama.cpp/build/bin
./llama-server \
  -m ~/models/gemma-4-e4b-it-Q4_K_M.gguf \
  -c 4096 \
  --host 127.0.0.1 \
  --port 8080 \
  -t 4 \
  --mlock     # skip --mlock on 8 GB Pad if RAM gets tight
```

Other Termux session — verify:

```bash
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"gemma-4-e4b","messages":[{"role":"user","content":"hi"}],"max_tokens":20}'
```

### 2.6 Benchmark token rate

```bash
./llama-bench -m ~/models/gemma-4-e4b-it-Q4_K_M.gguf -p 0 -n 64
```

Targets:
- 8 GB Pad: 5–9 tok/s (acceptable)
- 12 GB Pad: 8–15 tok/s (good)
- < 5 tok/s: drop to Q4_K_S, disable `--mlock`, or kill background apps

### 2.7 Run EmergencyNet on the Pad

```bash
cd ~
git clone <your-repo> emergencynet
cd emergencynet
pip install -r requirements.txt
# Termux quirk: bump aiofiles + markupsafe first if Gradio errors out
pip install --upgrade aiofiles markupsafe
python -m emergencynet.gradio_app
# Pad browser → http://127.0.0.1:7860
```

---

## Stage 3 — Pad ↔ Heltec (field-tier wiring)

### Option A — Bluetooth (recommended for field use)

1. Pad: install **Meshtastic Android app** from Play Store
2. App → ⊕ → Bluetooth → find `EN-FIELD-01` (your Heltec)
3. Pairing code: read off the Heltec OLED
4. Settings → Mesh → **TCP server** → enable, port `4403`

`lora_bridge.py` defaults to `127.0.0.1:4403`, so the Pad's Gradio app
and the Pad's Meshtastic app auto-connect.

### Option B — USB OTG (more stable but fiddly)

1. USB-C-to-USB-C cable (Pad side must support OTG / host mode)
2. Termux:
   ```bash
   pkg install termux-api
   termux-usb -l     # list USB devices
   termux-usb -e bash /dev/bus/usb/001/002   # path varies
   ```
3. Configure `lora_bridge.py` to serial mode:
   ```python
   bridge = MeshtasticBridge(transport="serial", device="/dev/ttyACM0")
   ```

OnePlus Pad USB host mode is occasionally flaky; Bluetooth is more reliable.

---

## Stage 4 — Base PC: Ollama + base dashboard + Heltec gateway

### 4.1 Ollama install + model pull

```bash
# Linux / macOS:
curl -fsSL https://ollama.ai/install.sh | sh
ollama serve &

# Always pull E4B (local fallback):
ollama pull gemma4:e4b

# 26B-A4B requires ≥16 GB VRAM — 5060 8 GB cannot run it cleanly.
# Use Colab L4 path instead (Stage 5 below).
# If you do have 16 GB+ VRAM:
ollama pull gemma4:26b-a4b
```

### 4.2 Connect Heltec base-station gateway

USB-C the **EN-BASE-01** Heltec into the base PC:

```bash
meshtastic --port /dev/ttyUSB0 --info
# Should see the field + relay nodes already.
```

### 4.3 Run the base dashboard

```bash
cd emergencynet

# Default — local Ollama only (E4B):
python -m emergencynet.base_dashboard
# → http://127.0.0.1:7861

# OR — Colab L4 tunnel for 26B-A4B (see Stage 5):
export BASE_AI_URL=https://<your-ngrok-or-tunnel>.ngrok.io/v1/chat/completions
export BASE_AI_MODEL=gemma4:26b-a4b-it-q4_K_M
python -m emergencynet.base_dashboard
```

The dashboard auto-detects fallback: if `BASE_AI_URL` is unreachable,
advisor calls drop to local E4B.

---

## Stage 5 — (Optional) Colab L4 for 26B-A4B

Required if your base PC has < 16 GB VRAM.

1. Open `scripts/colab_base_setup.py` as a Colab notebook
2. Runtime → Change runtime type → **L4 GPU**
3. Run all cells. Will install Ollama, pull `gemma4:26b-a4b`, start
   `ollama serve`, and start an ngrok / Cloudflare tunnel.
4. Copy the tunnel URL from the last cell output.
5. On base PC:
   ```bash
   export BASE_AI_URL=https://<that-url>/v1/chat/completions
   export BASE_AI_MODEL=gemma4:26b-a4b-it-q4_K_M
   python -m emergencynet.base_dashboard
   ```

If Colab session times out, base advisor automatically falls back to
local E4B with a log warning.

---

## Stage 6 — Range test (before relying on it)

1. Field tier: Pad + Heltec in a backpack
2. Base tier: Heltec USB-connected to base PC, dashboard open
3. Pad UI: enter a synthetic patient → "Send to base"
4. Base dashboard: should see the patient within a few seconds
5. Walk away: 100 m / 200 m / 500 m / 1 km checkpoints
6. RSSI / SNR visible on the base dashboard packet meta
   - RSSI > –120 dBm typically usable
   - SNR > –7 typically usable

**Urban environments (concrete + glass) usually achieve 200–500 m.**
Open / elevated paths can hit 1–3 km.

Drop the **EN-RELAY-01** Heltec in between to double range via mesh
hop (no software change required — Meshtastic routes automatically).

---

## Stage 7 — Civilian-app intake exposure

Pick one:

### Option A — Use Gradio's built-in API (zero extra deps)

The base_dashboard's "Civilian intake" tab exposes a hidden API
endpoint at `api_name="civilian_distress"`. Civilian app POSTs to:

```
https://<your-base-host>:7861/gradio_api/call/civilian_distress
```

### Option B — Dedicated Flask port

Add at top of `base_dashboard.py`:

```python
from flask import Flask
from threading import Thread
from .civilian_intake import make_flask_blueprint

flask_app = Flask("civilian_intake")
flask_app.register_blueprint(make_flask_blueprint(state.civilian_intake))

Thread(
    target=lambda: flask_app.run(host="0.0.0.0", port=7862),
    daemon=True,
).start()
```

Civilian app POSTs to `https://<your-base-host>:7862/civilian/distress`.

**Production** wants HMAC signing + cert pinning — out of POC scope.

### Test it manually

```bash
curl -X POST https://<base-host>:7862/civilian/distress \
  -H "Content-Type: application/json" \
  -d '{
    "lat": 22.3193,
    "lon": 114.1694,
    "summary_en": "person collapsed at street corner",
    "raw_text": "<original-language>",
    "language": "yue",
    "severity_hint": "critical",
    "incident_id": "manual-test-001",
    "queued_offline": false
  }'
```

Base dashboard's **Map** tab refresh → red pin should appear.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `meshtastic --info` can't find device | USB cable is power-only (no data lines) → swap cable; or Windows missing CP210x / CH340 driver |
| Pad llama-server OOM on model load | Smaller quant (Q4_K_S or IQ3_XS), drop `--mlock`, kill other Termux processes |
| Gradio: `Address already in use` | `pkill -f gradio`, or change port: `GRADIO_SERVER_PORT=7862 python -m ...` |
| BT pairing can't find Heltec | Long-press PRG button on Heltec for 5 s → pairing mode; or power-cycle |
| Three Heltecs can't see each other | Different region settings / different modem_preset / too far apart |
| LoRa receives but decoder rejects packet | `MALFORMED_PACKET` alert is fine — XOR checksum design rejects corruption rather than crashing |
| OLED blank | Firmware bug / PSRAM issue — power-cycle once |
| Colab tunnel intermittent | Expected; base auto-falls-back to local E4B. Don't promise 24/7 in demo. |

---

## Region reference

| Region | Meshtastic value | Heltec variant | Frequency |
|---|---|---|---|
| Hong Kong, Taiwan, Singapore, Vietnam, Malaysia, Thailand, Indonesia, Philippines | `HK` or `TW` | 915 MHz | 923–925 MHz |
| Japan | `JP` | 915 MHz | 920–923 MHz |
| United States, Canada, Mexico | `US` | 915 MHz | 902–928 MHz |
| Australia, New Zealand | `ANZ` | 915 MHz | 915–928 MHz |
| Europe, UK | `EU_868` | **868 MHz** | 868 MHz |
| India | `IN` | 865 MHz | 865–867 MHz |
| China | `CN` | 470 MHz | 470 MHz (different hardware) |

Always check the latest regulatory situation locally before deploying.
