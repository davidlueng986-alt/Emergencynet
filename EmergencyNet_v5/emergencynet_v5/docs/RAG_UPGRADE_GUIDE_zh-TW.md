# RAG 升級指南 — 把 120 chunks 升到 PDF 萃取等級

> **現況:**`data/json_cleaned/` 有 120 chunks,**全部是 AI 生成的引用標籤型內容**,
> 不是真的從 PDF 萃取出來的。對 demo 來說足夠,對 grand prize 評審
> 而言**強烈建議升級到真的 PDF-extracted chunks**,以下是怎麼做。

## 為什麼要升級

評審如果問:「你 chunk `ERG2024-G117-CHLORINE` 標的是 page 134,讓我
看 ERG 2024 PDF 的 page 134 是不是真的有這段內容」 — 你目前對不上,
因為 chunk 是 AI 寫的。升級之後就對得上了。

## 升級的兩條路

### 路 A:全自動 — 你只要點按鈕,讓 ChatGPT / Gemini / Claude 處理
- **時間**:每個 PDF ~10-30 分鐘人類介入時間,等待 AI 處理
- **品質**:出來的 chunks 真的對應到 PDF 內容,page 號是真的
- **成本**:免費(用免費版 ChatGPT / Gemini / Claude 就行,大檔可能要 Pro)

### 路 B:手動 — 自己讀 PDF 摘要寫成 chunks
- **時間**:每 chunk ~5 分鐘人類時間,400 chunks 約 30+ 小時
- **品質**:最高
- **成本**:你的時間
- **建議**:不用做這條,路 A 已經夠好

**走路 A**。以下細節。

---

## 路 A 步驟總覽

1. 下載 4-6 個關鍵 PDF(連結在第 2 節)
2. 把 `docs/MASTER_RAG_PROMPT.md` 的 prompt 複製起來
3. 一次處理一個 PDF:在 ChatGPT/Gemini/Claude 開新對話,先貼 prompt,再上傳 PDF
4. AI 吐出 JSON,你檢查一下,存成 `data/json_cleaned/<source>_real.json`
5. 重跑 `python scripts/build_rag_db.py --src data/json_cleaned`
6. 驗證(第 4 節)
7. 把舊的 AI 生成 seed 檔砍掉(或保留當補充)

---

## 1. 各 PDF 下載連結(已驗證 2026-05-10)

### 必裝

| PDF | 大小 / 頁數 | 直接下載 | 備註 |
|---|---|---|---|
| **ERG 2024(英文)** | ~10 MB / 392 pp | <https://www.phmsa.dot.gov/sites/phmsa.dot.gov/files/2024-04/ERG2024-Eng-Web-a.pdf> | PHMSA 官方 |
| **ERG 2024(西班牙文)** | ~10 MB / 392 pp | 同上頁面找 ES 版本 | 選擇性 |
| **CDC Blast Injury Primer** | ~3 MB / 100+ pp | <https://stacks.cdc.gov/view/cdc/28987/cdc_28987_DS1.pdf> | CDC 官方,Wayback Machine 也有備份 |
| **WHO MCM Field Manual** | ~2 MB / 200+ pp | <https://iris.who.int/handle/10665/43804> | WHO IRIS 官方,點 Download |
| **FEMA IS-100.c Student Manual** | ~5 MB | <https://training.fema.gov/is/courseoverview.aspx?code=IS-100.c> | 點 "Download Student Manual" |
| **FEMA IS-200.c Student Manual** | ~6 MB | <https://training.fema.gov/is/courseoverview.aspx?code=IS-200.c> | 同上 |
| **FEMA IS-700.b Student Manual** | ~7 MB | <https://training.fema.gov/is/courseoverview.aspx?code=IS-700.b> | 同上 |

### 強烈建議(填補空缺)

| PDF | 用途 | 連結 |
|---|---|---|
| **WHO EMT Classification 2017** | EMT Type 1/2/3 規格 | <https://iris.who.int/handle/10665/258595> |
| **INSARAG Guidelines V2 (Vol III - Operations)** | USAR 隊伍協調 | <https://www.insarag.org/methodology/insarag-guidelines/> |
| **PAHO Management of Dead Bodies** | 大量傷亡屍體處理 | <https://www.paho.org/en/documents/management-dead-bodies-after-disasters-field-manual-first-responders-2nd-edition> |
| **CDC CHEMM** | 化學戰劑(超出 ERG 涵蓋) | <https://chemm.hhs.gov/> |

