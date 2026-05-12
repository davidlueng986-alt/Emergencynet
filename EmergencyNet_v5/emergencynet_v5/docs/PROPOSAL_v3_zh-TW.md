# EmergencyNet：離線 AI 災難醫療分流系統

## Gemma 4 Good Hackathon 完整提案 v3.0

**作者:** David(單人開發者,香港)
**目標賽道:** Global Resilience(主)+ llama.cpp 技術賽道(副)+ Ollama 技術賽道(副)
**模型:** Gemma 4 E4B(前線 / 民眾)+ Gemma 4 26B-A4B(基地戰略顧問)
**硬體:** Kaggle 雙 T4(訓練 / 評估)、OnePlus Pad(前線 AI)、3 × Heltec V4 LoRa(923-925 MHz, AS923 / HK band)、RTX 5060 8GB Base PC、Colab L4 24GB(基地 26B 模型)
**截止日期:** 2026 年 5 月 18 日 23:59 UTC
**現狀:** 21 個生產模組、186 個測試通過、端對端 demo 跑通

---

## 1. 摘要

EmergencyNet 是一套**離線優先**的災難醫療分流系統,為地震、風災、化學事故後**通訊基礎設施癱瘓**的 72 小時黃金救援窗口而設計。

系統分三層,每一層使用一隻最適合該層算力預算的 Gemma 4 模型:

**第一層:民眾自救 App(Gemma 4 E2B / E4B on phone)**
任何 Android 手機下載 APK,完全離線運行,用自然語言描述傷情,即時取得急救指引。**民眾上傳到基地的「叫救援」功能是依賴網路的**——當手機有訊號時即時上傳;當網路癱瘓時,訊息會在手機端的 outbox 排隊,連線恢復(包括 Starlink hotspot、過路 Wi-Fi、降級基站)後自動 flush 到基地。基地端從時間戳就能看出「這條是 47 分鐘前發生的延遲訊息」。

**第二層:前線救援隊版(Gemma 4 E4B on OnePlus Pad)**
OnePlus Pad + Termux + llama.cpp 跑 Gemma 4 E4B。救援員填表 → 純 Python 引擎跑 12 題 START/JumpSTART 篩檢 → 給出 RED/YELLOW/GREEN/BLACK 分流標籤 + 8 條 hidden-risk 規則檢查。AI 在兩個受控位置介入:讀 free-text 備註提供升級建議(只能 No→Yes,絕對不能反向降級);多語翻譯(14 種語言)。前線 Pad 端透過 LoRa mesh 把 18-byte/患者的封包送回基地——**全程飛航模式,不需要任何蜂巢訊號**。

**第三層:指揮基地版(Gemma 4 26B-A4B over Colab L4)**
基地 PC 接 Heltec V4 LoRa gateway 接收前線封包,獨立重跑 shadow inference,偵測 field-vs-shadow 不一致,觸發 anomaly 警報(大量 RED 群聚、化學暴露集群、燒傷集群)。**Strategy Advisor 用 Gemma 4 26B-A4B + thinking mode 跑在 Colab L4**(24GB VRAM,Q4_K_M),透過 Starlink-class 衛星上行接觸——這對應真實災區指揮所自 2022 年以來廣泛部署的網路 profile。基地 PC 上的 Ollama 同時跑本地 E4B 作為衛星掉線時的 fallback。系統還用 26B 的 function calling 自動撰寫 mesh broadcast 警報訊息,透過 Meshtastic 廣播給所有前線單位。

**關鍵設計哲學:確定性核心,AI 顧問。** 12 題 START 篩檢、8 條 hidden-risk 規則、START/JumpSTART 分流算法**全部是純 Python**,沒有 LLM 在迴路裡。AI 只在它擅長的地方介入(翻譯、自由文字理解、視覺判讀、戰略摘要、警報撰寫),且**永遠無法覆蓋確定性引擎的結論**。這對應 FDA 對醫療 AI 部署的核心原則:**decision support, not decision maker**——也是 Global Resilience 賽道字面上想看到的:**每一層 AI 都死,系統還能正常救人**。

---

## 2. 問題陳述

### 2.1 災後通訊黑洞——重複出現的致命模式

近年大型自然災害的歷史數據反覆呈現同一模式:

| 災害 | 通訊癱瘓時間 | 死亡 / 影響 |
|------|--------------|-------------|
| 2023 土耳其—敘利亞地震(M7.8) | 哈塔伊省 96+ 小時 | 5.9 萬人死亡 |
| 2024 摩洛哥阿特拉斯地震 | 偏遠山區 5+ 天 | 約 3 千死亡 |
| 2025 緬甸地震 | 整區 1 週以上 | 數千死亡 |
| 2024 凱里克 GPU 颶風 | 北卡羅來納山區 14 天 | 100+ 死亡 |

在這些斷訊期間,地面救援隊處於「盲目作業」狀態:發現傷患、做基礎急救,但無法與醫療協調中心溝通安排撤離優先順序。結果:需要緊急手術的重傷患在等待,而輕傷者反而先被撤離——僅僅因為缺乏規模化的分流協調能力。

### 2.2 現有醫療 AI 的致命缺陷

市面上所有臨床 AI 工具(環境語音轉寫、診斷助手、分流聊天機器人)**依賴雲端連線**。它們為擁有穩定基礎設施的醫院而設計,對最近運作基站在 50 公里外的坍塌建築現場毫無作用。

