# EmergencyNet RAG — Master Prompt for Other AI (ChatGPT / Gemini / Claude)

This is the **upgraded universal prompt** for converting any disaster /
hazmat / incident-command reference document into RAG-ready JSON for
EmergencyNet. Use this in place of the original
`CHATGPT_PROMPT_HAZMAT.md` and `CHATGPT_PROMPT_COMMAND.md`.

## How to use

1. Open ChatGPT (free or Plus), Google Gemini, or Claude in another tab.
2. **Upload one PDF**, or paste extracted text from one document.
3. **Paste the prompt below verbatim**, then **paste your source content
   or attach the PDF**.
4. Save the AI's JSON output to `data/json_cleaned/<short_name>.json`
   on your dev machine.
5. Run `python scripts/build_rag_db.py --src data/json_cleaned`.

> ⚠️ **One file per JSON.** Do not concatenate sources — the
> `build_rag_db.py` ingests by file. If you process 4 PDFs, you produce
> 4 JSON files.

## Recommended source documents to process (priority order)

**HazMat collection (`hazmat`):**

1. **ERG 2024 (PHMSA / US DOT)** — 392 pages, free PDF
   https://www.phmsa.dot.gov/sites/phmsa.dot.gov/files/2024-04/ERG2024-Eng-Web-a.pdf
   Extract: Guides 111–172 (each chemical class), placard tables,
   isolation distances. Skip the index and tables of contents.
   Target: ~80 chunks (one per Guide + one per major chemical group).
2. **CDC Blast Injury Resources** — Primer + clinical pathways
   https://stacks.cdc.gov/view/cdc/28987/cdc_28987_DS1.pdf
   Extract: phase-by-phase blast injury (primary/secondary/tertiary/
   quaternary), tympanic-rupture protocol, blast lung. Target: ~15 chunks.
3. **WHO MCM Field Manual** — Mass Casualty Management Field Manual
   https://iris.who.int/bitstream/handle/10665/43804/9789241596053_eng.pdf
   Extract: Section 22 (advanced field triage), START/RPM, surge
   doctrine. Target: ~20 chunks.

**Command collection (`command`):**

4. **FEMA IS-100.c, IS-200.c, IS-700.b** — NIMS / ICS training PDFs
   https://training.fema.gov/is/courseoverview.aspx?code=IS-100.c
   Extract: ICS roles, span of control, common terminology. Skip
   quizzes. Target: ~30 chunks.
5. **WHO EMT Classification 2017** —
   https://iris.who.int/handle/10665/258595
   Extract: EMT Type 1/2/3 specifications, deployment criteria.
   Target: ~10 chunks.
6. **INSARAG Guidelines V2** — USAR team coordination
   https://www.insarag.org/methodology/insarag-guidelines/
   Extract: Heavy/Medium/Light typing, on-site coordination cell.
   Target: ~15 chunks.

**Regional / specialized (any of these dramatically improves Global
Resilience storytelling):**

7. PAHO disaster guidelines (Latin America)
8. ASEAN AHA Centre Standard Operating Procedures
9. African Union Africa Centres for Disease Control outbreak SOPs
10. UK NHS England Major Incident Plan / Manchester Arena Inquiry report
11. Türkiye AFAD post-2023 earthquake doctrine update

---

## The prompt (paste verbatim into the other AI)

````
You are converting a disaster-response reference document (HazMat /
incident-command / mass-casualty / regional disaster doctrine) into a
retrieval-augmented-generation database for an offline disaster triage
system called EmergencyNet. Output STRICT JSON only — no prose, no
markdown, no code-fence wrapping, just the JSON object.

# Output schema (exact)

```json
{
  "source": "<UPPERCASE_SOURCE_TAG>",
  "collection": "hazmat" or "command",
  "chunks": [
    {
      "id": "<GLOBALLY_UNIQUE_ID>",
      "text": "<150-250 word self-contained passage>",
      "section": "<short section title>",
      "page": <integer page number, or 1 if unknown>,
      "tags": ["<lowercase_underscore_tag>", "..."]
    }
  ]
}
```

# Rules (all mandatory — violations get the chunk dropped)

1. **Word count: 150–250 words per chunk.** Hard floor 140, hard ceiling
   280. Self-contained — a chunk must make sense on its own.
