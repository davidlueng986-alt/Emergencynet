# ChatGPT Prompt — Convert Incident-Command PDF → RAG-ready JSON

Use this prompt with **one PDF at a time**. Recommended sources:

- FEMA IS-100.c — Introduction to ICS
- FEMA IS-200.c — Basic Incident Command
- FEMA IS-700.b — National Incident Management System (NIMS)
- WHO MCI Field Manual

Save the output to `data/json_cleaned/<short_name>.json`, then run
`python scripts/build_rag_db.py --src data/json_cleaned`.

---

## Prompt (paste verbatim)

> You are converting an Incident Command System / NIMS PDF into a RAG
> database for an offline disaster commander. Output **strict JSON
> only**, no prose, no markdown.
>
> **Output schema:**
>
> ```json
> {
>   "source": "NIMS",
>   "collection": "command",
>   "chunks": [
>     {
>       "id": "NIMS-IS100-IC-3",
>       "text": "The Incident Commander is the individual responsible for all incident activities ...",
>       "section": "Lesson 3 — Incident Command",
>       "page": 14,
>       "tags": ["incident_commander","ics_structure"]
>     }
>   ]
> }
> ```
>
> **Rules:**
>
> 1. Each chunk must be **150–400 words** and answer one logical
>    question (e.g. "what is the role of operations chief?").
> 2. `id` must be globally unique across all sources.
> 3. `tags` must include: ICS function (`command`, `operations`,
>    `planning`, `logistics`, `finance`), and the lesson/topic.
> 4. Skip cover pages, glossaries, indices, and quizzes.
> 5. Translate any tables into prose so they retrieve well.
> 6. No invented data.
>
> Now process the attached PDF and return ONLY the JSON.