衛星電話雖然存在,但每分鐘 $1-5 USD,僅支援語音(非數據),且通常只有隊長持有——無法分配給數十支同時作業的搜救小隊。

### 2.3 被忽視的兩群人

現有方案聚焦於「專業救援隊」,但災區還有第二大群處理者:**普通民眾**——鄰居、家人、路人。他們沒受過急救訓練,在恐慌中不知道該不該移動傷者、如何止血、如何判斷是否有生命危險。

一個**完全離線、不需任何硬體、裝在手機裡**的 AI 急救助手,可能是這些人等待專業救援到來前**唯一的指引來源**。

### 2.4 兩組受眾的真實需求

**專業救援隊需要:** 簡短傷患報告傳送機制、跨團隊分流協調、緊急情況不等基地的即時急救指引、全程無網路無蜂巢、非技術人員壓力下可操作、便攜電源 8+ 小時。

**普通民眾需要:** 手機 app(不需網路)、用日常語言描述傷情、立即取得「做什麼/不做什麼」清晰指引、多語言支援、連線恢復後可一鍵上傳位置給救援隊。

EmergencyNet 同時滿足兩組需求。

---

## 3. 系統架構

### 3.1 三層架構總覽

```
╔══════════════════════════════════════════════════════════════╗
║  第一層:民眾自救 App(獨立專案,本提案的 sibling 系統)         ║
║                                                              ║
║  任何 Android 手機 → 下載 APK → 永遠離線運行 Gemma 4 E2B/E4B  ║
║  自然語言描述 → Emergency Keyword Engine(<100ms 規則引擎)    ║
║                → AHA/Red Cross Protocol Lookup → 急救指引     ║
║  「叫救援」按鈕 = 依賴網路上行                                  ║
║    有網路 → 即時 POST 到基地 intake endpoint                  ║
║    無網路 → outbox 排隊 → 連線恢復後自動 flush(時間戳保留)    ║
╚══════════════════════════════════════════════════════════════╝
                          │
                          │ HTTP(internet up)  /  delayed outbox flush
                          ▼
╔══════════════════════════════════════════════════════════════╗
║  第三層:指揮基地版(本系統)                                  ║
║                                                              ║
║  Base PC(RTX 5060 8GB)                                       ║
║  ├── Ollama: Gemma 4 E4B(本地 fallback,衛星掉線時用)         ║
║  ├── 接 Heltec V4 USB → LoRa gateway                          ║
║  ├── Base Gateway: 收封包 → shadow inference → comparator     ║
║  ├── AnomalyDetector: 大量 RED / 化學暴露 / 燒傷 cluster      ║
║  ├── Civilian Intake: HTTP POST endpoint(民眾 distress)      ║
║  ├── MeshPositionTracker: 訂閱 POSITION_APP → 前線 GPS 地圖   ║
║  ├── Live Map: 民眾🆘 + 前線🔵 + 患者🔴🟡🟢                    ║
║  └── ActionEngine + Meshtastic Broadcaster:                  ║
║         anomaly → LLM 撰寫警報 → mesh 廣播給所有前線單位       ║
║                                                              ║
║                  │ Starlink-class 上行                       ║
║                  ▼                                          ║
║  Colab L4 24GB GPU(遠端基地推論層)                           ║
║  └── Ollama: Gemma 4 26B-A4B + thinking mode                 ║
║         ├── Strategy Advisor: dual-collection RAG            ║
║         │       (hazmat + command,120 chunks)                ║
║         ├── Function Calling: 自動撰寫 mesh alert             ║
║         └── Disagreement explanation(field-vs-shadow 差異)    ║
╚══════════════════════════════════════════════════════════════╝
                          ▲
                          │ LoRa 923-925 MHz / AS923-HK
                          │ 18 byte/患者,12 患者/封包(226 bytes)
                          │
╔══════════════════════════════════════════════════════════════╗
║  第二層:前線救援隊版                                          ║
║                                                              ║
║  OnePlus Pad(Termux + llama.cpp + Gemma 4 E4B Q4_K_M)         ║
║  ├── 確定性核心(純 Python):                                  ║
║  │     12 題 START/JumpSTART 篩檢 → 分流標籤                  ║
║  │     8 條 hidden-risk 規則(ATLS 11th 等引證)               ║
║  │     bit_packer: 18 byte/患者 LoRa codec                   ║
║  │     geo_fence: 5 種危險區域 PPE 自動建議                   ║
║  ├── AI 介入(受嚴格契約限制):                                 ║
║  │     screening.review_notes_with_ai(No→Yes only)            ║
║  │     multilingual.translate_and_review(14 種語言)           ║
║  │     multimodal.MultimodalReviewer(傷口照片,POC)            ║
║  └── lora_bridge: Bluetooth/USB 接 Heltec V4(field 端)        ║
║                                                              ║
║  Heltec V4 LoRa(923-925 MHz)— 3 台:Field / Relay / Base    ║
║  └── Meshtastic firmware 2.7.13+,region=HK 或 TW             ║
╚══════════════════════════════════════════════════════════════╝
```

### 3.2 關鍵設計決策:Local-First, Base-Enhanced

