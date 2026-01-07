import json
import re
import sys
from pathlib import Path


def load_jsonl(path: Path):
    items = []
    if not path.exists():
        return items
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def main():
    base = Path("rag")
    main_path = base / "chunks.jsonl"
    toc_path = base / "chunks_toc.jsonl"
    front_path = base / "chunks_front_matter.jsonl"

    main_chunks = load_jsonl(main_path)
    toc_chunks = load_jsonl(toc_path)
    front_chunks = load_jsonl(front_path)

    toc_heading_hits = []
    numeric_run_hits = []
    plan_sales_hits = []

    toc_heading_re = re.compile(r"(содержание|оглавление)", re.IGNORECASE)
    numeric_run_re = re.compile(r"(?:\b\d+\b\s*){10,}")
    plan_sales_re = re.compile(r"план\s+продаж(?:\s+\d{2,3}){2,}", re.IGNORECASE)

    for ch in main_chunks:
        text = ch.get("text", "")
        if toc_heading_re.search(text):
            toc_heading_hits.append(ch)
        if numeric_run_re.search(text):
            numeric_run_hits.append(ch)
        if plan_sales_re.search(text):
            plan_sales_hits.append(ch)

    report = {
        "counts": {
            "chunks_main": len(main_chunks),
            "chunks_toc": len(toc_chunks),
            "chunks_front_matter": len(front_chunks),
        },
        "checks": {
            "toc_heading_hits": len(toc_heading_hits),
            "numeric_run_hits": len(numeric_run_hits),
            "plan_sales_hits": len(plan_sales_hits),
        },
        "examples": {
            "toc_heading_hits": [
                {
                    "chunk_id": ch.get("chunk_id"),
                    "source_file": ch.get("source_file"),
                    "heading_path": ch.get("heading_path"),
                    "text": ch.get("text", "")[:400],
                }
                for ch in toc_heading_hits[:3]
            ],
            "numeric_run_hits": [
                {
                    "chunk_id": ch.get("chunk_id"),
                    "source_file": ch.get("source_file"),
                    "heading_path": ch.get("heading_path"),
                    "text": ch.get("text", "")[:400],
                }
                for ch in numeric_run_hits[:3]
            ],
            "plan_sales_hits": [
                {
                    "chunk_id": ch.get("chunk_id"),
                    "source_file": ch.get("source_file"),
                    "heading_path": ch.get("heading_path"),
                    "text": ch.get("text", "")[:400],
                }
                for ch in plan_sales_hits[:3]
            ],
        },
    }

    Path("qa_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps(report["counts"], ensure_ascii=False))
    print(json.dumps(report["checks"], ensure_ascii=False))

    if toc_heading_hits or numeric_run_hits or plan_sales_hits:
        print("TOC-like chunks still present in main index (see qa_report.json for examples).")


if __name__ == "__main__":
    main()
