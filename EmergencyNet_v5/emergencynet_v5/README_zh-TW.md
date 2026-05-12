# EmergencyNet v5 — 離線災難分流 Mesh 系統 + 民眾求救接入

> 投稿 **Gemma 4 Good Hackathon**(Google DeepMind × Kaggle,
> 2026 年 4 月 2 日 – 5 月 18 日,獎金池 $200,000 USD)。
> **主賽道:** Global Resilience。
> **副技術賽道:** llama.cpp($10k)+ Ollama($10k)。

EmergencyNet 是一套**離線優先**的災難分流系統,分**三層**,
每一層跑一隻最適合該層算力預算的 Gemma 4 模型:

1. **民眾自救 App**(Gemma 4 E2B / E4B on phone,姊妹專案)——
   永遠離線的急救指引 AI。「叫救援」按鈕**依賴網路**:有訊號時即時
   POST 到基地;沒訊號時訊息**在手機 outbox 排隊**,連線恢復後
   自動 flush。時間戳保留原始事發時刻 vs 基地接收時刻。
2. **前線救援隊**(OnePlus Pad + Termux + llama.cpp + Gemma 4 E4B)——
   確定性 12 題 START/JumpSTART 篩檢 + 8 條 hidden-risk 規則,
   AI 只在三條受控路徑介入(notes 升級審查、14 語翻譯、傷口照片 POC)
   且**永遠只能升級不能降級**。
3. **指揮基地**(Ollama on Colab L4 跑 Gemma 4 26B-A4B,本地 E4B fallback)——
   shadow inference、異常偵測、dual-collection RAG advisor with
   thinking mode、function calling 自動撰寫 mesh 廣播警報。

三層之間透過 **3 台 Heltec WiFi LoRa 32 V4**(923-925 MHz,AS923-HK)
通訊,加上 26B 層的可選衛星上行(對應真實災區指揮所自 2022 起部署的
Starlink-class 上行 profile)。

## 設計哲學:確定性核心 + AI 顧問

12 題篩檢、8 條 hidden-risk 規則、START/JumpSTART 標籤判定
**全部是純 Python**,迴路裡沒有 LLM。AI 只在它能加值的地方介入
(翻譯、自由文字、視覺、戰略摘要、警報撰寫),且**永遠無法覆蓋
確定性引擎的結論**。每一條 AI 介入路徑共用同一個 `_filter_safe_suggestions`
契約:No → Yes 可以;Yes / Unknown 永遠不能被降級。

這對應 FDA 對醫療 AI 部署的核心原則(decision support,不是
decision maker),也對應 Global Resilience 賽道字面上想看到的:
**每一層 AI 都死,系統還能正常救人**。

## 快速啟動(不需任何硬體)

```bash
git clone <repo> EmergencyNet && cd EmergencyNet
python3 -m pip install -r requirements.txt

# 1) 跑全部測試
python scripts/run_tests.py
# 預期:186 passed(裝了 shapely 後 192 passed)

# 2) 三個端到端 demo(全部 loopback,不需 LoRa)
python scripts/demo_e2e.py     # v3 baseline:12 患者 → SITREP
python scripts/demo_v4_e2e.py  # v4:多語 + 異常 + mesh 警報
python scripts/demo_v5_e2e.py  # v5:民眾接入 + GPS 地圖

# 3) 建 RAG ChromaDB(一次性)
python scripts/build_rag_db.py --src data/json_cleaned

# 4) 起 UI
python -m emergencynet.gradio_app       # field UI → http://localhost:7860
python -m emergencynet.base_dashboard   # base UI  → http://localhost:7861
```

## 完整 hackathon 提案

繁體中文完整版見 **`docs/PROPOSAL_v3_zh-TW.md`**(英文版見 `README.md` 上半段)。

## 完整硬體部署

見 **`docs/DEPLOYMENT_GUIDE.md`**(Heltec V4 燒韌體 → Meshtastic region
設定 → Termux + llama.cpp 編譯 → Ollama 安裝 → Colab L4 tunnel → 距離測試)。

## 民眾 App 整合

見 **`docs/CIVILIAN_APP_INTEGRATION.md`**(HTTP wire format、outbox retry
語意、為什麼「LoRa 只給 operator」是刻意的)。

## v5 新增了什麼

見 **`docs/WHATS_NEW_v5.md`** 和 **`CHANGELOG.md`**。重點:

- 民眾求救接入 + 手機 outbox **store-and-forward**(`civilian_intake.py`)
- 前線救援隊 **GPS via Meshtastic POSITION_APP**(`mesh_positions.py`)
- Live 作戰地圖整合「電台位置 + 民眾求救 + 患者分流區」三層(`map_widget.py`)
- 基地 dashboard 新增 **Map** 和 **Civilian intake** 兩個分頁
- 30 個新測試(其中 4 個專門驗證 store-and-forward / 延遲訊息行為)

## 測試摘要

```
=========================================================
Tests: 186 passed, 0 failed, 0 skipped
=========================================================
```

(加 6 個 geo_fence 測試需 `shapely` 安裝後才會跑,該模組需要 C extension。)

## 授權

**Apache 2.0** — 見 `LICENSE`。跟 Gemma 4 自己的授權一致。

## 免責聲明

**研究 / hackathon 原型,不是醫療設備。** 未經臨床驗證。AI 輸出是
決策支援,不是臨床指令。最終分流決定由合格人類臨床醫師作出。
未經適當臨床驗證、法規核可(如適用)、與本地 incident command
架構整合之前,不要部署於真實大量傷亡作業。