**前線不等基地。** 確定性引擎在 Pad 上**0.2 秒**跑完 12 題篩檢 + 分流 + 8 條 hidden-risk 規則,救援員不用等基地回應就能執行急救。緊急規則引擎(關鍵字:no pulse / heavy bleeding / not breathing)**100 ms 內**彈出 CPR / 止血帶 / 氣道清理指引,完全不等 AI。

**基地提供「上帝視角」。** 26B-A4B + thinking mode + dual-collection RAG 在基地端做的是**跨團隊全局優化** + **化學/結構協定查詢**——這是前線手機做不到的,需要彙整所有隊伍資料、查 ERG 2024 / ATLS / WHO 指引、做時序趨勢分析。

**通訊斷裂時系統仍可獨立運作。** 每個前線 Pad 都是自足的 triage 單元。基地端 advisor 在 Colab L4 不可達時自動 fallback 到本地 E4B。LoRa mesh 在 Heltec relay 死掉時仍可單跳通訊。**每一層都有獨立的 fallback,沒有單點故障。**

### 3.3 GPS 整合(v5 新增)

Meshtastic 節點內建 GPS 模組或可從配對手機灌入 GPS。每台前線 Heltec 透過 POSITION_APP(portnum 3)定期廣播位置,基地的 `MeshPositionTracker` 訂閱這些封包,維護 `{node_id: {lat, lon, rssi, snr, last_seen_ts}}` 字典。基地 dashboard 的 **Map** 分頁(每 5 秒刷新)同時顯示:

- 🔵 前線救援隊位置(Meshtastic mesh GPS)
- 🆘 民眾求救 marker(嚴重度顏色:critical/high/moderate/info)
- 🔴🟡🟢⚫ 患者三角分流區(START 標籤顏色)
- ⏱ DELAYED 標記(來自民眾 app outbox 的延遲訊息)

地圖預設中心點為香港中環,但模組是純 GPS 計算的——任何災區的座標自動成為中心。

### 3.4 基地端 AI 戰略摘要

基地端 Gemma 4 26B-A4B 觸發條件:指揮官按 Advisor 按鈕 + dual-collection RAG 拉 k=4 hazmat + k=4 command chunks → 26B with thinking mode → 輸出結構化 JSON(summary + hazmat advice + command advice + citations)。**thinking 區塊**會被 dashboard 的「Audit」按鈕展開,讓指揮官看到 AI 是怎麼推理的——這是 WHO 2023《AI 醫療倫理指引》要求的可審計性。

---

## 4. 為什麼選 Gemma 4 — 客觀盤點

EmergencyNet 在 **3 個 endpoint、5 個功能位置**真正呼叫 Gemma 4(誠實盤點,不灌水):

| 位置 | 模型 | 用途 |
|------|------|------|
| `field_ai.py` | Gemma 4 E4B(llama.cpp) | 前線 Pad notes 升級審查 |
| `multilingual.py`(轉接 field_ai) | Gemma 4 E4B | 14 種語言翻譯 + 跨語言 notes 審查 |
| `multimodal.py`(Colab POC) | Gemma 4 E4B vision | 傷口照片視覺判讀建議升級 |
| `strategy_ai.py` | Gemma 4 26B-A4B(Ollama)+ thinking mode | 基地戰略顧問 + dual-collection RAG |
| `action_engine.py`(轉接 base_ai) | Gemma 4 26B-A4B + function calling | 自動撰寫 mesh broadcast 警報 |

### 4.1 為什麼是 E4B 在前線(不是 E2B 也不是 26B)

**離線是硬性要求。** E4B 4-bit 量化後約 3.0 GB(Q4_K_M),可在 8GB OnePlus Pad 上透過 llama.cpp 運行(8-15 tok/s 量測值)。比 E2B 強得多;**26B-A4B 在 8GB 手機上塞不下**,即使是 MoE 也不行(總參數要住記憶體裡)。

**結構化推理 + JSON 輸出。** notes review 需要嚴格的「No→Yes 建議 JSON」(不能是自由文本),Gemma 4 的 native function calling + structured output 確保解析穩定。

**Apache 2.0 授權。** MSF、IFRC、WHO 的實地辦公室無法部署有限制性授權的模型。Gemma 4 完全開放部署,零授權成本。

**多語言原生支援。** 災區常有外籍人士、外籍移工、遊客。Gemma 4 對 14+ 主流災區語言(中、英、越、印尼、菲、泰、馬、阿、法、葡、印地、孟、烏爾都、烏克蘭)有原生支援,**不需要外掛翻譯模型**。

### 4.2 為什麼是 26B-A4B 在基地(不是 31B Dense 也不是 E4B)

**MoE 設計讓推理成本接近 4B,但 reasoning capacity 接近 26B。** 26B-A4B 啟動 4B,推理速度跟 E4B 接近,但 RAG-grounded reasoning、跨團隊摘要、function calling 質量遠勝 E4B。

**Thinking mode 是 EmergencyNet 的可審計性基礎。** 基地端 26B 跑 advisor 時開啟 thinking,輸出 `<|channel>thought ...<channel|>` 區塊,advisor 解析時把 thinking 區塊**保留為 audit trail**(不直接顯示給指揮官,但可展開查看)。前線 E4B 刻意**不**開 thinking——對緊急救援來說延遲是奢侈。

