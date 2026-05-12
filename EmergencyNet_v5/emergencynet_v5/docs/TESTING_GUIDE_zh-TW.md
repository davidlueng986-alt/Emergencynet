# EmergencyNet 本機測試指南

> 本指南假設你在**同一台電腦**上同時測試 field tablet UI 和 base
> station dashboard。實際部署時 field 跑在 OnePlus Pad,base 跑在 5060
> PC,但開發階段在同一台 PC 上跑兩個 port 是最快的測試方式。

---

## 0. 開始前確認

| 項目 | 要求 | 檢查指令 |
|---|---|---|
| Python | 3.10 - 3.12 | `python --version` |
| pip | 任意版本 | `pip --version` |
| 磁碟空間 | 至少 10 GB(模型 + 依賴) | — |
| GPU(選擇性) | 5060 8GB 或以上(跑 e4b) | `nvidia-smi` |
| 作業系統 | Windows / macOS / Linux 都可 | — |

如果**沒有 GPU 也沒關係**,Gemma 4 e4b 在 CPU 上也跑得動(慢一點,
~3-5 tok/s)。AI 按鈕不開也能完整測試 deterministic triage path。

---

## 1. 解壓縮與安裝依賴

```bash
# 解壓縮 zip(假設在 Downloads 資料夾)
cd ~/Downloads
unzip EmergencyNet_v4.zip
cd emergencynet_v4

# 建立虛擬環境(強烈建議,避免污染系統 Python)
python -m venv .venv

# 啟用虛擬環境
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Windows cmd:
.venv\Scripts\activate.bat
# macOS / Linux:
source .venv/bin/activate

# 安裝依賴
pip install --upgrade pip
pip install -r requirements.txt
```

**如果 `pip install` 失敗**,常見原因和解法:
- `shapely` 在 Windows 上有時要先裝 Visual C++ Build Tools。可以改用
  `pip install shapely --only-binary=:all:` 強制使用預編譯 wheel。
- `chromadb` 需要 SQLite 3.35+。Python 3.10+ 通常已內建。

---

## 2. 跑測試 + Demo(不需要任何 LLM,純 deterministic)

這是**最先要做**的測試 — 確認程式碼本身在你的電腦上能跑通。

```bash
# 跑全部 163 個 unit tests(自帶 runner,不需要安裝 pytest)
python scripts/run_tests.py

# 預期輸出最後一行:
# Tests: 163 passed, 0 failed, 0 skipped

# 或如果你有裝 pytest:
pip install pytest
pytest tests/
```

```bash
# 產生示範病人資料(12 筆,涵蓋 RED / YELLOW / GREEN / BLACK + 7 個 hidden risks)
python scripts/generate_demo_data.py

# 跑 v3 端到端 demo(field 編碼 → LoRa wire → base 解碼 → SITREP)
python scripts/demo_e2e.py

# 跑 v4 端到端 demo(越南文 notes → AI 翻譯/升級 → 三角檢傷 → 異常偵測 → function-calling 廣播)
python scripts/demo_v4_e2e.py
```

兩個 demo 都應該跑完無錯誤。如果有錯誤就停下來先 debug — 後面的 UI
測試會基於這些底層元件。

---

## 3. 建立 RAG 資料庫(供 base advisor 使用)

```bash
# 把 9 個 JSON(共 120 chunks)灌進 ChromaDB
python scripts/build_rag_db.py --src data/json_cleaned

# 預期輸出類似:
# Loaded 27 chunks from erg2024_seed.json (collection: hazmat)
# Loaded 13 chunks from cdc_blast_seed.json (collection: hazmat)
# ...
# Built RAG DB at data/chroma_db/  (62 hazmat + 58 command = 120 chunks)
```

如果之後修改了 JSON 內容,可以加 `--rebuild` 重建:
```bash
python scripts/build_rag_db.py --src data/json_cleaned --rebuild
```

---

## 4. (選擇性)安裝 Ollama + 拉 Gemma 4 e4b 模型

要測試 AI review 按鈕、advisor、function-calling 的話需要 LLM。

### 4.1 安裝 Ollama

```bash
# macOS / Linux:
curl -fsSL https://ollama.com/install.sh | sh

# Windows:
# 從 https://ollama.com/download 下載 Windows installer
```

### 4.2 拉模型

```bash
# Field tier(必裝,~3 GB)— 用在 field tablet 和 base 的 fallback
ollama pull gemma4:e4b

# 確認 Ollama 正在跑
ollama list
# 應該看到:
# NAME              ID              SIZE
# gemma4:e4b        ...             ~3 GB

# 測試模型
ollama run gemma4:e4b "Say hello in one sentence."
```

### 4.3 (進階)Base tier 26B-A4B 透過 Colab L4

