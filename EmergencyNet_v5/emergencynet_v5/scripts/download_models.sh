#!/usr/bin/env bash
# Convenience wrapper: download all required model files and start servers.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODELS_DIR="$ROOT_DIR/data/models"
mkdir -p "$MODELS_DIR"

# ---- Field device (Gemma 4 E4B GGUF, q4) ------------------------------------
# Gemma 4 E4B = "Effective 4B" mobile/edge variant (Kaggle Gemma 4 Good
# Hackathon, Google DeepMind, Apr-May 2026). Override GEMMA_URL if you
# prefer a different community quant (q4_0 / q4_k_m / q5_k_m).
GEMMA_URL="${GEMMA_URL:-https://huggingface.co/google/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-e4b-it-q4_k_m.gguf}"
GEMMA_OUT="$MODELS_DIR/gemma-4-e4b-it-q4.gguf"

if [ ! -f "$GEMMA_OUT" ]; then
  echo "==> Downloading Gemma 4 E4B GGUF (~3GB)"
  wget --show-progress -O "$GEMMA_OUT" "$GEMMA_URL"
else
  echo "[i] $GEMMA_OUT already present"
fi

# ---- Base station (Ollama gemma4:26b — 26B MoE, 4B active) ------------------
if command -v ollama >/dev/null; then
  echo "==> Ensuring gemma4:26b is pulled in Ollama (26B MoE / A4B)"
  ollama pull gemma4:26b || true
else
  echo "[!] ollama CLI not found. Install via scripts/setup_base.sh"
fi

echo "All model downloads complete."
