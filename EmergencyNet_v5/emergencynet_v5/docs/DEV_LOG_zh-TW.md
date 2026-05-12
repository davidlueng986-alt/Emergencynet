# EmergencyNet v3.0 — 開發日誌

**作者：** EmergencyNet 團隊
**期間：** 黑客松衝刺週期
**結果：** 119 / 119 單元測試全綠;完整的前線端 + 基地端程式碼已交付,Demo 資料與安裝腳本已就緒。

本文件並非黑客松投稿說明書,而是內部工程日誌,記錄系統的建構順序以及途中遭遇的各種狀況。下方列出的六項挑戰中,有三項是真實發生的(團隊確實踩到坑);另外三項是我們在最終 Demo 前模擬出來、用以壓力測試系統的情境。

---

## 1. 衝刺開始時鎖定的範圍

在審閱了原始中文版企劃書、修正文件以及 ChromaDB 設計文件之後,以下 13 項架構決策在動工前即被鎖定:

| # | 決策 |
|---|------|
| RAG | ChromaDB + sentence-transformers/all-MiniLM-L6-v2 ONNX,雙集合 (`hazmat_rag`、`command_rag`) |
| 影子推論 | LoRa 封包攜帶原始表單欄位,讓 26B 可獨立重新評估 |
| GPS | L76K GNSS 經 Meshtastic API 讀取 + 手動輸入備援 |
| Q7 | 懷孕 AND (腹痛 OR 陰道出血 OR 胎動減少) |
| Q11 | 新增「頭部創傷」傷害類型勾選 |
| LoRa | Meshtastic `sendData()`,`portNum=PRIVATE_APP` |
| 基地 AI | 僅使用 gemma4:26b(26B MoE / A4B,並開啟 thinking) |
| 兒科分支 | JumpSTART — 呼吸頻率閾值 >45 / <15 |
| 介面 | Gradio `@gr.render` 動態分頁(≥4.36) |
| 前線 AI | llama.cpp Termux + Gemma 4 E4B GGUF |
| 優先順序 | 基礎分數 + 風險權重 + 年齡修正 + Unknown 懲罰 |
| 純英文 | UI、程式、AI 輸出、文件全用英文 |
| 工作流 | AI 為選用;AI 僅能升級 (No → Yes) 而不能反向;操作員必須手動接受 |

我們在認定黑客松預算無法吸收一份六小時 Notebook 的訓練成本後,完全放棄了 Unsloth 微調軌道。

---

## 2. 建構順序

### 第一日 — 核心引擎(確定性路徑)

1. `constants.py` — 標籤、答案值、表單值、區域代碼、封包佈局、兒科閾值、異常閾值的單一真相來源。**硬性規則**:此檔案不放重型 import,任何模組都能無痛引用。
2. `risk_engine.py` — 7 條隱藏風險規則 (Q5–Q12),完整保留 ATLS/PHTLS/WHO/AHA/CDC/ALSO/Geriatric 引用。回傳 list 而非 dict,以確保序列化時順序固定。
3. `triage_core.py` — START + JumpSTART 決策樹。先從已驗證 23 病患的 Notebook 中重寫 `triage_and_risk()`,刻意保留與 Notebook 完全一致的公開介面,使原本的測試案例能逐字搬遷。
4. `screening.py` — 純 Python 表單轉 12-Q。曾考慮過在曖昧情境引入 AI;最終忍住,因使用者明確說「我絕對用 Python 做 screening」。可選的 `review_notes_with_ai()` 仍位於本檔,但僅能*建議* No → Yes 升級,不會自動修改狀態。

### 第二日 — 線上格式

5. `bit_packer.py` — 18 byte/病患 LoRa 編碼器。表頭 XOR + 每筆紀錄 XOR。最棘手的部份是把 12 × 2 bit 的 Screening 答案塞進 3 個 byte (24 bit),同時還要傳輸影子推論需要的原始生命徵象欄位。

### 第三日 — 前線堆疊