5060 8GB **跑不動 26B-A4B**(需要 16+ GB VRAM)。所以:
- **本機**:用 e4b 當 base advisor 的 fallback
- **雲端**:Colab Pro L4 24GB 跑 26B-A4B

照 `scripts/colab_base_setup.py` 的步驟在 Colab 上設好之後,把它吐出
的 ngrok URL 設成環境變數:

```bash
# Linux / macOS:
export BASE_AI_URL="https://abcd1234.ngrok.app/v1/chat/completions"
export BASE_AI_MODEL="gemma4:26b-a4b-it-q4_K_M"

# Windows PowerShell:
$env:BASE_AI_URL = "https://abcd1234.ngrok.app/v1/chat/completions"
$env:BASE_AI_MODEL = "gemma4:26b-a4b-it-q4_K_M"
```

如果**不設**這些環境變數,base_ai 會 fallback 到 `localhost:11434/v1/chat/completions`
跟 e4b。

---

## 5. 啟動 Field UI(模擬 OnePlus Pad)

在**第一個終端機視窗**執行:

```bash
# 啟動虛擬環境(如果還沒)
source .venv/bin/activate    # macOS/Linux
# .venv\Scripts\Activate.ps1  # Windows

# 啟動 field Gradio app
python -m emergencynet.gradio_app
```

預期輸出:
```
Running on local URL: http://0.0.0.0:7860
```

打開瀏覽器到 <http://localhost:7860>。

### Field 測試流程

1. **填基本資料**:
   - Patient ID:`TEST001`
   - Walking?:Yes
   - Age:32
   - Breathing:Normal
   - Pulse radial:Strong
   - Mental status:Alert
   - Pain response:Yes
2. **加 hidden-risk trigger**:
   - Injury types 勾 `Burn` 和 `Bleeding`
   - Burn location 勾 `Face`
   - Airway signs 勾 `Soot in nostrils` 和 `Hoarse voice`
3. **Notes**(英文或中文都可,測試多語言用越南文):
   ```
   Bệnh nhân khó thở, đau ngực, có muội than trong lỗ mũi.
   ```
4. **點 `Evaluate (deterministic)`** — 應該看到 GREEN 結果(因為走路 +
   生命徵象都正常,form 還沒看 notes)。
5. **點 `Multilingual AI review (zh/vi/id/tl/ms/th)`** — Gemma 4 e4b
   應該偵測到越南文,翻譯成英文,並建議 q9 從 No 升級到 Yes。
6. 勾選建議的 q9 box,**點 `Apply accepted escalations & re-evaluate`** —
   現在 triage tag 應該變成 **RED**(hidden risk: DELAYED AIRWAY OBSTRUCTION)。
7. **點 `Save to outbox`** — 病人進入待傳清單。
8. **點 `Send packet`** — 產生 LoRa hex packet,顯示在 Outbox 區。

把那段 hex 字串**複製起來**,我們等下要丟到 base 端去解碼。

---

## 6. 啟動 Base Dashboard(模擬 5060 PC)

**開第二個終端機視窗**(field 那個不要關),執行:

```bash
source .venv/bin/activate    # macOS/Linux

# 啟動 base dashboard(在 7861 port,跟 field 不衝突)
python -m emergencynet.base_dashboard
```

打開**第二個瀏覽器分頁**到 <http://localhost:7861>。

### Base 測試流程

#### A. SITREP 標籤
- 看到目前是空的(還沒收到 packet)。

#### B. Inject test packet 標籤
- 把剛剛從 field 複製的 hex 字串貼到 `Hex packet` 框
- 點 `Inject`
- 應該看到 `Decoded 1 patients. Alerts=0.`
- 回到 `SITREP` 標籤點 `Refresh` — 應該看到病人列表多了一筆 RED 的 TEST001

#### C. Advisor 標籤
- 在輸入框打:`We have 6 burn casualties from a tanker fire. PPE needed?`
- 點 `Ask advisor`
- Strategy AI 會走 RAG 抓相關 chunks 出來(chlorine、ammonia、burn、lithium battery 等),
  回一段 hazmat + command 建議。**這需要 e4b 在 Ollama 裡跑著**,否則
  會 fallback 到「AI offline」訊息。

#### D. Broadcasts 標籤(v4 新功能)
- 點 `Arm action engine` — 應該看到綠色勾勾,顯示 base AI endpoint
  和 model 都對。
- 接下來去 `Inject test packet` 灌進大量 RED 病人(可以用下面 §7
  的批次測試),會自動觸發 RED_SURGE alert,action engine 用
  function-calling 組廣播訊息,記錄在 broadcast log。
- 點 `Refresh broadcast log` 看結果。

---

## 7. 完整測試:12 筆病人灌進 base

