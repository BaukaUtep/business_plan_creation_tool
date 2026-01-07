import argparse
import csv
import hashlib
import json
import os
import re
from pathlib import Path

CYR_LAT_LETTER = r"[A-Za-zА-Яа-яЁё]"


def is_heading(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if re.match(r"^глава\b", s, re.IGNORECASE):
        return True
    if re.search(r"[A-Za-zА-Яа-яЁё]", s) and not re.search(r"[a-zа-яё]", s):
        return True
    if re.match(r"^\d+(\.\d+)*\.?$", s):
        return True
    if re.match(r"^\d+(\.\d+)+\s+\S+", s):
        return True
    return False


def normalize_heading(line: str) -> str:
    s = line.strip()
    if not s:
        return ""
    weird_chars = re.findall(r"[ÑÃÐÄÅÆØÞÝËÍÎÓÔÖÚÛÜÝñãðäåæøþýëíîóôöúûüÿ]", s)
    letters = re.findall(r"[A-Za-zА-Яа-яЁё]", s)
    if letters:
        if (len(weird_chars) / max(1, len(letters))) > 0.3:
            return ""
    m = re.match(r"^глава\s+(\d+)\b", s, re.IGNORECASE)
    if m:
        return f"Глава {m.group(1)}"
    if "Ñ" in s:
        digit = re.search(r"\d+", s)
        if digit:
            return f"Глава {digit.group(0)}"
        return ""
    return s


def is_list_item(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if re.match(r"^[-•]\s+\S+", s):
        return True
    if re.match(r"^\d+\)\s+\S+", s):
        return True
    if re.match(r"^\d+\.\s+\S+", s):
        return True
    return False


def is_toc(text: str, heading_path: str) -> bool:
    t = (heading_path + "\n" + text).lower()
    if any(k in t for k in ["содержание", "оглавление", "contents"]):
        return True

    tokens = re.findall(r"[A-Za-zА-Яа-яЁё]+|\d+", t)
    numbers = re.findall(r"\b\d+\b", t)
    if not tokens:
        return False
    numeric_density = len(numbers) / max(1, len(tokens))
    if numeric_density > 0.18:
        return True

    if re.search(r"(?:\b\d{2,3}\b\s+){7,}\b\d{2,3}\b", t):
        return True
    if re.search(r"\b(\d{2,3})\b(?:\s+\1\b){2,}", t):
        return True
    if re.search(r"(?:[A-Za-zА-Яа-яЁё]{3,}\s+){3,}(?:\d{2,3}\s+){4,}", t):
        return True
    return False


def clean_artifacts(text: str) -> str:
    cleaned_lines = []
    for line in text.splitlines():
        ln = line.strip()
        if not ln:
            cleaned_lines.append("")
            continue
        if any(ord(ch) < 32 and ch not in ("\t", "\n", "\r") for ch in ln):
            continue
        if re.search(r".{3,}\s*\d+\s*$", ln):
            continue
        if re.search(r"(?:\b\d{1,4}\b[\s,.;:-]+){9,}\b\d{1,4}\b", ln):
            continue
        letters = len(re.findall(r"[A-Za-zА-Яа-яЁё]", ln))
        non_letters = max(0, len(ln) - letters)
        non_letter_ratio = non_letters / max(1, len(ln))

        if non_letter_ratio >= 0.7:
            ln = re.sub(r"(?:\b\d{2,3}\b[\s,]*){6,}", " ", ln)
            ln = re.sub(r"[^\wА-Яа-яЁё\s]{1,4}", " ", ln)
            ln = re.sub(r"\s+", " ", ln).strip()
            letters = len(re.findall(r"[A-Za-zА-Яа-яЁё]", ln))
            non_letters = max(0, len(ln) - letters)
            non_letter_ratio = non_letters / max(1, len(ln))
            if non_letter_ratio >= 0.7:
                continue
        else:
            num_run = re.search(r"(?:\b\d{2,3}\b[\s,]*){6,}", ln)
            if num_run and (len(num_run.group(0)) / len(ln)) >= 0.3:
                ln = re.sub(r"(?:\b\d{2,3}\b[\s,]*){6,}", " ", ln)
                ln = re.sub(r"\s+", " ", ln).strip()
                if not ln:
                    continue
        cleaned_lines.append(ln)

    cleaned = "\n".join(cleaned_lines).strip()
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def is_front_matter(text: str, heading_path: str) -> bool:
    t = (heading_path + "\n" + text).lower()
    patterns = [
        r"\bудк\b",
        r"\bbbk\b",
        r"\bббк\b",
        r"\budk\b",
        r"\bisbn\b",
        r"\bиздател",
        r"\bредактор",
        r"\bтираж\b",
        r"\bверстк",
        r"\bпечать\b",
    ]
    return any(re.search(p, t) for p in patterns)


def classify_content(text: str, heading_path: str) -> str:
    t = (heading_path + "\n" + text).lower()
    if is_toc(text, heading_path):
        return "toc"
    if is_front_matter(text, heading_path):
        return "front_matter"
    if any(k in t for k in ["чек-лист", "контрольный список"]):
        return "checklist"
    if any(k in t for k in ["внимание", "важно", "предупреждение"]):
        return "warning"
    if any(k in t for k in ["шаблон", "структура", "рекомендуется включить", "пошаговая", "инструкция", "образец оформления"]):
        return "template"
    if any(k in t for k in ["пример", "кейс"]):
        return "example"
    if any(k in t for k in ["определение", "это "]):
        return "definition"
    if any(k in t for k in ["шаг", "этап", "порядок", "как "]):
        return "method"
    return "other"


def make_chunk_id(source_file: str, heading_path: str, text: str) -> str:
    h = hashlib.sha1()
    h.update(source_file.encode("utf-8"))
    h.update(b"|")
    h.update(heading_path.encode("utf-8"))
    h.update(b"|")
    h.update(text.encode("utf-8"))
    return h.hexdigest()[:12]


def split_blocks(text: str):
    blocks = []
    heading_path = []
    current_chapter = ""
    raw_blocks = re.split(r"\n\s*\n", text.strip())
    for block in raw_blocks:
        lines = [ln for ln in block.splitlines() if ln.strip() != ""]
        if not lines:
            continue
        chapter_idx = None
        for i, ln in enumerate(lines):
            if re.match(r"^глава\s+\d+", ln.strip(), re.IGNORECASE):
                chapter_idx = i
                normalized = normalize_heading(ln)
                if normalized:
                    heading_path = [normalized]
                    current_chapter = normalized
                break
        if chapter_idx is not None:
            lines = [ln for i, ln in enumerate(lines) if i != chapter_idx]
            if not lines:
                continue
        if len(lines) == 1 and is_heading(lines[0]):
            norm = normalize_heading(lines[0])
            if norm:
                heading_path = [norm]
                if norm.lower().startswith("глава"):
                    current_chapter = norm
                continue
        if len(lines) > 1 and is_heading(lines[0]) and not is_list_item(lines[1]):
            norm = normalize_heading(lines[0])
            if norm:
                heading_path = [norm]
                if norm.lower().startswith("глава"):
                    current_chapter = norm
                lines = lines[1:]
        block_text = "\n".join(lines)
        blocks.append({
            "text": block_text,
            "heading_path": " > ".join(heading_path),
            "is_list_block": all(is_list_item(ln) for ln in lines),
            "chapter": current_chapter,
        })
    return blocks


def build_chunks(blocks, target=1000, max_chars=1800, overlap_ratio=0.12):
    chunks = []
    current_blocks = []
    current_len = 0

    def blocks_to_text(block_list):
        return "\n\n".join(b["text"] for b in block_list).strip()

    overlap_chars = int(target * overlap_ratio)

    def flush_chunk():
        nonlocal current_blocks, current_len
        if not current_blocks:
            return
        text = blocks_to_text(current_blocks)
        if not text:
            current_blocks = []
            current_len = 0
            return
        chunk = {
            "text": text,
            "heading_path": current_blocks[0]["heading_path"],
            "chapter": current_blocks[0].get("chapter", ""),
        }
        chunks.append(chunk)

        # Build overlap blocks without splitting blocks.
        overlap = []
        acc = 0
        for b in reversed(current_blocks):
            b_len = len(b["text"])
            if acc + b_len > overlap_chars and overlap:
                break
            overlap.insert(0, b)
            acc += b_len
        current_blocks = overlap
        current_len = sum(len(b["text"]) for b in current_blocks)

    for block in blocks:
        block_len = len(block["text"])
        if current_blocks:
            candidate_len = current_len + 2 + block_len
        else:
            candidate_len = block_len

        if candidate_len <= max_chars:
            current_blocks.append(block)
            current_len = candidate_len
            if current_len >= target:
                flush_chunk()
        else:
            if current_blocks:
                flush_chunk()
            # If block is too large, split it carefully (avoid mid-list if possible).
            if block_len > max_chars:
                if block["is_list_block"]:
                    lines = block["text"].splitlines()
                    buf = []
                    buf_len = 0
                    for ln in lines:
                        ln_len = len(ln) + 1
                        if buf_len + ln_len > max_chars and buf:
                            current_blocks = [{
                                "text": "\n".join(buf),
                                "heading_path": block["heading_path"],
                                "is_list_block": True,
                            }]
                            current_len = len(current_blocks[0]["text"])
                            flush_chunk()
                            buf = []
                            buf_len = 0
                        buf.append(ln)
                        buf_len += ln_len
                    if buf:
                        current_blocks.append({
                            "text": "\n".join(buf),
                            "heading_path": block["heading_path"],
                            "is_list_block": True,
                        })
                        current_len = len(current_blocks[0]["text"])
                        flush_chunk()
                else:
                    text = block["text"]
                    start = 0
                    while start < len(text):
                        piece = text[start:start + max_chars]
                        current_blocks.append({
                            "text": piece,
                            "heading_path": block["heading_path"],
                            "is_list_block": False,
                        })
                        current_len = len(piece)
                        flush_chunk()
                        start += max_chars
            else:
                current_blocks.append(block)
                current_len = block_len

    if current_blocks:
        flush_chunk()

    return chunks


def build_preview_csv(chunks, path, max_rows=None):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["chunk_id", "source_file", "heading_path", "content_type", "text"])
        for i, ch in enumerate(chunks):
            if max_rows and i >= max_rows:
                break
            text = re.sub(r"\s+", " ", ch["text"]).strip()
            writer.writerow([ch["chunk_id"], ch["source_file"], ch["heading_path"], ch["content_type"], text])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="_clean_text", help="Folder with cleaned TXT")
    parser.add_argument("--output", default="rag/chunks.jsonl", help="Output JSONL")
    parser.add_argument("--preview", type=int, default=0, help="Write preview CSV rows")
    args = parser.parse_args()

    input_dir = Path(args.input)
    if not input_dir.exists():
        raise SystemExit(f"Input folder not found: {input_dir}")

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    chunks = []
    front_chunks = []
    toc_chunks = []
    low_quality_chunks = []
    numeric_run_re = re.compile(r"(?:\b\d{1,4}\b[\s,.;:-]+){9,}\b\d{1,4}\b")
    low_quality_headings = {"ОСОБЫЕ БЛАГОДАРНОСТИ", "НА КОМП"}
    for txt in sorted(input_dir.glob("*.clean.txt")):
        text = txt.read_text(encoding="utf-8", errors="replace")
        blocks = split_blocks(text)
        file_chunks = build_chunks(blocks)
        for ch in file_chunks:
            heading_path = ch["heading_path"] or ""
            numeric_heading = False
            if re.fullmatch(r"\d{2,4}", heading_path):
                chapter = ch.get("chapter", "")
                if chapter:
                    heading_path = f"{chapter} > Страница {heading_path}"
                else:
                    numeric_heading = True
            content_type = classify_content(ch["text"], heading_path)
            front_matter = content_type == "front_matter"
            toc = content_type == "toc"
            source_file = txt.name
            cleaned_text = ch["text"]
            if not front_matter and not toc:
                cleaned_text = clean_artifacts(cleaned_text)
                if not cleaned_text.strip():
                    continue
            chunk_id = make_chunk_id(source_file, heading_path, cleaned_text)
            if not front_matter and not toc:
                if len(cleaned_text) < 300 or numeric_run_re.search(cleaned_text):
                    payload = {
                        "chunk_id": chunk_id,
                        "source_file": source_file,
                        "heading_path": heading_path,
                        "content_type": "toc",
                        "text": cleaned_text,
                        "metadata": {"front_matter": False, "toc": True, "toc_like": True, "numeric_heading": numeric_heading},
                    }
                    toc_chunks.append(payload)
                    continue
            payload = {
                "chunk_id": chunk_id,
                "source_file": source_file,
                "heading_path": heading_path,
                "content_type": content_type,
                "text": cleaned_text,
                "metadata": {"front_matter": front_matter, "toc": toc, "numeric_heading": numeric_heading},
            }
            if heading_path in low_quality_headings or numeric_heading:
                payload["metadata"]["low_quality"] = True
                low_quality_chunks.append(payload)
                continue
            if front_matter:
                front_chunks.append(payload)
            elif toc:
                toc_chunks.append(payload)
            else:
                chunks.append(payload)

    with out_path.open("w", encoding="utf-8") as f:
        for ch in chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")

    front_path = out_path.parent / "chunks_front_matter.jsonl"
    with front_path.open("w", encoding="utf-8") as f:
        for ch in front_chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")

    toc_path = out_path.parent / "chunks_toc.jsonl"
    with toc_path.open("w", encoding="utf-8") as f:
        for ch in toc_chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")

    low_quality_path = out_path.parent / "chunks_low_quality.jsonl"
    with low_quality_path.open("w", encoding="utf-8") as f:
        for ch in low_quality_chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")

    preview_path = Path("rag/chunks_preview.csv")
    build_preview_csv(chunks, preview_path, max_rows=None)

    if args.preview:
        build_preview_csv(chunks, preview_path, max_rows=args.preview)
        print(f"Wrote preview CSV with {args.preview} rows to {preview_path}")
    else:
        print(f"Wrote preview CSV to {preview_path}")


if __name__ == "__main__":
    main()
