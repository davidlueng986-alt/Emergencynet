#!/usr/bin/env python3
"""Build / refresh the dual-collection ChromaDB RAG store.

Reads JSON files from a directory tree and ingests them into either the
``hazmat_rag`` or ``command_rag`` collection based on the JSON's
``collection`` field.

Each input JSON file must follow this shape:

    {
      "source": "ERG_2024",                # name in protocol_db
      "collection": "hazmat",              # 'hazmat' or 'command'
      "chunks": [
        {
          "id": "ERG2024-2-9",
          "text": "Chemical name X ... PPE: ...",
          "section": "Guide 117",
          "page": 9,
          "tags": ["chlorine","irritant"]
        },
        ...
      ]
    }

The two ChatGPT prompts in ``scripts/CHATGPT_PROMPT_HAZMAT.md`` and
``CHATGPT_PROMPT_COMMAND.md`` produce JSONs in this exact shape from the
source PDFs.

Usage:
    python scripts/build_rag_db.py --src data/json_cleaned --persist data/chroma_db
"""
import argparse
import json
from pathlib import Path
import sys

# Make the package importable when invoked as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from emergencynet.strategy_rag import RAGStore  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/json_cleaned",
                    help="Folder of JSON files to ingest.")
    ap.add_argument("--persist", default="data/chroma_db",
                    help="ChromaDB persistence directory.")
    args = ap.parse_args()

    src = Path(args.src)
    if not src.exists():
        print(f"[!] Source folder {src} does not exist.")
        sys.exit(1)

    rag = RAGStore(persist_dir=args.persist)
    total_h = total_c = 0
    for path in sorted(src.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(f"[!] Skipping {path}: {e}")
            continue
        chunks = data.get("chunks") or []
        if not chunks:
            continue
        # decorate every chunk with the source name
        src_name = data.get("source", path.stem)
        for c in chunks:
            c.setdefault("source", src_name)
        col = (data.get("collection") or "hazmat").lower()
        added = rag.ingest_chunks(col, chunks)
        if col == "hazmat":
            total_h += added
        else:
            total_c += added
        print(f"  ingested {added:>4} chunks from {path.name} -> {col}")

    stats = rag.stats()
    print()
    print("=== Ingest summary ===")
    print(f"hazmat:  +{total_h} (total now {stats.get('hazmat_rag', 0)})")
    print(f"command: +{total_c} (total now {stats.get('command_rag', 0)})")


if __name__ == "__main__":
    main()
