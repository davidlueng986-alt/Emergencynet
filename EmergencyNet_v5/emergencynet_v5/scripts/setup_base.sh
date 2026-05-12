#!/usr/bin/env bash
# Base-station setup — Ubuntu / WSL2 / macOS with Ollama
set -euo pipefail

echo "==> Installing Ollama (skip if already installed)"
if ! command -v ollama >/dev/null; then
  curl -fsSL https://ollama.com/install.sh | sh
fi

echo "==> Pulling base model gemma4:26b (~14-16 GB; 26B MoE / 4B active)"
ollama pull gemma4:26b

echo "==> Installing Python dependencies"
python3 -m pip install --upgrade pip
python3 -m pip install \
    gradio>=4.36 \
    chromadb>=0.5 \
    sentence-transformers \
    shapely>=2.0 \
    pypdf \
    meshtastic pyserial pytest

echo "==> Building the RAG database (assumes data/json_cleaned/*.json)"
if [ -d "data/json_cleaned" ]; then
  python3 scripts/build_rag_db.py --src data/json_cleaned
else
  echo "[i] data/json_cleaned not present yet. Run the ChatGPT prompts first."
fi

cat <<'NOTE'

Base-station ready. Start the dashboard:

  python3 -m emergencynet.base_dashboard

Then open http://localhost:7861 in your browser.

NOTE
