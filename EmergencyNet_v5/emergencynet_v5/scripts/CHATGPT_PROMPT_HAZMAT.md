# ChatGPT Prompt — Convert HazMat PDF → RAG-ready JSON

Use this prompt with ChatGPT (or Claude) and **upload one HazMat PDF at a time**.
Recommended sources:

- ERG 2024 (PHMSA / US DOT)  [https://www.phmsa.dot.gov/hazmat/erg/erg2024](https://www.phmsa.dot.gov/hazmat/erg/erg2024)
- CDC Blast Injury Resources
- WHO MCI / Mass Casualty resources (HazMat-tagged sections only)

Save the output to `data/json_cleaned/<short_name>.json`, then run
`python scripts/build_rag_db.py --src data/json_cleaned`.

---

## Prompt (paste verbatim)

> You are converting a HazMat / blast / chemical reference PDF into a
> retrieval-augmented generation database for an offline disaster
> triage system. Output **strict JSON only**, no prose, no markdown.
>
> **Output schema:**
>
> ```json
> {
>   "source": "ERG_2024",
>   "collection": "hazmat",
>   "chunks": [
>     {
>       "id": "ERG2024-117-9",
>       "text": "Chemical: chlorine. Initial isolation 30 m. Protective action 200 m downwind. PPE: SCBA + Level B suit.",
>       "section": "Guide 117",
>       "page": 9,
>       "tags": ["chlorine","irritant","gas"]
>     }
>   ]
> }
> ```
>
> **Rules:**
>
> 1. Each chunk must be **150–400 words** of self-contained context. Do
>    NOT split tables across chunks.
> 2. `id` must be globally unique across all sources — prefix with the
>    source acronym + section.
> 3. `tags` should include at minimum: chemical name(s), hazard type
>    (flammable/toxic/corrosive/radioactive), and required PPE class.
> 4. Skip cover pages, indices, and tables of contents.
> 5. If the source is the **CDC Blast Injury** book, set
>    `"source": "CDC_BLAST"` and tag chunks with phases:
>    `primary|secondary|tertiary|quaternary`.
> 6. Preserve units (m, ft, ppm, mg/m³) verbatim.
> 7. No invented data. If the PDF is illegible at a section, omit it.
>
> Now process the attached PDF and return ONLY the JSON.