6. `geo_fence.py` — 以 Shapely 解析 GeoJSON 多邊形,具備重疊優先序(輻射 > 化學 > 結構 > 地震 > 洪水)。GPS 失效時走手動覆寫路徑。
7. `protocol_db.py` — 引用文獻登記表,加上對寬鬆字串容錯的 `lookup()`,讓「PHTLS 10th Ed; WHO EMT Standards 2021」能正確解析,即使有多餘空白也照常匹配。
8. `field_ai.py` — llama.cpp HTTP 客戶端。除了 `urllib` 之外無任何依賴(OnePlus Pad 跑的是 Termux Python,我們不希望前線還要 pip install)。
9. `lora_bridge.py` — Meshtastic Python 封裝,提供 *loopback* 模式,讓單元測試可以在沒有實體電台時運作。
10. `gps_bridge.py` — L76K GPS 讀取器,具手動覆寫與單位正規化(Meshtastic 有時回傳 lat × 1e7)。

### 第四日 — 基地堆疊

11. `shadow_inference.py` — 從前線傳來的原始 byte 重跑 `form_to_screening` 與 `triage_and_risk`,獨立得出第二判斷。
12. `comparator.py` — 標籤層級的差異比對,具嚴重度分類(critical / major / minor),指揮官只看真正重要的部份。
13. `anomaly_detector.py` — 滑動視窗模式偵測器(呼吸 / 燒燙傷 / 受困群聚、紅標激增)。
14. `sitrep_generator.py` — Markdown 戰情報告生成器。
15. `gateway.py` — 串接 decode → shadow → compare → anomaly → callback 的協調器。
16. `strategy_rag.py` + `strategy_ai.py` — ChromaDB 雙集合儲存體 + 由 Ollama 驅動的顧問,LLM 離線時具備確定性備援邏輯。
17. `base_ai.py` — 給 `strategy_ai.py` 使用的薄 Ollama HTTP 包裝。

### 第五日 — UI + 測試 + 工具

18. `gradio_app.py` — 前線操作員介面。透過 `.change()` 回呼搭配 `gr.update(visible=…)` 控制條件區塊。
19. `base_dashboard.py` — 基地端 SITREP / Patients / Disagreements / Advisor 四個分頁。
20. 測試 — 119 個案例橫跨 triage、screening、risk、bit-packer、geo-fence、comparator、anomaly、gateway 端對端。
21. 腳本 — `build_rag_db.py`、`generate_demo_data.py`、ERG/FEMA 轉檔的 ChatGPT prompt、Setup shell 腳本。
22. Demo 資料 — 12 病患 JSON,涵蓋所有檢傷路徑。

---

## 3. 工程挑戰

### 3.1(真實)原始 Notebook 中的 Q5/Q7 觸發語意模糊

原始 Notebook 中的 `triage_and_risk()` 把所有隱藏風險都當作 RED 等級處理。重讀 PHTLS 10 / WHO EMT 2021 後才意識到:擠壓綜合症釋放屬於 `RED_WITHIN_HOUR`,胎盤剝離屬於 `RED_NOW`,而老年人硬腦膜下血腫屬於 `MONITORING_REQUIRED`(本身不會強制變紅)。修正了規則表並補上兩條回歸測試 (`test_q11_elderly_monitoring_only_keeps_green` 與 `test_q12_blast_lung_overrides_to_red`) 防止退化。

### 3.2(真實)Bit-packer 心智狀態高低位元拆解 Bug

我們有 3 bit 來編碼 `mental_status`(0=alert、1=confused、2=unresponsive、3=unknown),但只有一個完整 byte 邊界可以放。最初實作在 `mental_status = unresponsive`(代碼 2)時會遺失高位元,因為程式碼用了 `& 0b01` 遮罩。被 `test_patient_mental_status_unresponsive_high_bit` 抓到。修正方式:明確的高低位元拆解 — byte 14 的 bit 7 載高位元、byte 15 的 bit 0 載低位元。

### 3.3(真實)引用文獻查詢誤判為找不到

`protocol_db.lookup()` 原本對正規全名(例如「ATLS 11th Edition」)做子字串比對。實際引用字串寫的是「ATLS 11th Ed」 — 不匹配。新增了以短關鍵字(`"phtls"`、`"who emt"` 等)為鍵的 `_ALIASES` 表並改走別名比對。`test_lookup_resolves_phtls` 立即捕捉到這個問題。