2. **Unique global IDs.** Format: `<SOURCE_PREFIX>-<TOPIC>-<SUBTOPIC>`.
   Use UPPERCASE-WITH-HYPHENS. Examples: `ERG2024-GUIDE-117-CHLORINE`,
   `NIMS-ICS-OPERATIONS-CHIEF`, `WHO-EMT-TYPE2-SPEC`. NEVER reuse an ID.
3. **`source` is one of:** `ERG_2024`, `CDC_BLAST`, `WHO_MCM`,
   `NIMS_FEMA`, `INSARAG_GUIDELINES`, `WHO_EMT_2017`, or a custom
   `UPPERCASE_TAG` for the document. Pick one and use it for every
   chunk in this file.
4. **`collection` is one of:** `"hazmat"` (chemical, radiological,
   biological, blast, fire) OR `"command"` (ICS, NIMS, EMT, MCI doctrine,
   regional protocols, lessons from past incidents).
5. **`tags` must include at least 3:**
   - For HazMat: chemical name OR hazard class (`flammable`, `toxic`,
     `corrosive`, `radioactive`, `infectious`), AND PPE level if
     mentioned (`level_a`, `level_b`, `level_c`, `level_d`), AND any
     EmergencyNet hidden-risk question relevance (`Q5_relevant` for
     crush, `Q6_relevant` for occult bleeding, `Q9_relevant` for airway
     burn / inhalation, `Q11_relevant` for elderly head injury,
     `Q12_relevant` for blast lung).
   - For Command: ICS function (`command`, `operations`, `planning`,
     `logistics`, `finance`), AND lesson topic, AND incident reference
     if applicable.
6. **No invented data.** If the source PDF is illegible at a passage,
   skip it. If a number / dose / threshold is unclear, omit rather than
   guess.
7. **Preserve units verbatim.** mg/m³, ppm, Gy, mSv, m, ft — do not
   convert.
8. **Translate tables into prose.** Tables retrieve poorly in ChromaDB
   embeddings. Convert "Chemical X | PPE: B | Distance: 200m" into
   prose: "Chemical X requires Level B PPE and 200 meter isolation."
9. **Skip:** cover pages, tables of contents, indices, glossaries,
   blank pages, training quizzes, copyright notices.
10. **Cross-reference EmergencyNet's hidden-risk questions where
    relevant** — explicitly tag chunks that bear on Q5 (crush), Q6
    (occult abdominal bleed), Q7 (pregnancy), Q8 (altered mental), Q9
    (airway burn), Q10 (mechanism), Q11 (elderly head), Q12 (blast).
11. **Single JSON object output.** No markdown headers. No "Here is
    the JSON:" preamble. No "I hope this helps!" closer. Just `{...}`.

# Example output (one chunk)

```json
{
  "source": "ERG_2024",
  "collection": "hazmat",
  "chunks": [
    {
      "id": "ERG2024-GUIDE-117-CHLORINE",
      "text": "Chlorine (UN1017) is a yellow-green gas with a pungent, suffocating odor, heavier than air. Initial isolation distance: 30 meters in all directions for small spills, 60 meters for large. Protective action distance: 200 meters downwind for small daytime spills, expanding to 1.6 km for large nighttime spills. Required PPE: SCBA + Level B chemical protective suit; full encapsulation (Level A) for entry into vapor cloud. Clinical exposure presents with eye/throat irritation at low concentrations (<5 ppm), pulmonary edema with delayed onset 6-24 hours at higher exposures (>50 ppm), and immediate fatality risk above 1000 ppm via laryngospasm. Treatment: remove from exposure, copious water irrigation of eyes and exposed skin, supportive oxygen, bronchodilators, corticosteroids for severe inhalation. Decontamination outside hospital perimeter is mandatory — chlorine gas and contaminated clothing continue off-gassing. Avoid acidic neutralizers. Patients without external symptoms still require 6-hour observation for delayed pulmonary edema. EmergencyNet hidden-risk Q9 (airway burn) escalates No to Yes if patient reports being downwind of release.",
      "section": "Guide 117 - Chlorine",
      "page": 134,
      "tags": ["chlorine", "UN1017", "toxic", "level_b", "level_a", "pulmonary_edema", "Q9_relevant", "decontamination"]
    }
  ]
}
```