### 區域 / 進階(grand prize 加分)

| PDF | 用途 | 連結 |
|---|---|---|
| **Taiwan 921 White Paper** | 921 集集大地震 USAR | <https://www.nfa.gov.tw/cht/index.php?code=list&ids=21> |
| **Japan DMAT Manual** | 日本災害醫療隊 | <https://dmat.jp/dmat/?id=10> |
| **Hong Kong EMR Plan** | HK 大量傷亡計畫 | <https://www.fsd.gov.hk/eng/source/safety/cipd/contingency_plan.html> |
| **Singapore SCDF Mass Casualty** | SCDF 應變方案 | <https://www.scdf.gov.sg/> |

下載完丟到任意暫存資料夾(例如 `~/Downloads/erg2024.pdf`)就好。

---

## 2. 處理一個 PDF:完整工作流程(以 ERG 2024 為例)

### Step 2.1:選工具

| AI | 免費版檔案上限 | 適合處理 | 連結 |
|---|---|---|---|
| **ChatGPT** | ~32 MB / 100+ 頁 | 中型 PDF(CDC Blast、IS-100/200/700) | chat.openai.com |
| **Google Gemini** | ~50 MB / 1000+ 頁 | 大型 PDF(ERG 2024、WHO MCM) | gemini.google.com |
| **Claude(這裡)** | 32 MB / ~500 頁 | 大型 PDF + 嚴格 schema | claude.ai |
| **Gemini API + free tier** | 慢但免費 | 程式批次處理 | aistudio.google.com |

ERG 2024 有 392 頁約 10 MB,**Gemini 或 Claude 比較適合**(ChatGPT 免費版可能要分段)。

### Step 2.2:複製 prompt