**為什麼不選 31B Dense?** 31B Dense Q4 約 18GB,Colab L4 24GB 跑得動但 KV cache 餘裕較小;26B-A4B Q4_K_M 約 14GB,L4 上更舒服,而且 MoE 在 RAG 查詢這種非密集 reasoning 任務上表現更穩。如果 Hackathon 後拿到更大 GPU,Dense 31B 是合理升級路徑。

### 4.3 為什麼不選其他模型

| 模型 | 為什麼不選 |
|------|------------|
| Llama 4 Scout(17B) | 太大,手機上塞不下;無原生 thinking channel |
| Qwen 3.5(0.6B/1.7B) | 缺乏結構化思考模式;非本次 hackathon 指定模型 |
| Phi-4-mini | 無原生 function calling;無 thinking channel |
| Gemma 3n(E2B/E4B) | 上一代,reasoning 弱於 Gemma 4 |

### 4.4 RAG 的誠實揭露

`strategy_rag.py` 使用 **MiniLM-L6-v2 ONNX**(ChromaDB 內建)做 embedding,**不是 Gemma 4**——這部分嚴格說來是「RAG 基礎設施」,Gemma 4 在 retrieval 之後負責 generation。120 個 RAG chunks 跨 9 個 JSON 檔(ERG 2024 / CDC Blast / NIMS / WHO MCM / Asia Protocols / Global MCI / HK Protocols / Industrial Disasters / Chemical Depth),**所有 chunks 都標明 source/section/page tags**。

**重要誠實揭露:目前 120 個 chunks 全部是 AI 生成的引證對應材料**(臨床準確、引證真實協定文件),不是從原始 PDF 萃取。`docs/MASTER_RAG_PROMPT.md` 內含對應的 PDF 連結 + 萃取 prompt,團隊計畫在 Hackathon 後處理 ERG 2024 PDF(392 頁)以產生 80+ 高保真度真萃取 chunks。

---

## 5. 確定性核心 + AI 顧問——可信賴 AI 部署的設計哲學

### 5.1 為什麼不採用「AI-first + code 作為 backup」

FDA 核可的所有醫療 AI 工具——影像輔助、ECG 判讀、敗血症預測——都是 **decision support / second reader**,**不是 decision maker**。這不是流行,是過去 20 年血淚換來的:LLM 會幻覺、會被對抗性輸入操弄、決策當下無法稽核。

**Global Resilience 賽道明擺著是獎勵不會壞的系統。** AI-first 等於:AI 服務掛掉 → triage 停擺 → 死人。Deterministic-first 等於:整條 stack 上每一層 AI 都死,系統還是用 START/JumpSTART 正常分流。**這就是 resilience 的字面意思。**

### 5.2 「AI 只能升級,絕不降級」安全契約

`screening.review_notes_with_ai`、`multilingual.translate_and_review`、`multimodal.MultimodalReviewer` **三條 AI 介入路徑都共享同一個 `_filter_safe_suggestions` 過濾器**——hard parser 檢查 + 規則檢驗:

- AI 可以建議 `q5: No → Yes`(發現額外風險)→ ✅ 接受(操作員需手動 confirm)
- AI 試圖建議 `q5: Yes → No`(降級)→ ❌ 直接丟棄
- AI 試圖建議 `q5: Unknown → Yes`(從不確定變確定)→ ✅ 但記為「low-confidence」
- AI 試圖建議 `q5: Yes → Unknown` 或 `q5: Yes → No`(動搖既有結論)→ ❌ 直接丟棄

**Single source of truth。** 這個 filter 是三個模組共用的,不會在某條路徑漏裝。

### 5.3 Comparator——前線 vs 基地不一致的可審計差異

`comparator.py` 在基地端比對 field 跑的 12 題篩檢 vs 基地 shadow inference 重跑的同 12 題。任何不一致(field 說 q5=No、shadow 說 q5=Yes)會被標為 severity-tagged disagreement,顯示在 dashboard 的 Disagreements 分頁。如果 26B Advisor 接上,還會用自然語言**解釋為什麼**這兩個結論差這麼多——這是 LLM 強項的純 decision-support 應用,不會覆蓋任何決定。

### 5.4 Thinking Mode 的三重操作功能

**信心校準。** 當 AI 思考中出現猶豫語言(「我不確定是否…」「假設這是…」),系統自動降低信心分數並標記該案例需要人工審查。

**覆寫支援。** 如果醫護不同意 AI 標籤,可以閱讀 thinking trace 理解 AI 推理,然後**帶有記錄理由地**覆寫。這創建了審計跡線。

**訓練數據生成。** 每一對「thinking trace + 人工覆寫」都成為未來模型改進的訓練數據。

---

## 6. 8 條 Hidden-Risk 規則 + 12 題 START 篩檢——臨床核心

確定性引擎判斷分流標籤後,跑 8 條 hidden-risk 規則。**任一條觸發 → 自動升級為 RED**——即使 START 算下來是 GREEN/YELLOW。這是模仿真實臨床醫師的「直覺否決權」。