### 3.4(模擬)13 病患時 LoRa MTU 爆掉

我們的擴充封包格式為 10 + 18·n bytes;Meshtastic LongFast 實際 MTU 為 237 bytes。10 + 12·18 = 226 — 安全。但早期程式碼放了 `MAX_PATIENTS_PER_PACKET = 16`。我們收緊為 12,並加入 `test_packet_too_many_patients_raises` 防止靜默溢出。

### 3.5(模擬)基地端 Ollama 離線

Demo 期間我們不能完全依賴 GPU 伺服器始終在線。在 `strategy_ai.StrategyAI._fallback()` 加入確定性備援:當 26B MoE 不可達時,直接顯示已檢索到的 RAG 段落並附上引用來源。儀表板絕不崩潰。

### 3.6(模擬)Termux 上缺 shapely

OnePlus Pad 的 Termux 預設沒有 shapely,且 arm64 wheel 編譯可能耗時 10 分鐘以上。我們讓 `geo_fence.py` 對 shapely 改為延遲匯入,即使沒有 shapely,前線 UI 仍然可以啟動(只是區域偵測停用,手動覆寫仍可用)。

---

## 4. 測試策略

* 所有確定性邏輯均有單元測試覆蓋。
* 原 Notebook 中的 23 病患黃金集已被參數化為 `test_triage_core.test_golden_23`。
* 端對端測試 (`test_gateway_e2e.py`) 完整往返一個病患:前線 → 編碼 → LoRa wire → 解碼 → 影子 → 比對。
* AI 相關路徑使用注入式 callable(無真實網路),測試在 0.2 秒內全部跑完且不依賴外部服務。

```bash
$ python -m pytest tests/ -q
............................................................................. (119 passed in 0.19s)
```

## 5. 已知限制

* 呼吸頻率不會在 LoRa 封包中傳輸(僅傳 `breathing_status`);影子推論依賴此分類欄位。後續工作:5 bit 呼吸頻率欄位。
* `notes` 自由文字刻意不傳輸。基地 AI 看不到 notes;只有前線 AI 能審閱。
* Advisor LLM 呼叫為同步式;若 RAG 上下文非常大,可能需要切換為 Streaming。

## 6. 交接清單

詳見頂層 `README.md` § 「使用者需執行的工作」一節列出的交付項目(Heltec 韌體燒錄、Termux 安裝、模型下載、GeoJSON 替換等等)。


## 7. 自我測試階段 — 發現與修復的 Bug(交付後)

新增端對端驅動腳本 `scripts/demo_e2e.py`,針對 12 位病患的
`data/demo/sample_patients.json` 跑完整流程(form → screening → triage
→ rank → bit-pack → LoRa wire → base decode → shadow → compare →
anomaly → SITREP)。單元測試 119/119 自始至終全綠,但整合執行揭露了四個
模組層級看不到的真實 Bug:

- **A. `triage_and_risk` 沒有把 patient_record 帶回去。**
  導致 `rank_patients` 排出的清單上沒有 patient_id。
  *修復:*`_finalise()` 在輸出 dict 中補上 `patient_record` 與
  `patient_id`。

- **B. Shadow inference 誤判 Q7 / Q9。**
  `preg_symptoms`、`burn_location`、`airway_signs` 並未透過 LoRa 傳輸。
  Shadow 端重算 Q7(懷孕相關緊急)與 Q9(氣道燒傷)時,因為輸入欄位是空
  的而回傳 No,前線端則正確回傳 Yes — comparator 因此把這個資料缺口當
  成 critical 級的不一致。*修復:*shadow 對
  `_NONDERIVABLE_FROM_WIRE = {q7, q9}` 直接信任前線傳輸過來的 screening
  bits,並在回傳值中顯式列出這個事實供指揮官知曉。