打開 `docs/MASTER_RAG_PROMPT.md`,找到「## The prompt (paste verbatim into the other AI)」
那段,**整段複製起來**(```` ``` ```` 之間的內容,不含外面的 markdown header)。

### Step 2.3:在 AI 那邊開新對話

1. 開 [gemini.google.com](https://gemini.google.com) 或 [claude.ai](https://claude.ai)
2. **先貼 prompt**,但不要送出
3. 按附件按鈕(迴紋針 icon),**上傳 ERG 2024 PDF**
4. 在 prompt 最末加一行:`The PDF is attached. Process the entire ERG 2024 and produce the JSON.`
5. 送出

### Step 2.4:等待 AI 處理

ERG 2024 是 392 頁,AI 處理大概 3-5 分鐘。Gemini Pro 可能更快。
**處理途中如果回應截斷**(常見),貼:`Continue from where you stopped, output remaining JSON.`

### Step 2.5:檢查 + 存檔

AI 應該回一個大型 JSON 物件。**不要直接信任** — 跑驗證:

```bash
# 把 AI 回應**只**存 JSON 部分(去掉「Here is the JSON:」之類前言)到一個檔案
# 例如存成 ~/Downloads/erg2024_real.json

# 跑驗證
python3 << 'PY'
import json, re

path = '/Users/你/Downloads/erg2024_real.json'   # 你的路徑
d = json.load(open(path))

# 必要欄位
assert 'source' in d and 'collection' in d and 'chunks' in d, "schema invalid"
assert d['collection'] in ('hazmat', 'command'), f"bad collection: {d['collection']}"

# 檢查 chunks
ids = set()
short = 0
long = 0
for c in d['chunks']:
    for k in ('id', 'text', 'section', 'page', 'tags'):
        assert k in c, f"chunk missing {k}: {c.get('id')}"
    assert c['id'] not in ids, f"duplicate id: {c['id']}"
    ids.add(c['id'])
    wc = len(re.findall(r'\w+', c['text']))
    if wc < 140: short += 1
    if wc > 300: long += 1
    assert isinstance(c['tags'], list) and len(c['tags']) >= 3, f"weak tags: {c['id']}"

print(f"✅ Valid: {len(d['chunks'])} chunks")
print(f"   Short (<140w): {short}")
print(f"   Long  (>300w): {long}")
PY
```

如果驗證通過,把檔案搬到專案裡:

```bash
cp ~/Downloads/erg2024_real.json /路徑到/emergencynet_v4/data/json_cleaned/erg2024_real.json

# 把 AI 生成的 seed 砍掉(或改名備份)
cd /路徑到/emergencynet_v4/data/json_cleaned
mv erg2024_seed.json erg2024_seed.json.bak  # 備份
```

### Step 2.6:重建 RAG DB

```bash
cd /路徑到/emergencynet_v4
python scripts/build_rag_db.py --src data/json_cleaned --rebuild
```

### Step 2.7:驗證 advisor 真的用了新 chunks

啟動 base_dashboard,在 advisor 標籤問:`What are the isolation distances for chlorine gas?`

應該看到回應裡 cite 到 `ERG_2024 page 134`(或不管 ERG 2024 PDF
裡 chlorine 真的在哪一頁)。把 PDF 翻到那一頁對照,內容應該一致。

---

## 3. 重複 step 2 處理其他 PDF

照同樣流程處理:

1. ERG 2024 → `erg2024_real.json`(取代 seed)
2. CDC Blast → `cdc_blast_real.json`(取代 seed)
3. WHO MCM → `who_mcm_real.json`(取代 seed)
4. FEMA IS-100/200/700 → `fema_ics_real.json`(三個合一)
5. WHO EMT Classification → `emt_classification_real.json`
6. INSARAG → `insarag_real.json`

**前 4 個是優先**,做完就有 grand-prize 等級的 RAG。

---

## 4. 補空缺(Africa / LatAm / Climate)

`docs/MASTER_RAG_PROMPT.md` 最後有 4 個 topic-specific prompt。直接餵給 AI **不需要 PDF**:

```
Gap 1 — Climate disaster (Pacific NW heat dome 2021, Pakistan 2022 floods, 
                          Lahaina 2023, Hurricane Helene 2024)  → 12 chunks
Gap 2 — Africa (AfCDC, Mozambique Idai 2019, Sahel, MSF protocols) → 10 chunks
Gap 3 — Latin America (PAHO, Mexican Topos, Brazilian SAMU)        → 10 chunks
Gap 4 — PPE clinical depth (Level A doffing, heat stress in PPE)   → 10 chunks
```

**順序建議**:Gap 4(PPE 深度)補完直接讓 hazmat 內容變強,優先做。

---

## 5. 升級完成 checklist

完整升級後你應該有:

- [ ] **120 → ~250 chunks**(原本 120 + 4 個 PDF 萃取的 + 4 個 topic 補的)
- [ ] **每個 ERG/CDC/FEMA/WHO chunk 都對應得上 PDF 真實 page 數**
- [ ] **`data/pdfs/` 不再是空的** — 至少放 4 個原始 PDF 進去當證據
- [ ] **Africa / LatAm / Climate 各 8-10 chunks**
- [ ] **README.md 改寫**:聲明 RAG 是 PDF-extracted(不再是 AI-generated with citations)
- [ ] **重跑 `python scripts/build_rag_db.py` + 重新測試 demo**

如果你只有時間做 1 件事 → **做 ERG 2024 PDF 處理**。它是最常被引用、頁數最多、
評審最容易抽查的。其他 5 個可以後補。

---

## 6. 補強的 demo / writeup 加分

升級後你的 hackathon writeup 可以從這樣:

> "RAG corpus contains 120 chunks across hazmat and command collections."

升級成這樣:

> "RAG corpus contains 250+ chunks extracted from 6 canonical reference
> PDFs (ERG 2024, CDC Blast Primer, WHO MCM Field Manual, FEMA IS-100/
> 200/700, WHO EMT Classification, INSARAG Guidelines V2). Each chunk
> retains source-document attribution and exact page reference, allowing
> evaluators to verify retrieved guidance against original sources.
> Coverage spans 7 global regions (Asia, Europe, MENA, Africa, Latin
> America, Oceania, North America) with explicit alignment to the 7
> hidden-risk questions in the screening core."

對 grand prize 評審而言這是顯著的提升。

---

## 7. 時間預算建議

從現在到 5/18 deadline 還有 8 天。如果你能投入 ~2 小時/天:

| 天 | 任務 |
|---|---|
| 1 | ERG 2024 PDF 處理(最重要)|
| 2 | CDC Blast + WHO MCM 處理 |
| 3 | FEMA IS-100/200/700 處理 |
| 4 | Gap 4 PPE 深度(無 PDF) |
| 5 | Gap 1 Climate(無 PDF)|
| 6 | Gap 2 Africa + Gap 3 LatAm |
| 7 | demo video 拍攝 + writeup |
| 8 | submit |

如果只能投入 1 小時/天,只做 ERG 2024 + CDC Blast,其他維持現狀也夠用。