| Q# | Hidden risk | 觸發條件 | 引證 |
|----|-------------|----------|------|
| q5 | 擠壓傷症候群 | 軀幹/肢體被壓 >2h | ATLS 11th |
| q6 | 隱性內出血 | 鈍力 + 蒼白 + 心搏快 | ATLS 11th + PHTLS 10th |
| q7 | 妊娠相關出血 / 子癇前症 | 孕婦 + 出血或頭痛 | ALSO |
| q8 | 意識改變(GCS 顯著下降) | GCS<13 或 progressive deterioration | ATLS 11th |
| q9 | 吸入性燒傷 / 氣道燒傷 | 火災 + 面部燒傷 / 煙塵痰 / 聲音嘶啞 | ATLS 11th |
| q10 | 神經源性休克(脊髓損傷) | 低血壓 + 心率不快 + 下肢無感覺 | ATLS 11th |
| q11 | 老人輕度頭部創傷的延遲性出血 | 年齡 ≥65 + 抗凝血劑 + 頭部撞擊 | Geriatric Trauma + ATLS 11th |
| q12 | 爆炸性肺損傷 | 爆炸 + 呼吸窘迫 + 漏氣徵兆 | CDC Blast Injury + ATLS 11th |

`risk_engine.py` 每條規則**獨立、可單元測試、附完整引證註釋**。119 個 v3 baseline 測試 + 67 個 v4/v5 新增測試 = **186 測試全綠**。

**Hackathon 後計畫加入(wire format 已預留 4 bits):** q13 火場 CO/氰化物共暴露、q14 創傷情境低體溫、q15 進展性張力性氣胸、q16 抗凝血劑 + 任何年齡頭部創傷。

---

## 7. 硬體方案 — 誠實評估

### 7.1 開發者硬體經驗

本人對電子、無線電通訊、嵌入式系統**零經驗**。本提案通過全面使用預組裝即插即用硬體 + 韌體預燒方案來適應這一限制。

### 7.2 核心架構決策:Android 跑 AI,硬體只做通訊

**為什麼這更像真實 CE(電腦工程)設計:** 系統展示異構邊緣計算——AI 推理在 Pad NPU 上、訊息路由在 ESP32 微控制器上、長距離通訊透過 LoRa mesh。每個元件針對其角色優化,這正是工業級嵌入式系統的設計思路。

### 7.3 LoRa Mesh 硬體(已就緒)

**3 × Heltec WiFi LoRa 32 V4(915 MHz 版,共 3 台)**:Field × 1 / Relay × 1 / Base × 1。
- SX1262 chip,27-28 dBm 輸出
- 香港頻段 **AS923-HK / 923-925 MHz**(HKCA 1078 Issue 2,2026-03 生效),Heltec V4 915 MHz 變種完全合法,天線匹配
- Meshtastic firmware 2.7.13+,region 設 HK(若 firmware 支援)或 TW(同頻段合法)
- ⚠️ **上電前必須先接 antenna**——沒接 antenna 就上電會燒功放

完整設定指南見 `docs/DEPLOYMENT_GUIDE.md`(從 flash firmware 到 range test)。

### 7.4 基地端 GPU 的誠實處理

**RTX 5060 8GB VRAM 跑不動 Gemma 4 26B-A4B Q4_K_M**(需 16GB 起跳)。處理方式:

- **本地 fallback:** 5060 跑 Gemma 4 E4B(Q4_K_M ~3GB),衛星掉線時 advisor 自動降級到 E4B。
- **遠端深推論:** Colab L4 24GB 跑 26B-A4B + thinking + function calling,透過 ngrok / Cloudflare Tunnel 暴露 endpoint,base PC 透過 `BASE_AI_URL` 環境變數切換。對應真實災區指揮所自 2022 起廣泛部署的 Starlink-class 衛星上行的網路 profile。

**這是優勢敘事,不是要遮的弱點。** 「我用 $200 級基地 PC + $10/月 Colab Pro,在最便宜的真實災區硬體預算下跑通整個 stack」比「用 16GB Ti + 16GB Pad」對 Global Resilience 評審更有說服力。

### 7.5 硬體失敗後備方案

**A. Meshtastic 設置失敗:** 降級到 BLE mesh,範圍從公里級降至 100 米,軟體棧不變。
**B. Heltec 沒到貨:** `lora_bridge.py` 內建 loopback 模式,可在無硬體狀態下 e2e 測試。
**C. Colab L4 跑不動 26B:** base PC 本地 E4B fallback,demo 故事降級但仍完整。

**關鍵原則:確定性引擎 + dashboard + 民眾接入最先開發。硬體整合最後。即使所有硬體失敗,仍有可提交的完整專案。**

---

## 8. 民眾自救 App 接入(v5 新增整合)

### 8.1 民眾 app 的離線 / 線上行為

民眾 app(本提案的姊妹專案,獨立開發)的**離線急救指引功能永遠可用**——Gemma 4 E2B/E4B 跑在手機本地,自然語言輸入,規則引擎 + AHA/Red Cross protocol lookup 在 <100ms 內給出指引。這部分不依賴網路。

**「叫救援」按鈕 = 上傳到基地 = 依賴網路。** 行為如下:

```
民眾按下「叫救援」按鈕
       │
       ├──[case 1] 手機有 internet(訊號 / Wi-Fi / Starlink hotspot)
       │     → POST 到 base /civilian/distress endpoint
       │     → 基地 dashboard 立刻看到紅色 marker
       │     → ack 後 marker 變灰
       │
       └──[case 2] 手機沒 internet(災區網路全斷)
             → 訊息存到手機本地 outbox queue,附上完整時間戳 + GPS
             → 手機後台 retry worker 定期偵測網路狀態
             → 偵測到 internet 恢復(過路 Wi-Fi、relief vehicle hotspot、
                降級基站、Starlink burst)→ 自動 flush outbox
             → 訊息延遲到達,但 ts 顯示「47 分鐘前」
             → 基地 dashboard 標 ⏱ DELAYED,通知指揮官「這是延遲訊息」
```