回到 field UI,把 `data/demo/sample_patients.json` 那 12 筆全部灌一遍會很
麻煩。比較快的方法:**直接在 base dashboard 上 inject 整個 packet**。

```bash
# 開第三個終端機(同 venv),產生 packet hex
python -c "
import sys; sys.path.insert(0, '.')
import json
from emergencynet.bit_packer import encode_packet, build_patient_record_for_packet
from emergencynet.screening import form_to_screening, form_to_patient_record
from emergencynet.triage_core import triage_and_risk

patients = json.load(open('data/demo/sample_patients.json'))
records = []
for form in patients:
    screening = form_to_screening(form)
    record = form_to_patient_record(form)
    result = triage_and_risk(screening, patient_record=record)
    pkt_record = build_patient_record_for_packet(form, screening, result, record)
    records.append(pkt_record)

packet = encode_packet(records, team_id=1, zone_code=2)
print(packet.hex())
"
```

把產生的 hex 貼到 base dashboard 的 Inject test packet → 應該看到
12 個病人解碼,RED_SURGE alert 觸發,Broadcasts 標籤裡會有自動廣播訊息。

---

## 8. 清單檢查(submission 前必看)

- [ ] `python scripts/run_tests.py` 顯示 `163 passed, 0 failed`
- [ ] `python scripts/demo_e2e.py` 跑完無錯誤
- [ ] `python scripts/demo_v4_e2e.py` 跑完無錯誤
- [ ] `python scripts/build_rag_db.py --src data/json_cleaned` 建好 chroma_db
- [ ] Field UI 可以開啟在 localhost:7860
- [ ] Base UI 可以開啟在 localhost:7861
- [ ] field → base packet inject 能成功解碼
- [ ] (有 LLM 才能測)multilingual button 能升級 q9
- [ ] (有 LLM 才能測)advisor 能回答附帶 RAG 引用的問題
- [ ] (有 LLM 才能測)Broadcasts arm 之後 RED_SURGE 會觸發 mesh 廣播

---

## 9. 常見問題

### Q: Gradio 啟動但 localhost:7860 打不開
- 防火牆。Windows 預設會問你要不要允許 — 點允許。
- 確認沒有其他程式佔用 7860 port:`netstat -ano | findstr :7860`(Windows)
  或 `lsof -i :7860`(macOS/Linux)。
- 換 port:啟動時加 `GRADIO_SERVER_PORT=7870 python -m emergencynet.gradio_app`。

### Q: shapely import 失敗
- Windows:`pip install shapely --only-binary=:all:`
- macOS:`pip install shapely`(通常有 wheel)
- Linux:可能要 `apt install libgeos-dev` 然後再 pip install。

### Q: chromadb 啟動很慢
- 第一次會下載 sentence-transformers 模型(~80 MB)。等個 1-2 分鐘。
- 之後啟動快很多。

### Q: Ollama 跑不起來
- Windows / macOS:確認 Ollama desktop app 在 task tray / menu bar
  顯示。沒有的話從 ollama.com 重裝。
- Linux:`systemctl status ollama` 看狀態。
- 確認 model 拉下來了:`ollama list`。
- 防火牆:Ollama 預設 listen 11434 port。

### Q: AI review 按鈕點下去沒反應
- 看 field gradio 的終端機輸出,通常會看到「AI offline」或「timeout」。
- 確認 `ollama list` 有 `gemma4:e4b`。
- 確認 ollama 服務在跑:`curl http://localhost:11434/api/tags`(macOS/Linux)。

### Q: Multilingual review 翻譯結果亂碼
- 通常是模型回傳了 markdown wrapper 而不是 pure JSON。`multilingual.py`
  已經有 robust parser 處理這狀況,但偶爾還是會 fail。再點一次通常就好。
- 如果還是有問題,改用更明確的 prompt 系統提示。

---

## 10. 把這些步驟錄成 demo video

Hackathon 要求一支短 demo video。建議拍攝順序:

1. (15 秒)介紹問題:災難 MCI 觸發,通訊中斷,需要離線多語檢傷
2. (20 秒)架構圖:edge tablet + LoRa mesh + base PC + Colab L4
3. (40 秒)field UI 真機操作:填表 → 越南文 notes → multilingual
   review → q9 升級 → RED tag → encode packet
4. (40 秒)base dashboard:inject packet → SITREP → advisor 回 RAG
   引用 → 灌 12 筆 → RED_SURGE → 自動廣播
5. (15 秒)強調:整個流程都是離線可跑,deterministic core 是 safety net
6. (10 秒)tech track call-out:llama.cpp(field e4b)+ Ollama(base e4b 和雲端 26B-A4B)

整支 video 控制在 2-3 分鐘內。
