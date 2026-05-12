#!/usr/bin/env bash
# setup_base_pc.sh - 在 Base PC 跑這個腳本(Linux 或 macOS)
# 一鍵裝好 Python venv + 依賴 + Ollama + 拉 Gemma 4 E4B
#
# 用法(在 EmergencyNet repo 根目錄):
#   bash scripts/setup_base_pc.sh
#
# 前提:
#   - Linux (Debian/Ubuntu) 或 macOS
#   - Python 3.10+ 已裝
#   - sudo 權限(裝 Ollama 需要)
#   - 約 5 GB 磁碟空間(主要給 Ollama + E4B 模型)

set -e

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

echo "============================================"
echo " EmergencyNet Base PC setup"
echo " Repo: $REPO_ROOT"
echo "============================================"
echo

# 1. Python 版本檢查
echo "[1/7] 檢查 Python..."
PYVER=$(python3 --version 2>&1 | awk '{print $2}')
echo "  Python: $PYVER"
PYMAJOR=$(echo "$PYVER" | cut -d. -f1)
PYMINOR=$(echo "$PYVER" | cut -d. -f2)
if [ "$PYMAJOR" -lt 3 ] || ( [ "$PYMAJOR" -eq 3 ] && [ "$PYMINOR" -lt 10 ] ); then
    echo "❌ 需要 Python 3.10+,你的是 $PYVER"
    exit 1
fi

# 2. 虛擬環境
echo "[2/7] 建虛擬環境 .venv..."
if [ ! -d .venv ]; then
    python3 -m venv .venv
fi
source .venv/bin/activate
pip install --upgrade pip

# 3. Python 依賴
echo "[3/7] 裝 Python 依賴..."
if [ -f requirements.txt ]; then
    pip install -r requirements.txt
fi
# 額外:跑全部測試 + 地圖渲染要這兩個
pip install shapely folium

# 4. 跑測試
echo "[4/7] 跑測試..."
python scripts/run_tests.py | tee /tmp/en_test_output.txt
TEST_RESULT=$(grep -E "^Tests:" /tmp/en_test_output.txt || echo "")
echo "  $TEST_RESULT"
if ! echo "$TEST_RESULT" | grep -qE "(186 passed|192 passed)"; then
    echo "⚠️  測試結果不是預期 186/192,繼續但要回頭檢查"
fi

# 5. Ollama
echo "[5/7] 裝 Ollama..."
if ! command -v ollama &> /dev/null; then
    case "$OSTYPE" in
        linux-gnu*|linux*)
            curl -fsSL https://ollama.ai/install.sh | sh
            ;;
        darwin*)
            echo "  macOS 偵測到 — 請手動從 https://ollama.ai/download 下載 .app"
            echo "  下載完跑一次後再執行這個腳本"
            exit 1
            ;;
        *)
            echo "❌ 不支援的 OS: $OSTYPE,請手動裝 Ollama"
            exit 1
            ;;
    esac
fi
echo "  Ollama version: $(ollama --version)"

# 啟動 Ollama daemon(如果還沒)
if ! pgrep -f "ollama serve" > /dev/null; then
    echo "  啟動 ollama serve(背景)..."
    nohup ollama serve > /tmp/ollama.log 2>&1 &
    sleep 3
fi

# 6. Pull Gemma 4 E4B
echo "[6/7] Pull Gemma 4 E4B(這步約 3-4 GB)..."
ollama pull gemma4:e4b
ollama list

# 7. 設環境變數
echo "[7/7] 設環境變數..."
case "$OSTYPE" in
    linux-gnu*|linux*)
        BASHRC="$HOME/.bashrc"
        ;;
    darwin*)
        BASHRC="$HOME/.zshrc"
        ;;
esac

grep -q "BASE_AI_URL" "$BASHRC" 2>/dev/null || {
    cat >> "$BASHRC" << 'EOF'

# EmergencyNet base tier env
export BASE_AI_URL="http://127.0.0.1:11434/v1/chat/completions"
export BASE_AI_MODEL="gemma4:e4b"
EOF
    echo "  寫入 $BASHRC"
}

# 立即 source(這個 shell 用)
export BASE_AI_URL="http://127.0.0.1:11434/v1/chat/completions"
export BASE_AI_MODEL="gemma4:e4b"

echo
echo "============================================"
echo " ✅ Base PC 環境就緒"
echo "============================================"
echo
echo "下一步:"
echo
echo "  1. 接 EN-BASE-01 Heltec 到 USB,驗證 mesh:"
echo "     meshtastic --port /dev/ttyUSB0 --info"
echo
echo "  2. 啟動 base dashboard:"
echo "     source .venv/bin/activate"
echo "     python -m emergencynet.base_dashboard"
echo
echo "  3. 瀏覽器打開 http://127.0.0.1:7861"
echo
echo "  (可選)上 Colab L4 跑 26B-A4B,然後改 env var:"
echo "     export BASE_AI_URL='https://<your-tunnel-url>/v1/chat/completions'"
echo "     export BASE_AI_MODEL='gemma4:26b-a4b'"
echo "     重啟 base_dashboard"
echo