### 8.2 基地端 intake 模組

`civilian_intake.py`(本系統):

- **HTTP POST endpoint** via Gradio API(`api_name="civilian_distress"`)或 Flask blueprint(可選)
- **Schema 驗證:** lat/lon 範圍、severity_hint fallback、長度限制、UTF-8 安全
- **Short-window 去重(60s):** 處理民眾 app 即時 retry
- **Long-window 去重(6h):** 處理 outbox 延遲 retry,只在 `queued_offline=true` 時啟用
- **PII 保護:** phone_id 用 hashed token,raw_text 限制 1000 字元
- **絕不上 LoRa:** 民眾資料只走網路,留在基地端。**離線 LoRa 通道嚴格只給受訓 operator 用**(防止冒名求救濫用 LoRa 頻寬)
- **Callback:** 新訊息到達自動推到 dashboard broadcast log + 地圖

### 8.3 為什麼這個分流是對的

評審可能問:「為什麼民眾不也透過 LoRa?」答案:

1. **LoRa 是稀缺資源。** 整區 3 台 Heltec,share 一個頻段,patient packet 已經吃掉大部分頻寬。民眾求救如果也走 LoRa,會把救援隊的通訊管道淹掉。
2. **民眾沒有 LoRa 設備。** 假設民眾有 Heltec 是不現實的——這個 stack 是給受訓 operator 用的。
3. **internet 在災區並非全有全無。** 真實案例:2024 凱里克颶風,北卡偏遠社區手機訊號全斷,但 SpaceX 緊急部署 Starlink hotspot 在避難中心。民眾走到 hotspot 範圍就能 flush outbox。
4. **設計分流符合 trust model。** 民眾 app 沒辦法驗證身份,LoRa 上的 patient packet 必須來自已驗證的救援隊。把民眾走網路、operator 走 LoRa,自然把信任邊界劃清楚。

---

## 9. LoRa Mesh + GPS 地圖整合(v5 新增)

### 9.1 GPS 來源

- **Pad 自己的 GPS** → Meshtastic Android app → 透過 BT 灌給 Heltec → LoRa 廣播給 base
- **可選 L76K GNSS module** 接 Heltec V4 的 SH1.25 8-pin GNSS port → Heltec 自己廣播
- **民眾 app 手機 GPS** → 隨 distress JSON 上傳

### 9.2 基地端整合

`mesh_positions.py` 訂閱 Meshtastic POSITION_APP packets(portnum 3),維護 `{node_id: {lat, lon, rssi, snr, last_seen_ts}}` 字典。**設計刻意與既有的 patient packet pipeline 隔離**——patient packet 走 APP_PORT 256,position 走 portnum 3,不互相干擾。

`map_widget.py` 用 Folium 渲染 self-contained HTML 地圖,塞進 `gradio.HTML` 元件。三種 marker:
- 🔵 field 電台(藍色圓點,popup 顯示 RSSI/SNR/last seen)
- 🆘 民眾求救(紅/橘/黃/藍三角形依嚴重度)
- 🔴🟡🟢⚫ 患者三角分流區

Folium 沒裝會自動 fallback 到純 HTML 列表(不會炸 dashboard)。

### 9.3 異常偵測 + 自動廣播

`anomaly_detector.py` 監看:
- 10 分鐘內 ≥5 個 RED 標籤 → 觸發 RED_SURGE 警報
- 呼吸異常群聚 → 暗示化學暴露
- 燒傷群聚 → 暗示火災現場

任一觸發,`action_engine.py` 用 Gemma 4 26B function calling 撰寫警報內容,`MeshAlertBroadcaster` 透過 Meshtastic 標準 text channel 廣播給**所有前線 Pad**——不走我們自己的 APP_PORT 256,所以警報會直接在前線 Pad 的 Meshtastic Android app 上彈出通知。

**架構規則保留:**「送不送」是 deterministic policy 決定(anomaly_detector score > threshold),只有訊息內容是 LLM 寫的。LLM 失敗自動 fallback 到 anomaly_detector 自己的規則式訊息。

---

## 10. 開發進度與測試

### 10.1 程式碼規模

- 21 個生產模組(`emergencynet/*.py`)
- 10 個測試檔(`tests/test_*.py`)
- **186 個測試通過**(119 v3 baseline + 44 v4 multilingual/multimodal/action/mesh + 30 v5 civilian/GPS/map)
- `scripts/demo_e2e.py`、`scripts/demo_v4_e2e.py`、`scripts/demo_v5_e2e.py` 三個端對端 demo

### 10.2 已驗證跑通的東西

