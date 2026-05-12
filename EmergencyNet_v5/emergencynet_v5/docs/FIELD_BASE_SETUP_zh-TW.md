# EmergencyNet 完整實機部署指南(繁體中文,零準備假設)

> 給 David 一份從**完全沒準備過任何東西**開始,一路把
> **OnePlus Pad 前線端**和 **Base PC 基地端**雙端都跑通的完整流程。
>
> 包含:3 台 Heltec V4 燒韌體、Termux + llama.cpp 編譯、Gemma 4 E4B 跑起來、
> 配對藍牙、第一次端到端 LoRa 傳輸、Colab L4 接 26B 模型、距離測試。

**預期完成時間:** 第一次跑大概 **3-5 小時**(扣掉下載等待)。
**前置條件:** 你已經有 3 台 Heltec V4 + 天線、OnePlus Pad、Base PC(Linux/Win/Mac)。

---

## 目錄

- [0. 開始前心理建設](#0-開始前心理建設)
- [1. 開箱檢查清單](#1-開箱檢查清單)
- [2. 3 台 Heltec V4 燒 Meshtastic 韌體](#2-3-台-heltec-v4-燒-meshtastic-韌體)
- [3. 3 台 Heltec 設定 region / 命名 / modem](#3-3-台-heltec-設定-region--命名--modem)
- [4. Base PC 環境建置](#4-base-pc-環境建置)
- [5. 安裝 Ollama + 拉 Gemma 4 E4B](#5-安裝-ollama--拉-gemma-4-e4b)
- [6. Base PC 接上 EN-BASE Heltec + 啟動 dashboard](#6-base-pc-接上-en-base-heltec--啟動-dashboard)
- [7. OnePlus Pad — 安裝 Termux](#7-oneplus-pad--安裝-termux)
- [8. Pad — 編譯 llama.cpp](#8-pad--編譯-llamacpp)
- [9. Pad — 下載 Gemma 4 E4B GGUF](#9-pad--下載-gemma-4-e4b-gguf)
- [10. Pad — 跑 llama-server + 量測 token rate](#10-pad--跑-llama-server--量測-token-rate)
- [11. Pad — 跑 EmergencyNet field UI](#11-pad--跑-emergencynet-field-ui)
- [12. Pad ↔ Heltec field 藍牙配對](#12-pad--heltec-field-藍牙配對)
- [13. 第一次端到端測試](#13-第一次端到端測試)
- [14. (可選)Colab L4 跑 26B-A4B](#14-可選colab-l4-跑-26b-a4b)
- [15. 距離測試 + RSSI 紀錄](#15-距離測試--rssi-紀錄)
- [16. 問題排除](#16-問題排除)

---

## 0. 開始前心理建設

**Heltec V4 三條鐵則(違反一條就毀板):**

1. **天線必須在通電前接好。**SMA 接頭要鎖緊。沒接天線通電 → 功放
   (PA)立即燒毀,**永久損壞**,沒救。
2. **天線頻段要跟板子變種匹配。**HK 用 915 MHz 變種 + 915 MHz 天線。
   EU 是 868 MHz 變種 + 868 MHz 天線。不要混。
3. **region 必須在第一次發射前設定。**預設 firmware 有時 region 未設,
   會完全不發射;有時預設不合法區段。每台板燒完後立刻設 region。

**OnePlus Pad 1 是 8 GB RAM**(不是 12 GB),所以選 Q4_K_M 量化的
Gemma 4 E4B(約 3.0 GB)。再大會 OOM。

**Base PC 的 RTX 5060 8 GB VRAM 跑不動 Gemma 4 26B-A4B**(需 16 GB+)。
基地端的 26B 部分要靠 Colab L4 跑,或者只跑 E4B fallback。

**「Demo 可不可以全部 mock?」不可以。**Hackathon 影片必須是真實
on-device 推論,評審看得出來。下面流程都是真實跑通的步驟。

---

## 1. 開箱檢查清單

打開包裹,確認你手上有:

- [ ] **3 台 Heltec WiFi LoRa 32 V4(915 MHz 變種)**
- [ ] **3 根 915 MHz LoRa 天線**(SMA-公頭或 SMA-母頭,看你的板)
- [ ] **3 條 USB-C 線**(必須是**充電 + 資料**雙用,不能只充電)
- [ ] **USB-C 充電器或行動電源 × 3**(5V/600mA+ 就夠)
- [ ] **OnePlus Pad**(8 GB,Android 14+)
- [ ] **Base PC**(Linux / Windows / macOS,Python 3.10+ 環境)
- [ ] **Android 智慧手機**(用來跑 Meshtastic Android app 配對)
- [ ] **無線路由器**(Pad 跟基地 PC 連同一網段做測試;後續上戰場時不需要)

**這時候還不要插電給 Heltec。** 先把天線鎖上去。

---

## 2. 3 台 Heltec V4 燒 Meshtastic 韌體

### 2.1 鎖天線(對每台板)

把 SMA 天線旋進 Heltec V4 板上的 SMA 接頭。**鎖緊**,不要只是
擺著。

### 2.2 用 Chrome / Edge 開 Web Flasher

⚠️ **Firefox / Safari 不行**,它們沒有 Web Serial API。

1. 開 Chrome 或 Edge
2. 連到 <https://flasher.meshtastic.org/>
3. 點 "Connect"
4. 用 USB-C 接第一台 Heltec(EN-FIELD-01)到電腦
5. 瀏覽器彈出 serial port 選擇 → 選 `USB Serial Device` 或
   `CP2102` 之類的

如果**找不到裝置**:
- 換條 USB 線(常見問題,你的線可能只能充電)
- Windows 沒裝 CP210x 驅動 → 上 Silicon Labs 官網下載
- Linux 把使用者加進 `dialout`:`sudo usermod -aG dialout $USER`
  然後登出再登入

### 2.3 選 firmware 版本

1. 介面右上角的下拉選單 → 選 **Heltec V4**(沒有 V4 就選 **Heltec V3**,V4 firmware 跟 V3 相容)
2. Firmware version → 選**最新穩定版**(≥ 2.7.13,V4 完整支援要這版起跳)
3. 第一次燒 → 勾選 **Full Erase**(清掉出廠殘留設定)
4. 按 **Flash**
5. 進度條跑完,板上 OLED 螢幕應該顯示 "Meshtastic" + 版本號

### 2.4 對 3 台重複

第 1 台燒完後拔 USB,接第 2 台,重複 2.2-2.3。**Full Erase 都要勾。**

3 台都燒完後,**先別斷電**,接下來設 region。

---

## 3. 3 台 Heltec 設定 region / 命名 / modem

### 3.1 在電腦上裝 meshtastic CLI

```bash
# 在電腦上(不在 Pad 上)
pip install meshtastic
```

驗證:

```bash
meshtastic --version
# 應該顯示版本號
```

### 3.2 連第 1 台(EN-FIELD-01),命名 + 設 region + modem

第 1 台 Heltec 仍接著 USB(電腦上看得到 serial port)。

**Linux / macOS:**

```bash
# 先確認 device path
ls /dev/tty* | grep -E "USB|usbserial"
# 通常是 /dev/ttyUSB0(Linux)或 /dev/cu.usbserial-XXXX(macOS)
```

**Windows:**

開「裝置管理員」→「連接埠 (COM 和 LPT)」→ 看 COM 號碼(例如 COM3)。

設第 1 台:

```bash
# Linux / macOS:
DEV=/dev/ttyUSB0

# Windows PowerShell:
# $DEV="COM3"

# 命名為 EN-FIELD-01
meshtastic --port $DEV --set-owner "EN-FIELD-01" --set-owner-short "F01"

# 設 region(HK 不行就用 TW,同頻段)
meshtastic --port $DEV --set lora.region HK
# 失敗的話:
# meshtastic --port $DEV --set lora.region TW

# 設 modem preset(三台必須一致)
meshtastic --port $DEV --set lora.modem_preset LONG_FAST

# 確認設定
meshtastic --port $DEV --info
```

板會自動重開機。OLED 應該顯示 "EN-FIELD-01" 或 "F01"。

### 3.3 連第 2 台(EN-RELAY-01)+ 第 3 台(EN-BASE-01)

拔第 1 台,接第 2 台,確認 device path:

```bash
# 第 2 台
DEV=/dev/ttyUSB0   # 通常 path 一樣
meshtastic --port $DEV --set-owner "EN-RELAY-01" --set-owner-short "R01"
meshtastic --port $DEV --set lora.region HK    # 或 TW
meshtastic --port $DEV --set lora.modem_preset LONG_FAST

# 第 3 台
DEV=/dev/ttyUSB0
meshtastic --port $DEV --set-owner "EN-BASE-01" --set-owner-short "B01"
meshtastic --port $DEV --set lora.region HK    # 或 TW
meshtastic --port $DEV --set lora.modem_preset LONG_FAST
```

### 3.4 驗證 3 台互相看得到

3 台都通電(USB 或行動電源)。等 30 秒讓 mesh 收斂。

連任一台,看 mesh 上有幾個 nodes:

```bash
DEV=/dev/ttyUSB0   # 接任何一台
meshtastic --port $DEV --info
```

`Nodes in mesh:` 那行應該列出另外兩台的 short name(F01 / R01 / B01)。

**或者看 OLED:** 應該顯示 "2 nodes" 在某個畫面(按 PRG 鈕循環畫面)。

**沒看到對方的話**(troubleshooting):

- 確認 3 台都用 `--info` 看到 region / modem_preset 完全一致
- 把 3 台擺近(同個房間 < 5 公尺),先排除距離問題
- 確認天線都鎖好(沒鎖緊接觸不良,RSSI 會超爛)
- 試 region=TW 而不是 HK(部分舊 firmware 版本對 HK 支援不全)

---

## 4. Base PC 環境建置

下面以 **Linux(Ubuntu / Debian)** 為主示範。Windows 用 WSL2 也 OK,macOS 步驟差不多。

### 4.1 確認 Python 3.10+

```bash
python3 --version
# 應該 ≥ 3.10
```

沒有的話:

```bash
# Ubuntu / Debian:
sudo apt update
sudo apt install -y python3 python3-pip python3-venv git build-essential

# macOS(用 brew):
brew install python@3.11 git
```

### 4.2 把 EmergencyNet 程式碼拉下來

```bash
cd ~
# 解壓 EmergencyNet_v5.zip 到家目錄
# 或 clone(如果你已 push 到 GitHub)
# git clone https://github.com/<your-account>/EmergencyNet.git
cd emergencynet_v5    # 或你解壓出來的目錄名
```

### 4.3 建虛擬環境 + 裝依賴

```bash
python3 -m venv .venv
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

# 額外:跑全部測試需要 shapely(geo_fence 模組)
pip install shapely

# 額外:Folium 地圖渲染(map_widget 模組)
pip install folium
```

### 4.4 跑測試確認環境 OK

```bash
python scripts/run_tests.py
# 預期:Tests: 192 passed(裝了 shapely 後)
# 或 186 passed(沒裝 shapely)
```

如果不是 186/192 → **先解決測試**,不要繼續往下。

---

## 5. 安裝 Ollama + 拉 Gemma 4 E4B

Base PC 用 Ollama 跑本地 Gemma 4 E4B 作為 fallback(衛星掉線時用)。

### 5.1 裝 Ollama

```bash
# Linux / macOS:
curl -fsSL https://ollama.ai/install.sh | sh

# Windows:
# 從 https://ollama.ai/download/windows 下載安裝程式
```

驗證:

```bash
ollama --version
```

### 5.2 啟動 Ollama daemon

```bash
# Linux:
ollama serve &
# 或用 systemd:sudo systemctl start ollama

# macOS:跑 Ollama.app 一次,daemon 就會跑了

# Windows:Ollama 安裝後就自己跑了
```

驗證:

```bash
curl http://127.0.0.1:11434/api/tags
# 應該回 {"models":[]} 或類似 JSON
```

### 5.3 Pull Gemma 4 E4B(local fallback)

```bash
ollama pull gemma4:e4b
# 等下載完,大約 3-4 GB
```

驗證:

```bash
ollama list
# 應該看到 gemma4:e4b
```

### 5.4 試跑一下

```bash
ollama run gemma4:e4b "What's the START triage algorithm?"
# 應該回個英文解釋。Ctrl+D 退出對話。
```

**5060 8 GB 不要 pull `gemma4:26b-a4b`**,跑不動。26B 走 Colab 路線(見第 14 節)。

---

## 6. Base PC 接上 EN-BASE Heltec + 啟動 dashboard

### 6.1 USB 接 EN-BASE-01 Heltec 到 Base PC

實體連接:Heltec(`EN-BASE-01`)→ USB-C 線 → Base PC。

### 6.2 驗證 PC 看得到 Heltec

```bash
meshtastic --port /dev/ttyUSB0 --info
# 應該看到 EN-BASE-01 + mesh 上的 EN-FIELD-01 / EN-RELAY-01
```

### 6.3 設環境變數(base AI fallback)

```bash
# 預設用 Ollama 本地 E4B:
export BASE_AI_URL="http://127.0.0.1:11434/v1/chat/completions"
export BASE_AI_MODEL="gemma4:e4b"

# 之後接 Colab 26B 時改成 tunnel URL(見第 14 節)
```

要每次都用,塞進 `~/.bashrc`(Linux)或 `~/.zshrc`(macOS):

```bash
echo 'export BASE_AI_URL="http://127.0.0.1:11434/v1/chat/completions"' >> ~/.bashrc
echo 'export BASE_AI_MODEL="gemma4:e4b"' >> ~/.bashrc
```

### 6.4 啟動 base dashboard

```bash
cd ~/emergencynet_v5
source .venv/bin/activate
python -m emergencynet.base_dashboard
```

正常啟動會看到:

```
Running on local URL:  http://127.0.0.1:7861
```

在 Base PC 的瀏覽器打開 <http://127.0.0.1:7861>,應該看到 EmergencyNet
Base Dashboard。**先確認 Map / Civilian intake / SITREP / Patients
這幾個分頁都打得開**(可能是空的,沒關係)。

---

## 7. OnePlus Pad — 安裝 Termux

Termux 是 Android 上的 Linux-like terminal,我們要用它跑 llama.cpp。

### 7.1 ⚠️ 不要從 Google Play Store 裝

Play Store 上的 Termux **自 2020 起未維護**,套件會壞掉。**一定要從 F-Droid 裝。**

### 7.2 從 F-Droid 裝 Termux

1. 在 Pad 上開瀏覽器
2. 連到 <https://f-droid.org/en/packages/com.termux/>
3. 點 "Download APK"
4. 開啟 APK 檔(系統會跳「允許安裝來源不明 app」→ 同意)
5. 完成安裝,開啟 Termux

### 7.3 第一次設定 Termux

打開 Termux,輸入:

```bash
# 給 Termux 存取 Pad 儲存空間的權限
termux-setup-storage
# 系統會跳權限對話框,點 Allow

# 更新套件清單 + 升級
pkg update -y && pkg upgrade -y
# 中間如果跳什麼問題,選 Y / default
```

**這一步可能要 5-10 分鐘**,看你網路。

### 7.4 裝必要套件

```bash
pkg install -y git cmake clang make python python-pip openssl libgmp libmpfr wget curl

# 升級 pip 自己
pip install --upgrade pip
```

驗證:

```bash
python --version    # 應該 ≥ 3.10
gcc --version       # clang 的別名,版本不重要
cmake --version
```

---

## 8. Pad — 編譯 llama.cpp

### 8.1 Clone 原始碼

```bash
cd ~
git clone --depth 1 https://github.com/ggerganov/llama.cpp
cd llama.cpp
```

### 8.2 編譯

```bash
mkdir -p build && cd build

# OpenMP 在 Android 上要關
cmake .. -DGGML_OPENMP=OFF -DGGML_NATIVE=ON -DLLAMA_CURL=OFF

# 用 4 個核心編譯(Pad 通常 8 核,但開太多會發燙)
cmake --build . --config Release -j 4
```

**編譯時間:** OnePlus Pad 1 約 **15-25 分鐘**,過程中 Pad 會發燙,沒事。

完成後:

```bash
./bin/llama-server --version
# 應該顯示 version
./bin/llama-bench --help | head -5
```

如果編譯**失敗**:

- **`pkg install` 沒裝齊** → 重跑 7.4 的指令
- **記憶體不夠**(會看到 g++ killed)→ 加 swap:
  ```bash
  # 在 Termux:
  pkg install proot-distro
  # 或者把 -j 4 改成 -j 2
  ```
- **disk full**(Pad 內存不夠)→ 清掉 Pad 上不要的 app / 照片

---

## 9. Pad — 下載 Gemma 4 E4B GGUF

### 9.1 裝 HuggingFace CLI

```bash
pip install huggingface_hub hf_transfer
```

### 9.2 下載 GGUF 模型

8 GB Pad 選 **Q4_K_M**(約 3.0 GB)。如果 OOM 再降到 Q4_K_S(約 2.7 GB)。

```bash
# 啟用 hf_transfer 加速下載
export HF_HUB_ENABLE_HF_TRANSFER=1

mkdir -p ~/models
cd ~/models

# 從 Unsloth(Mobile 通常較快):
huggingface-cli download unsloth/gemma-4-e4b-it-GGUF \
  gemma-4-e4b-it-Q4_K_M.gguf \
  --local-dir .

# 或從官方:
# huggingface-cli download ggml-org/gemma-4-e4b-it-GGUF \
#   gemma-4-e4b-it-Q4_K_M.gguf \
#   --local-dir .
```

**下載大小約 3 GB,Wi-Fi 約 5-10 分鐘。**

驗證:

```bash
ls -lh ~/models/gemma-4-e4b-it-Q4_K_M.gguf
# 應該約 3.0 GB
```

---

## 10. Pad — 跑 llama-server + 量測 token rate

### 10.1 啟動 llama-server

開一個 Termux session 跑 server:

```bash
cd ~/llama.cpp/build/bin

./llama-server \
  -m ~/models/gemma-4-e4b-it-Q4_K_M.gguf \
  -c 4096 \
  --host 127.0.0.1 \
  --port 8080 \
  -t 4
  # 8 GB Pad 建議不加 --mlock(會跟 Android 競爭記憶體)
```

啟動完看到:

```
server started, listening on 127.0.0.1:8080
```

### 10.2 健康檢查

**Termux 另開一個 session**(swipe 左邊側欄 → New session):

```bash
curl -s http://127.0.0.1:8080/health
# 應該回 {"status":"ok"}
```

### 10.3 測試生成 + 量 token rate

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gemma-4-e4b",
    "messages": [
      {"role": "user", "content": "Explain START triage in 50 words."}
    ],
    "max_tokens": 100
  }' | python -c "import sys, json; r=json.load(sys.stdin); print(r['choices'][0]['message']['content'])"
```

應該約 5-15 秒後回 50 字左右的答覆。

### 10.4 正式 benchmark

```bash
cd ~/llama.cpp/build/bin

./llama-bench \
  -m ~/models/gemma-4-e4b-it-Q4_K_M.gguf \
  -p 0 \
  -n 64 \
  -t 4
```

輸出末尾會看到:

```
| ... | tg 64           | <X> ± <Y> t/s |
```

`tg` 那行的 token/s 就是**生成速度**。

**對 8 GB Pad 的合理範圍:**

- ✅ ≥ 8 tok/s — 很好
- ✅ 5-8 tok/s — 可用
- ⚠️ 3-5 tok/s — 勉強,試 Q4_K_S
- ❌ < 3 tok/s — 不可用,降到 IQ3_XS

**把實測數字記下來**,後續要更新 `.claude/context/02_TECH_STACK_SUMMARY.md`。

太慢的處理:

```bash
# 降到 Q4_K_S(再快一點):
huggingface-cli download unsloth/gemma-4-e4b-it-GGUF \
  gemma-4-e4b-it-Q4_K_S.gguf --local-dir ~/models/

# 跑 llama-server 改 -m 指向新檔
```

---

## 11. Pad — 跑 EmergencyNet field UI

### 11.1 把 EmergencyNet 程式碼倒進 Pad

方法 A — git clone(如果有 GitHub repo):

```bash
cd ~
git clone https://github.com/<your-account>/EmergencyNet.git emergencynet
cd emergencynet
```

方法 B — 從 PC 傳過去:

```bash
# 在 PC 上:
cd ~/emergencynet_v5
zip -r /tmp/en.zip . -x ".venv/*" "*/__pycache__/*"

# 把 /tmp/en.zip 傳到 Pad(USB / Wi-Fi 直傳 / cloud)
# 假設你放到 Pad 的 /sdcard/Download/en.zip

# 在 Pad Termux:
mkdir -p ~/emergencynet
cd ~/emergencynet
unzip /sdcard/Download/en.zip
```

### 11.2 裝 Python 依賴

```bash
cd ~/emergencynet

# Termux 上 Gradio 有些 quirks,先解
pip install --upgrade aiofiles markupsafe

# 主要依賴
pip install gradio meshtastic chromadb sentence-transformers requests
# 如果裝 chromadb 失敗(C extension 編譯),先這樣 workaround:
# pip install chromadb --no-deps
# 或者跳過 RAG 部分,前線 UI 不直接用 RAG
```

### 11.3 設環境變數讓 field_ai 連 llama-server

```bash
# 告訴 field_ai 模組要連 Pad 自己的 llama-server
export FIELD_AI_URL="http://127.0.0.1:8080/v1/chat/completions"
export FIELD_AI_MODEL="gemma-4-e4b"

# 永久化
echo 'export FIELD_AI_URL="http://127.0.0.1:8080/v1/chat/completions"' >> ~/.bashrc
echo 'export FIELD_AI_MODEL="gemma-4-e4b"' >> ~/.bashrc
```

### 11.4 啟動 field UI

確認 llama-server **還在跑**(第 10 節那個 session),然後**新開一個 Termux session**:

```bash
cd ~/emergencynet
python -m emergencynet.gradio_app
```

正常會看到:

```
Running on local URL:  http://0.0.0.0:7860
```

### 11.5 在 Pad 瀏覽器打開

打開 Chrome / Firefox on Pad,連到 <http://127.0.0.1:7860>。

應該看到 EmergencyNet field UI(輸入框 + 12 題 screening + AI 升級審查按鈕)。

**試填一個假病患** → 按「Triage」按鈕 → 應該秒出 RED/YELLOW/GREEN/BLACK 標籤。

按「Multilingual AI review」→ 應該觸發 llama-server → 幾秒後回 AI 建議。

---

## 12. Pad ↔ Heltec field 藍牙配對

要把前線病患資料透過 LoRa 送回基地,Pad 要透過藍牙連到 Heltec EN-FIELD-01。

### 12.1 在 Pad 上裝 Meshtastic Android app

從 Play Store 裝(這個 app **可以** 從 Play 裝,跟 Termux 不同):

> 搜尋 "Meshtastic" → 由 Meshtastic Project 發佈 → 安裝

### 12.2 把 EN-FIELD-01 切到藍牙配對模式

USB 拔掉(或保留,藍牙也可同時)。**長按 Heltec V4 的 PRG 按鈕 5 秒**,OLED 應該顯示
"BT Pairing" 或閃爍。

### 12.3 在 Meshtastic Android app 配對

1. 打開 Meshtastic app
2. 右下角 "+" 或左上選單 → "Add Device" → "Bluetooth"
3. 列表應該看到 `EN-FIELD-01`(或 `Meshtastic_F01`)
4. 點它,輸入 OLED 顯示的 **6 位數 pairing code**
5. 配對成功

### 12.4 在 Meshtastic app 開啟 TCP server

1. App 內 → Settings(設定齒輪)→ "Mesh" 或 "Network"
2. 找到 "TCP server" 選項 → **開啟**
3. Port 設 `4403`(預設值)

這樣 Pad 上的 EmergencyNet 程式可以透過 `127.0.0.1:4403` 連到
Meshtastic app,再透過 BT 連到 Heltec。

### 12.5 驗證 lora_bridge 連得到

**Termux 開新 session**:

```bash
cd ~/emergencynet
python -c "
from emergencynet.lora_bridge import MeshtasticBridge
bridge = MeshtasticBridge(transport='tcp', host='127.0.0.1', port=4403)
print(bridge.connect())
print('Nodes:', bridge.get_nodes())
"
```

應該看到連線成功,nodes 列出 mesh 上的 3 台 Heltec。

如果連不上:
- Meshtastic Android app 沒開或被殺到背景 → 開回前景
- TCP server 沒打開 → 重設第 12.4
- Pad 防火牆擋 localhost(罕見)→ 重啟 Pad

---

## 13. 第一次端到端測試

### 13.1 確認三邊都跑著

- **Pad terminal A:** llama-server on `:8080`
- **Pad terminal B:** `python -m emergencynet.gradio_app` on `:7860`
- **Pad Meshtastic app:** 在前景,連著 EN-FIELD-01,TCP server 開
- **Base PC:** `python -m emergencynet.base_dashboard` on `:7861`,Heltec EN-BASE 接著 USB
- **EN-RELAY-01:** 放在 Pad 和 Base PC 中間,USB-C 充電,通電中

### 13.2 在 Pad 上發送一個病患

1. Pad 瀏覽器 → <http://127.0.0.1:7860>
2. 填一個假病患:
   - q1(走動)= No
   - q2(呼吸)= Yes
   - 呼吸 30/min
   - 燒傷 No, 出血 No
   - 位置:輸入 Pad GPS 座標(可手填 22.3193, 114.1694)
3. 按 "Triage" → 應該得到 RED/YELLOW/GREEN/BLACK 之一
4. 按 "Send to base via LoRa"

### 13.3 Base PC 確認收到

1. Base PC 瀏覽器 → <http://127.0.0.1:7861>
2. 切到 **Patients** 分頁 → 幾秒內應該看到新病患條目
3. 切到 **Map** 分頁 → 病患位置應該以 RED/YELLOW/GREEN/BLACK 圓圈顯示
4. **SITREP** 分頁 → 應該自動更新,markdown 報告列出該病患

**沒收到的話:**

- Base PC 看 base_dashboard 的 terminal log,有沒有 ERROR
- Pad terminal B 的 log,有沒有「sent」訊息
- 重新驗證 12.5 — bridge 是否真的連著
- Heltec OLED 看 packet count,有沒有增加

### 13.4 試 AI 升級流程

1. Pad UI 那邊,在病患的 "notes" 欄填:`大量流血,蒼白,意識模糊`
2. 按 "Multilingual AI review" 或 "AI review notes"
3. llama-server 會處理(~10-30 秒)
4. AI 應該建議升級 q6(內出血)或 q8(GCS)成 Yes
5. 操作員 confirm → 重跑 triage → 標籤可能變 RED

### 13.5 試延遲訊息(模擬民眾 outbox)

在 Base PC 上跑:

```bash
cd ~/emergencynet_v5
source .venv/bin/activate
python scripts/demo_v5_e2e.py
```

這個 demo 會模擬:
- 一條即時民眾求救
- 一條 47 分鐘前的 outbox 延遲訊息
- 一條 outbox 重傳被 long-window dedupe 攔下

Base dashboard 的 **Civilian intake** 分頁應該即時顯示這些。
**Map** 分頁應該有 ⏱ DELAYED 圖示。

---

## 14.(可選)Colab L4 跑 26B-A4B

只有當你想 demo 「26B 戰略顧問 + thinking mode」時才需要。8 GB Base PC
**跑不動 26B-A4B 本地**,所以走 Colab。

### 14.1 訂閱 Colab Pro

如果還沒訂 — <https://colab.research.google.com/signup>,$10 USD/月。

### 14.2 開新 Colab notebook,改成 L4 runtime

1. 連到 <https://colab.research.google.com/>
2. New Notebook
3. Runtime → Change runtime type → **L4 GPU** → Save

### 14.3 上傳 `colab_base_setup.py`

從 EmergencyNet repo 把 `scripts/colab_base_setup.py` 內容貼進 Colab cell。
或者:

```python
# Colab cell 1:
!git clone https://github.com/<your-account>/EmergencyNet.git
%cd EmergencyNet
```

```python
# Colab cell 2: 裝 Ollama + 拉 26B
!curl -fsSL https://ollama.ai/install.sh | sh
!nohup ollama serve > /tmp/ollama.log 2>&1 &

import time; time.sleep(5)
!ollama pull gemma4:26b-a4b
```

```python
# Colab cell 3: 跑 tunnel
!pip install pyngrok
import os
os.environ['NGROK_AUTH_TOKEN'] = 'YOUR_NGROK_TOKEN_HERE'

from pyngrok import ngrok
ngrok.set_auth_token(os.environ['NGROK_AUTH_TOKEN'])
public_url = ngrok.connect(11434, "http")
print(f"BASE_AI_URL → {public_url}/v1/chat/completions")
```

執行所有 cell。最後一個 cell 印出 ngrok URL。

### 14.4 在 Base PC 切換到 Colab

```bash
# Base PC:
export BASE_AI_URL="https://<your-ngrok-url>.ngrok.io/v1/chat/completions"
export BASE_AI_MODEL="gemma4:26b-a4b"

# 重啟 base dashboard
pkill -f base_dashboard
python -m emergencynet.base_dashboard
```

### 14.5 在 Base dashboard 試 advisor

1. 瀏覽器 → <http://127.0.0.1:7861>
2. **Advisor** 分頁
3. 輸入:`Ammonia leak detected near 5 patients with respiratory symptoms. PPE recommendations?`
4. 按 Ask
5. 等 10-30 秒(L4 第一次冷啟動較慢)
6. 應該回:
   - Summary(摘要)
   - Hazmat advice(來自 hazmat collection RAG)
   - Command advice(來自 command collection RAG)
   - Citations(引用的 chunks)
   - Thinking trace(展開後可看 AI 推理過程)

**Tunnel 掉了會怎樣?** Base AI 自動 fallback 回本地 Ollama E4B。
看 base_dashboard log,會有 "BASE_AI_URL unreachable, falling back to local"。

---

## 15. 距離測試 + RSSI 紀錄

驗證真實環境下的 LoRa 距離。

### 15.1 設備佈署

- **Base PC + EN-BASE-01:** 室內固定點(陽台 / 靠窗位置好)
- **Pad + EN-FIELD-01(藍牙連):** 隨身,你帶著走
- **EN-RELAY-01:** 不接 USB,接行動電源,放在中間點(陽台 / 高處)

### 15.2 在 Base PC 上開 dashboard 看 RSSI/SNR

1. 瀏覽器 → <http://127.0.0.1:7861>
2. **Patients** 分頁 → 列表會顯示每個收到的 packet 的 RSSI / SNR

### 15.3 走測距離

帶 Pad 走到不同距離,在 Pad 上送病患:

| 距離 | 預期 RSSI | 預期 SNR | 預期結果 |
|---|---|---|---|
| 50 m | -70 ~ -90 dBm | 7~12 | 100% 送達 |
| 200 m | -85 ~ -105 dBm | 3~8 | ~95% 送達 |
| 500 m(都市)| -100 ~ -115 dBm | -3~5 | ~70% 送達 |
| 1 km(開闊)| -110 ~ -125 dBm | -7~3 | ~50-90% 送達 |

**RSSI 越負(越大絕對值)= 信號越弱。SNR 越正越好,< -7 通常解碼失敗。**

**香港都市環境(高樓 + 玻璃)** 通常 200-500m 內穩定;超過要靠 relay。

### 15.4 紀錄結果到 docs/

```bash
cd ~/emergencynet_v5
cat > docs/RANGE_TEST_RESULTS.md << 'EOF'
# Range Test Results — <DATE>

Location: <where you tested, e.g. 香港中環/旺角商業區>
Conditions: <urban dense / suburban / open>
Heltec power: 27 dBm (Meshtastic default for HK/TW)

| Distance | Direct (Field→Base) | Via Relay | RSSI | SNR | Notes |
|---|---|---|---|---|---|
| 100 m | ✅ | n/a | -80 | 10 | |
| 200 m | ✅ | n/a | -95 | 5 | |
| 500 m | ⚠️ 70% | ✅ | -110 | -2 | 一棟玻璃帷幕大樓擋路 |
| ... | ... | ... | ... | ... | ... |

EOF
```

這個檔可以放進 GitHub repo 增加可信度。

---

## 16. 問題排除

### Heltec 相關

| 症狀 | 可能原因 | 解法 |
|---|---|---|
| 通電後 OLED 黑 | PSRAM 初始化問題 | 斷電 10 秒重通電;不行就重燒韌體 |
| 通電後沒任何反應 | USB 線只能充電(沒資料線) | 換線 |
| 3 台互相看不到 | region / modem 不一致 | `meshtastic --info` 比對 |
| Range 比預期短很多 | 天線沒鎖緊 | 鎖緊 SMA 接頭 |
| Range 比預期短很多 | 室內或被高樓擋 | 物理問題;加 relay 或換位 |
| 收到 packet 解碼失敗 | bit_packer 收到亂碼 | EmergencyNet 設計就是丟棄,base_dashboard 會在 logs 看到 "MALFORMED_PACKET" alert,正常 |

### Pad / Termux 相關

| 症狀 | 可能原因 | 解法 |
|---|---|---|
| `pkg install` 失敗 | Play Store 版 Termux | 移除,改裝 F-Droid 版 |
| llama.cpp 編譯失敗 cmake error | 套件沒裝齊 | 重跑 7.4 的 `pkg install` 指令 |
| llama-server 啟動 OOM | Q4_K_M 在 8 GB 太緊 | 換 Q4_K_S 或 IQ3_XS |
| llama-server token rate 很慢 | Pad 過熱降頻 | 散熱;關背景 app |
| llama-server 啟動但 curl 連不到 | host 綁到 0.0.0.0 而非 127.0.0.1 | 確認 `--host 127.0.0.1` |
| Gradio 跑不起來 "address in use" | 上次 instance 沒關 | `pkill -f gradio_app`;或換 port `GRADIO_SERVER_PORT=7862 python -m ...` |
| Termux 在背景被 Android 殺 | Android 省電政策 | 設定 → 應用程式 → Termux → 不限制省電 / 鎖定背景 |

### Bluetooth 配對

| 症狀 | 解法 |
|---|---|
| Heltec 不顯示在藍牙列表 | 長按 PRG 5 秒進配對模式 |
| 配對碼錯 | 看 OLED 上顯示的 6 位數,小心 0 vs O |
| Meshtastic app 配對成功但 TCP 連不到 | TCP server 沒在 app 設定打開 |

### Base PC

| 症狀 | 解法 |
|---|---|
| `meshtastic --info` 沒看到 mesh nodes | Heltec USB 沒插好;線是充電線 |
| base_dashboard 啟動報 ImportError | `pip install -r requirements.txt` 漏裝 |
| Map 分頁空白 | folium 沒裝 → `pip install folium` |
| Advisor 分頁回 "Service unavailable" | Ollama 沒啟動 → `ollama serve &` |
| Advisor 等很久才回 | E4B 第一次 cold start;後續會快 |

### Colab L4(可選層)

| 症狀 | 解法 |
|---|---|
| `ollama pull gemma4:26b-a4b` 卡住 | Colab 暫存 quota 滿 → Runtime → Disconnect and delete runtime,重來 |
| ngrok URL 連不上 | tunnel 過期(免費 token 有 limit)→ 換成 Cloudflare tunnel 或付費 ngrok |
| Base PC 切到 Colab 後 advisor 仍走 local | env var 沒生效 → `echo $BASE_AI_URL` 確認;重啟 dashboard |

### 後備方案

**萬一硬體完全壞了**(影片要拍但 Heltec 燒了 PA):

- `lora_bridge.py` 內建 `transport="loopback"` 模式,完全不需要實體 LoRa
- demo_v5_e2e.py 跑得通且涵蓋全 stack
- 影片可以分兩段:有硬體的部分用真實畫面;無硬體的軟體 demo 用 dashboard 螢幕錄影

**萬一 Pad 突然壞**:

- 場 demo 用 Base PC 模擬 field tier(`gradio_app.py` 在 PC 上也跑得起)
- 標明影片是「軟體驗證,實機驗證在外場」

---

## 完成標準

跑完整套流程,你應該能達成以下檢核點:

- [ ] 3 台 Heltec V4 互相 ping 得到(OLED 顯示 "2 nodes")
- [ ] OnePlus Pad 上 Gemma 4 E4B Q4_K_M 跑通,token rate ≥ 5 tok/s
- [ ] Pad EmergencyNet field UI 開得起來,12-Q triage 0.2 秒出結果
- [ ] Pad → Heltec(BT)→ Heltec(USB)→ Base PC 全鏈路 patient packet 收到
- [ ] Base dashboard 的 Map 分頁顯示病患位置
- [ ] Base dashboard 的 Civilian intake 分頁能收 HTTP POST 假民眾求救
- [ ] AI notes review 在 Pad 上跑得起來(llama-server 回應)
- [ ](可選)Colab L4 26B-A4B advisor 可從 base 端用,thinking trace 看得到
- [ ] 距離測試紀錄了至少 3 個距離點的 RSSI/SNR

完成這份清單後,你的 EmergencyNet 已經是**真實可運作的系統**,
不再是「未驗證的原型」。**這就是 hackathon 評審看影片時要看到的東西。**