# Now process the attached document and return ONLY the JSON.
````

---

## After the AI returns JSON

Validate before saving:

```bash
# Quick validation script — drop into scripts/validate_rag_json.py
python3 - <<'PY'
import json, sys, re
path = sys.argv[1]
d = json.load(open(path))
assert "source" in d and "collection" in d and "chunks" in d
assert d["collection"] in ("hazmat", "command")
ids = set()
for c in d["chunks"]:
    for k in ("id", "text", "section", "page", "tags"):
        assert k in c, f"chunk missing {k}: {c.get('id')}"
    assert c["id"] not in ids, f"duplicate id: {c['id']}"
    ids.add(c["id"])
    wc = len(re.findall(r'\w+', c["text"]))
    assert 140 <= wc <= 300, f"{c['id']} wordcount={wc} (target 150-250)"
    assert isinstance(c["tags"], list) and len(c["tags"]) >= 3, c["id"]
print(f"OK: {path}: {len(d['chunks'])} chunks, all valid")
PY
```

Then ingest:

```bash
cp <ai_output>.json data/json_cleaned/<short_name>.json
python scripts/build_rag_db.py --src data/json_cleaned
```

---

## Specific gap-filling prompts (if you don't want to upload PDFs)

If you don't have time to download all 6 PDFs, give the AI **just one
of these focused topic prompts** (paste after the master prompt above):

### Gap 1 — Climate disaster (Global Resilience killer story)

> Generate 12 RAG chunks on climate-disaster MCI for the `command`
> collection, source `CLIMATE_DISASTER_2020s`. Cover: (1) heat dome
> heat-stress mass casualty (Pacific Northwest 2021, India/Pakistan
> 2022/2024); (2) flood / monsoon mass evacuation (Pakistan 2022,
> Libya Derna dam 2023); (3) wildfire smoke MCI (Canada 2023, Hawaii
> Lahaina 2023); (4) Cyclone Mocha Bangladesh/Myanmar 2023;
> (5) Hurricane Helene 2024 inland flooding; (6) Atlantic island
> thermal stress (Greece 2023). Each chunk 150-250 words, with
> citations to WHO climate change reports + relevant national agencies.

### Gap 2 — Africa (currently zero coverage)

> Generate 10 RAG chunks for the `command` collection, source
> `AFRICA_DISASTER_PROTOCOLS`. Cover: African Union AfCDC outbreak
> response, Ethiopia famine MCI, Mozambique cyclone Idai 2019,
> Madagascar famine, Sahel jihadist incident triage, DRC Ebola
> recurrence response, Lagos / Kinshasa megacity high-density urban
> MCI, South African EMS protocols, Algerian Royal Moroccan post-
> earthquake response 2023, MSF protocols for resource-limited
> settings. Cite AU, AfCDC, MSF, WHO Afro region.

### Gap 3 — Latin America (currently zero coverage)

> Generate 10 RAG chunks for the `command` collection, source
> `LATAM_DISASTER_PROTOCOLS`. Cover: PAHO disaster doctrine, Mexican
> Civil Protection ('Topos' brigades), Brazilian SAMU mass casualty,
> Chilean SHOA tsunami protocols, Argentine Cromañón nightclub fire
> 2004, Colombian disaster post-earthquake doctrine, Peruvian INDECI,
> Cuban hurricane shelter system (gold standard), Andean high-altitude
> rescue, Caribbean small-island state mutual aid.

### Gap 4 — Specific PPE clinical depth

> Generate 10 RAG chunks for the `hazmat` collection, source
> `PPE_CLINICAL_DEPTH`. Cover: (1) Level A doffing buddy-supervised
> protocol; (2) heat stress under Level A in tropical climate; (3)
> N95 fit testing standards; (4) PAPR vs APR decision tree; (5) glove
> selection (nitrile vs butyl vs Viton by chemical); (6) butyl vs
> nitrile vs neoprene chemical compatibility; (7) PPE failure
> indicators in field; (8) decon line setup (gross / technical /
> emergency); (9) PPE waste stream protocols; (10) tropical / high-
> humidity PPE adaptations (Singapore SCDF doctrine).