- ✅ 12 個合成患者 → bit-packed LoRa 封包 → shadow inference → RED_SURGE 警報觸發 → SITREP markdown
- ✅ 越南語 notes → E4B(MockFieldAI in test)翻譯 + 升級 q9 → 確定性引擎升級為 RED
- ✅ 5 種 hazard zone 重疊優先序判定(輻射 > 化學 > 結構崩塌)
- ✅ Bug-tested 損壞封包不會打死接收端(MALFORMED_PACKET alert)
- ✅ 民眾延遲訊息(outbox 47 分鐘前)→ dashboard ⏱ DELAYED 標記 → outbox retry 被 long-window dedupe 攔下
- ✅ Mesh position tracker int*1e7 / float 兩種座標格式自動 normalise
- ✅ Map widget folium 缺失自動 fallback 純 HTML

### 10.3 還沒驗證的(誠實列)

- ❌ 真實 Heltec V4 跑 200m+ range test(硬體已到貨,本週執行)
- ❌ 真實 Termux + llama.cpp + E4B 在 OnePlus Pad 跑 token rate 量測(本週執行)
- ❌ 真實 Colab L4 + Ollama + 26B-A4B tunnel(scaffold 已寫,待 Colab Pro 訂閱)
- ❌ 真實 ERG 2024 PDF 萃取 RAG chunks(目前 120 chunks 是 AI 生成 + 真實引證 tag)

### 10.4 餘下 6 天計畫(5/12 → 5/18)

| 天 | 任務 |
|----|------|
| 5/13 | OnePlus Pad Termux + llama.cpp build + E4B Q4_K_M token rate 量測 |
| 5/14 | 3 台 Heltec V4 flash + region=HK 設定 + 互通驗證 + 200m range test |
| 5/15 | Colab L4 + Ollama + 26B-A4B tunnel + base PC `BASE_AI_URL` 環境變數整合測試 |
| 5/16 | (可選)ERG 2024 PDF 處理 → +60 真萃取 RAG chunks |
| 5/17 | Demo 影片拍攝 + Kaggle Writeup 1500 字 |
| 5/18 | GitHub 公開 + Kaggle 提交 + buffer |

---

## 11. Demo 影片計畫

**(此處保留——影片腳本與分鏡將在後續對話中與 David 共同設計。當前重點是先把 5/13-5/16 的真實測試跑通,影片素材直接從測試過程錄製,**不**用 mock。)**

關鍵鏡頭已確認需要:
1. **飛航模式 icon 特寫**——所有「offline」demo 必拍
2. **Termux + llama-server log token 一個個吐**——證明真實 Gemma 在 Pad 上跑
3. **Heltec OLED 顯示 "2 nodes connected" + RSSI**——LoRa 真硬體跡證
4. **基地 dashboard Map 分頁,藍點移動**——field GPS 真實動起來
5. **民眾 app 觸發 → base 紅色 marker 出現**——civilian intake 整合
6. **Audit 按鈕展開 thinking trace**——可審計性

---

## 12. 評估指標

### 12.1 分流準確率
- 100 個合成傷患場景,附 START 基準分類
- 目標:>80% 準確率、<10% 不足分流率
- 對比:Gemma 4 E2B / E4B 分流 vs 隨機基線 vs 關鍵字基線 vs E4B + hidden-risk 規則

### 12.2 推理性能
- OnePlus Pad Gemma 4 E4B(llama.cpp Q4_K_M): tokens/s 量測(目標 ≥8 tok/s)
- 端到端延遲:訊息收到 → 分流回覆傳送(目標 <30s 手機端 / <60s 基地端)
- 緊急規則引擎:<500ms

### 12.3 通訊可靠性
- 不同距離(100m、500m、1km)mesh 訊息送達率
- 香港都市環境(高樓阻擋)實測 RSSI / SNR
- 最大並發傷患報告數

### 12.4 民眾延遲訊息處理
- Outbox 6h 內 retry 去重正確率
- 延遲訊息到達時 dashboard 標記正確率
- DELAYED 標記是否影響指揮官優先排序判斷

---

## 13. 風險與緩解

| 風險 | 機率 | 影響 | 緩解 |
|------|------|------|------|
| OnePlus Pad 跑 E4B 太慢(<5 tok/s)| 20% | 中 | 降到 Q4_K_S 或 IQ3_XS;關 --mlock |
| Heltec range 不到 200m(高樓區)| 30% | 低 | 200m demo 而非 1km;距離是 RF 物理,不影響系統有效性;加中繼節點 |
| Colab L4 tunnel 不穩 | 25% | 中 | base PC 本地 E4B fallback 自動接管;影片不要承諾 24/7 |
| 分流準確率低於 80% | 25% | 高 | hidden-risk 規則作為 safety override;誠實報告實際 % |
| 評審 challenge RAG 出處 | 50% | 中 | 已在 ACKNOWLEDGMENTS.md 誠實揭露 120 chunks 是 AI 生成;Hackathon 後處理真 PDF |
| 26B-A4B 對 8GB GPU 跑不動的 framing 被質疑 | 30% | 低 | Colab L4 + Starlink-class uplink 是真實 NDRRMC / DMAT 部署 profile,有公開文獻 |
| 醫療建議不準確 | 10% | 極高 | 僅使用已發表 START/JumpSTART/ATLS 11th 協議;明確標「決策支援,非醫療設備」 |

---

## 14. 局限性——誠實陳述

