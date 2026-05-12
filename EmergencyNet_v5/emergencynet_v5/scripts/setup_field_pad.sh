#!/data/data/com.termux/files/usr/bin/bash
# setup_field_pad.sh - 在 OnePlus Pad 上跑這個腳本(從 Termux 內)
# 一鍵裝好 llama.cpp + Gemma 4 E4B + EmergencyNet 依賴
#
# 用法(在 Termux 內):
#   bash setup_field_pad.sh
#
# 前提:
#   - Termux 從 F-Droid 安裝(NOT Play Store)
#   - 已跑過 termux-setup-storage + pkg update && pkg upgrade
#   - 至少有 5 GB 可用空間

set -e

echo "============================================"
echo " EmergencyNet Field-tier setup (OnePlus Pad)"
echo "============================================"
echo

# 1. 套件
echo "[1/6] 裝必要套件..."
pkg install -y git cmake clang make python python-pip openssl libgmp libmpfr wget curl
pip install --upgrade pip
pip install huggingface_hub hf_transfer

# 2. llama.cpp
echo "[2/6] 編譯 llama.cpp(這步約 15-25 分鐘)..."
if [ ! -d "$HOME/llama.cpp" ]; then
    cd "$HOME"
    git clone --depth 1 https://github.com/ggerganov/llama.cpp
fi

cd "$HOME/llama.cpp"
mkdir -p build && cd build

if [ ! -f bin/llama-server ]; then
    cmake .. -DGGML_OPENMP=OFF -DGGML_NATIVE=ON -DLLAMA_CURL=OFF
    cmake --build . --config Release -j 4
fi

./bin/llama-server --version
echo "✅ llama.cpp 編譯完成"

# 3. Gemma 4 E4B 模型
echo "[3/6] 下載 Gemma 4 E4B Q4_K_M GGUF(約 3 GB)..."
mkdir -p "$HOME/models"
cd "$HOME/models"

if [ ! -f gemma-4-e4b-it-Q4_K_M.gguf ]; then
    export HF_HUB_ENABLE_HF_TRANSFER=1
    huggingface-cli download unsloth/gemma-4-e4b-it-GGUF \
        gemma-4-e4b-it-Q4_K_M.gguf \
        --local-dir .
fi

ls -lh gemma-4-e4b-it-Q4_K_M.gguf
echo "✅ Gemma 4 E4B 下載完成"

# 4. Python 依賴
echo "[4/6] 裝 EmergencyNet Python 依賴..."
pip install --upgrade aiofiles markupsafe
pip install gradio meshtastic requests
# chromadb 在 Termux 可能 C extension 編譯問題,單獨試
pip install chromadb --no-deps 2>/dev/null || echo "⚠️  chromadb 跳過(field tier 不一定需要)"
pip install sentence-transformers 2>/dev/null || echo "⚠️  sentence-transformers 跳過"

# 5. 設環境變數
echo "[5/6] 設環境變數..."
BASHRC="$HOME/.bashrc"
grep -q "FIELD_AI_URL" "$BASHRC" 2>/dev/null || {
    cat >> "$BASHRC" << 'EOF'

# EmergencyNet field tier env
export FIELD_AI_URL="http://127.0.0.1:8080/v1/chat/completions"
export FIELD_AI_MODEL="gemma-4-e4b"
EOF
}

source "$BASHRC" 2>/dev/null || true

# 6. 驗證
echo "[6/6] 驗證..."
echo "  - llama-server binary:   $HOME/llama.cpp/build/bin/llama-server"
echo "  - model:                 $HOME/models/gemma-4-e4b-it-Q4_K_M.gguf"
echo "  - FIELD_AI_URL:          $FIELD_AI_URL"

echo
echo "============================================"
echo " ✅ Field-tier 環境就緒"
echo "============================================"
echo
echo "下一步:"
echo
echo "  Terminal A — 啟動 llama-server:"
echo "    cd ~/llama.cpp/build/bin"
echo "    ./llama-server -m ~/models/gemma-4-e4b-it-Q4_K_M.gguf -c 4096 \\"
echo "        --host 127.0.0.1 --port 8080 -t 4"
echo
echo "  Terminal B — 跑 token rate benchmark:"
echo "    cd ~/llama.cpp/build/bin"
echo "    ./llama-bench -m ~/models/gemma-4-e4b-it-Q4_K_M.gguf -p 0 -n 64 -t 4"
echo
echo "  把 EmergencyNet 程式碼倒進 ~/emergencynet 後:"
echo "    cd ~/emergencynet"
echo "    python -m emergencynet.gradio_app"
echo "    # 瀏覽器打開 http://127.0.0.1:7860"
echo
