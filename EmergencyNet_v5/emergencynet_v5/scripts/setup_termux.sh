#!/data/data/com.termux/files/usr/bin/env bash
# Termux setup — OnePlus Pad field device
# Run inside Termux (not proot) first; this installs proot-distro Ubuntu.
set -euo pipefail

echo "==> Updating Termux base packages"
pkg update -y && pkg upgrade -y
pkg install -y git curl wget proot-distro python clang cmake make

echo "==> Installing Ubuntu via proot-distro"
proot-distro install ubuntu || echo "[i] Ubuntu already installed"

cat <<'NOTE'

==============================================================================
Termux base install complete.

Next steps (inside proot Ubuntu):

  proot-distro login ubuntu
  apt-get update && apt-get install -y git build-essential cmake python3-pip libomp-dev
  cd /root
  git clone https://github.com/ggml-org/llama.cpp
  cd llama.cpp && cmake -B build && cmake --build build -j$(nproc)
  pip3 install gradio shapely meshtastic pyserial

  # Download Gemma 4 E4B GGUF (~3GB) — Effective 4B params, mobile-class
  # See https://huggingface.co/google/gemma-4-E4B for the official weights;
  # community GGUF quants (q4_k_m / q4_0) are typically posted within hours.
  mkdir -p /root/models
  wget -O /root/models/gemma-4-e4b-it-q4.gguf \
    https://huggingface.co/google/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-e4b-it-q4_k_m.gguf

  # Start llama.cpp server (background)
  /root/llama.cpp/build/bin/llama-server \
      -m /root/models/gemma-4-e4b-it-q4.gguf \
      --host 0.0.0.0 --port 8080 --ctx-size 4096 \
      > /tmp/llama.log 2>&1 &

  # Run the EmergencyNet UI (assuming you cloned the repo into /root/EmergencyNet)
  cd /root/EmergencyNet
  python3 -m emergencynet.gradio_app

==============================================================================
NOTE