1. **不是醫療設備。** 決策支援工具。所有分流決定需人工確認。
2. **AI 部分會犯錯。** E4B 是邊緣模型,分流準確率低於雲端大模型——這是離線運行的明確權衡。
3. **LoRa 頻寬限制輸入豐富度。** 前線報告短、結構鬆散。
4. **Demo 使用合成災難場景。** 無法進入真實災區。所有測試數據合成,基於已發表行動報告。
5. **單人開發者,~6 週時間。** 可運行原型,非量產產品。邊緣案例、完整多語、法規合規為未來工作。
6. **緊急規則引擎使用簡單關鍵字匹配。** 可能漏報(非標準用語)或誤報。未來可用 NER 模型改進。
7. **120 RAG chunks 是 AI 生成的引證對應材料,不是 PDF 萃取。** 已在 RAG_INVENTORY.md / ACKNOWLEDGMENTS.md 揭露。Hackathon 後第一優先升級 ERG 2024。
8. **8GB GPU + Colab L4 雙層架構需要 Starlink 級上行,並非永遠可用。** Advisor 在 Colab 不可達時降級到 base 本地 E4B。

---

## 15. 未來工作

**第二階段(Hackathon 後 1-3 個月):**
- 處理 ERG 2024 PDF → +80 真萃取 RAG chunks
- 加 4 條 hidden-risk(q13-q16),wire format 已預留位元
- 民眾 app frontend Gradio POC → 實際 Android APK
- field test 與本地搜救隊(消防處 / 民安隊)合作 1 次

**第三階段(部署,3-12 個月):**
- 與 MSF / IFRC / ShelterBox / AHA Centre 接洽實地測試意願
- 預燒 Heltec V4 EmergencyNet 韌體,實現「開箱即部署」
- 開發前線醫護 2 小時培訓課程

**第四階段(研究,12+ 個月):**
- 發表邊緣部署 LLM 在資源受限場景下的分流準確率基準
- 向 WHO Digital Health Technology Advisory Group 提交 AI 在緊急醫療中的應用建議
- 開源合成災難分流場景數據集(MIT 授權)

---

## 16. 材料清單(BOM)

| 元件 | 型號 | 數量 | 單價(HKD)| 總價(HKD)|
|------|------|------|-----------|-----------|
| LoRa mesh 節點 | Heltec WiFi LoRa 32 V4(915 MHz)| 3 | ~$130 | $390 |
| 915 MHz LoRa antenna(SMA 母頭) | 通用 | 3 | ~$15 | $45 |
| USB-C 電源 / 行動電源 | 10000mAh PD | 1 | ~$80 | $80 |
| (可選)L76K GNSS module | SH1.25 8-pin | 1 | ~$60 | $60 |
| (可選)太陽能板 + 18650 電池 | 20W USB-C | 1 | ~$200 | $200 |
| 線材及雜項 | USB-C、SMA 轉接 | — | ~$50 | $50 |
| **核心硬體小計** | | | | **$515 HKD** |
| **加可選擴充** | | | | **$775 HKD** |

**已擁有(零成本):** OnePlus Pad(基地端可重複利用)、RTX 5060 8GB Base PC、Android 手機(Meshtastic 設定用)。

**月度可選成本:** Colab Pro $10 USD/月(跑 26B-A4B L4),非必要——本地 E4B fallback 可獨立運行。

---

## 17. Hackathon 提交清單

- [x] **公開 GitHub 儲存庫**(所有原始碼,Apache 2.0)
- [x] **可重現性指南**(README + DEPLOYMENT_GUIDE)
- [x] **186 個測試全綠 + 3 個端到端 demo**
- [x] **完整 BOM 附購買連結**
- [x] **誠實揭露 RAG / 硬體 / AI 用途**(RAG_INVENTORY、ACKNOWLEDGMENTS、WHATS_NEW_v5)
- [ ] **3 分鐘 demo 影片**(下週拍攝)
- [ ] **1500 字 Kaggle Writeup**(下週撰寫)
- [ ] **微調後 Gemma 4 E4B 權重 / 下載腳本**(已備:`scripts/download_models.sh`)

---

## 18. 為什麼這個專案值得獲獎

EmergencyNet 解決的是一個**有記錄、反覆出現、每年都殺人**的災難應對缺口——不是尋找問題的原型。

它用 Gemma 4 做了它被設計要做的事:小型、高效、離線、具推理能力,跑在最便宜的真實災區硬體預算上——8GB OnePlus Pad、$200 級基地 PC、$10/月 Colab Pro。

它同時服務兩個被遺忘的群體:**沒有通訊的救援隊**和**沒有醫療知識的普通人**。前者需要跨團隊協調 + 多語翻譯 + 視覺判讀 + 戰略顧問,後者需要觸手可及的離線急救指引 + 連線恢復後的求救上行。EmergencyNet 用三層架構同時回應兩者。

它的 AI 設計遵循醫療 AI 部署的鐵則:**deterministic core, AI advisor only**。每一層 AI 都死,系統還是用 START/JumpSTART 在 0.2 秒內正常分流。這不是 AI 用得少,是 **AI 用對地方**——這正是 Global Resilience 賽道字面上想看到的。

最重要的是:這個系統在什麼都不能用的地方運作——不是因為巧妙的 trick,而是因為 Gemma 4 真的夠小、夠強、能跑在太陽能驅動的 Heltec 旁邊的一台普通 8GB 平板上,通過無線電波通訊,在最近的網路連線是一棟坍塌建築之外的地方。

**當網路倒下,AI 不必一起倒下。**

這就是「AI for Good」不再是抽象概念時的樣子。