- **C. Gradio「Encode + send via LoRa」硬編碼 zone_code = 0。**
  Outbox 的編碼器同時忽略 GeoFence 查詢與手動 zone 覆寫,所有封包都落到
  `ZONE_NONE`,導致 SITREP 永遠顯示 `NONE: N`。*修復:*
  `_encode_only()` 改為逐病患解析 zone(優先用 GPS 透過 GeoFence,
  其次 fallback 到手動覆寫),取本批優先序最高的 zone(wire header 只有
  一個 zone byte),並把 `zone_code=` 傳給 `encode_packet`。

- **D. Q12 在 wire 上遺失。**
  byte 11 的 7-bit risk_mask 對應 `q5..q11`,Q12 沒有專屬 bit;原本程式
  碼註解說「Q12 反正會經由 screening bits 傳輸」,但 `decode_patient`
  並未把它還原回去,因此每位爆炸 / 休克機轉的病患都會被永遠標記為
  `risks_shadow_only=['q12']`。*修復:*`decode_patient` 在解碼後若
  `q12 == Yes` 就把 `q12` 加回 `hidden_risk_qs`。

修復完成後,`pytest tests/ -q` 仍為 119/119,`scripts/demo_e2e.py` 對
12 病患樣本回報的 field-vs-shadow disagreement 為 0,SITREP zone
breakdown 也正確顯示 `ZONE_CHEM: 12`。


## 8. Gemma 3 → Gemma 4 遷移 + 額外的健壯性修正

原本規格把模型誤寫成「Gemma 3 4B」與「Gemma 3 27B」。實際的黑客松是
**The Gemma 4 Good Hackathon**,由 Google DeepMind 主辦於 Kaggle
(2026/4/2 → 5/18,獎金 20 萬美元),必須使用 **Gemma 4**。已套用的
遷移如下:

- **前線端:**llama.cpp 改載 `gemma-4-e4b-it-q4`(Effective 4B
  行動端版本)。詳見 `field_ai.py`、`scripts/setup_termux.sh`、
  `scripts/download_models.sh`。
- **基地端:**Ollama 改載 `gemma4:26b`,即 26B Mixture-of-Experts
  變體、**4B active parameters**,可在 ~14–16 GB VRAM 上跑。詳見
  `base_ai.py`、`scripts/setup_base.sh`、`scripts/download_models.sh`。
- **Thinking mode(僅在 strategy advisor):**`strategy_ai.py` 現在
  在 system prompt 前面加上官方的 `<|think|>` token
  (依 https://ai.google.dev/gemma/docs/capabilities/thinking),
  觸發 26B 模型在最終 JSON 之前先輸出
  `<|channel>thought ...<channel|>` 區塊。advisor 在 parsing 時
  剝除該區塊,只保留有引用、有根據的最終答案。
  我們**故意不在前線 E4B 上開啟 thinking**— 因為 thinking 會帶來
  操作員在現場走查過程中無法承受的延遲。

### Bug E(Gemma 遷移後自我測試發現)— `gateway.handle_raw` 收到壞封包會崩潰

我跑邊界情境掃描時,把畸形的 payload(`b""`、1-byte 垃圾、200 byte
全 `0xff` 的 blob)丟給 `BaseGateway.handle_raw`,它會直接拋出
`ValueError: packet shorter than header: 1 bytes` — 一旦真實 LoRa
封包損毀(在 RF 環境中**經常**發生:訊號弱、中途碰撞、部分 ACK 等),
整個基地儀表板就會死掉。

*修復:*`gateway.handle_raw` 現在把 `decode_packet` 包在 try/except
裡,攔截 `ValueError`、`IndexError`、`struct.error`,改為產生一個
結構化的 `MALFORMED_PACKET` warning 警報,而非崩潰。接收迴圈持續
運作。修復後,垃圾 / 空 / 過短封包都各自產生一個乾淨的
`MALFORMED_PACKET` 警報,gateway 持續存活。

完成所有 Gemma 4 變更與 Bug E 修復後,`pytest tests/ -q` 仍然
**119 passed**,`scripts/demo_e2e.py` 仍回報 field-vs-shadow
disagreement 為 0、zone breakdown 為 `ZONE_CHEM: 12`。
