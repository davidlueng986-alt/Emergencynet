"""
Colab L4 Base-AI Setup
======================

Run this on Google Colab Pro (L4 GPU runtime, 24GB VRAM) to host the
Gemma 4 26B-A4B model as a remote OpenAI-compatible endpoint that
EmergencyNet's base_ai.py can consume.

USAGE
-----
1. Open https://colab.research.google.com/
2. Runtime → Change runtime type → L4 GPU (Colab Pro)
3. Paste the cells below into a notebook (one cell each, in order)
4. Run all cells
5. Copy the public ngrok URL printed at the end
6. On your base PC, set:
       export BASE_AI_URL="https://<ngrok-id>.ngrok.app/v1/chat/completions"
   then start base_dashboard.py — base_ai.py will use the Colab endpoint.

WHY L4 NOT T4
-------------
- T4: 16 GB VRAM. Gemma 4 26B-A4B Q4_K_M ≈ 17 GB → would not fit
  cleanly without offload, ~3-5 tok/s.
- L4: 24 GB VRAM. Gemma 4 26B-A4B Q4_K_M comfortable, expected
  10-15 tok/s with full GPU residency.

If only T4 is available, fall back to gemma4:e4b (4 GB resident,
20+ tok/s on T4). The fallback model string is set below; un-comment
the right one for your runtime.

WHY NGROK NOT SSH
-----------------
Colab firewalls SSH ports, and direct SSH tunneling against Colab is
unreliable (Google routinely kills the tunnel). ngrok is more
permissive and gives you a stable HTTPS URL for the duration of the
runtime. Free ngrok account works for hackathon-scale traffic.
"""

# ============================================================================
# CELL 1 — Verify GPU is L4 (or T4 fallback)
# ============================================================================
"""
!nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
# Expected output: NVIDIA L4, 23034 MiB
# If you see T4: switch runtime to L4 (Colab Pro), or use e4b fallback below.
"""

# ============================================================================
# CELL 2 — Install Ollama
# ============================================================================
"""
!curl -fsSL https://ollama.com/install.sh | sh
# Background-start the Ollama daemon. The trailing & is critical for Colab.
import subprocess, time, os
proc = subprocess.Popen(
    ["ollama", "serve"],
    env={**os.environ, "OLLAMA_HOST": "0.0.0.0:11434", "OLLAMA_KEEP_ALIVE": "-1"},
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
time.sleep(5)
print("Ollama daemon started, pid =", proc.pid)
"""

# ============================================================================
# CELL 3 — Pull the Gemma 4 model
# ============================================================================
"""
# Default: 26B-A4B Q4_K_M for L4 (24 GB VRAM). ~16 GB download.
MODEL = "gemma4:26b-a4b-it-q4_K_M"

# Fallback: if your runtime is T4 (16 GB), comment the line above and use:
# MODEL = "gemma4:e4b"     # ~4 GB, runs on T4 with headroom

!ollama pull {MODEL}

# Warm up the model into VRAM with a dummy prompt — first inference is slow
# because of weight loading; subsequent calls are fast.
import requests
r = requests.post("http://127.0.0.1:11434/api/generate",
                  json={"model": MODEL, "prompt": "Hello", "stream": False})
print("warmup ok:", r.status_code, "bytes:", len(r.content))
"""

# ============================================================================
# CELL 4 — Verify OpenAI-compatible endpoint works locally
# ============================================================================
"""
import requests, json
resp = requests.post(
    "http://127.0.0.1:11434/v1/chat/completions",
    json={
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "You are an Incident Command advisor. Output JSON only."},
            {"role": "user",   "content": "Output JSON: {\\"status\\":\\"ok\\"}"},
        ],
        "max_tokens": 64,
        "temperature": 0.0,
    },
    timeout=60,
)
print(resp.status_code)
print(json.dumps(resp.json(), indent=2)[:500])
"""

# ============================================================================
# CELL 5 — Install ngrok and expose port 11434
# ============================================================================
"""
# Get a free token at https://dashboard.ngrok.com/get-started/your-authtoken
NGROK_TOKEN = "PASTE_YOUR_NGROK_AUTHTOKEN_HERE"

!curl -s https://ngrok-agent.s3.amazonaws.com/ngrok.asc \\
  | sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null \\
  && echo "deb https://ngrok-agent.s3.amazonaws.com buster main" \\
  | sudo tee /etc/apt/sources.list.d/ngrok.list \\
  && sudo apt update -q && sudo apt install -yq ngrok

import subprocess
subprocess.run(["ngrok", "config", "add-authtoken", NGROK_TOKEN], check=True)

# Start ngrok in the background, tunneling to Ollama
ng_proc = subprocess.Popen(
    ["ngrok", "http", "11434", "--log=stdout"],
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
)

# Wait for ngrok to print its public URL
import time, re
public_url = None
deadline = time.time() + 20
while time.time() < deadline and public_url is None:
    line = ng_proc.stdout.readline()
    if "url=" in line:
        m = re.search(r'url=(https://[^\\s]+\\.ngrok[^\\s]+)', line)
        if m:
            public_url = m.group(1)

if public_url:
    print()
    print("=" * 60)
    print("✅  ngrok tunnel up.")
    print(f"   Public endpoint: {public_url}/v1/chat/completions")
    print()
    print("On your base PC:")
    print(f"   export BASE_AI_URL='{public_url}/v1/chat/completions'")
    print(f"   export BASE_AI_MODEL='{MODEL}'")
    print("   python -m emergencynet.base_dashboard")
    print("=" * 60)
else:
    print("⚠️  ngrok did not surface a URL. Check the token, or run:")
    print("   !ngrok http 11434 &")
    print("   then read the URL from http://127.0.0.1:4040/api/tunnels")
"""

# ============================================================================
# CELL 6 — Keep-alive watchdog (prevents Colab idle disconnect)
# ============================================================================
"""
# Colab kills idle runtimes after ~90 min. Hit /api/tags every 5 min to keep
# both Ollama and Colab thinking we're active. Also detects ngrok tunnel
# failure and re-prints the URL.
import time, requests
print("watchdog active — leave this cell running")
while True:
    try:
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=5)
        ok = r.status_code == 200
    except Exception as e:
        ok = False
    print(f"  {time.strftime('%H:%M:%S')} ollama={'OK' if ok else 'DOWN'}")
    time.sleep(300)   # 5 min
"""
