import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path

CYR_LAT_LETTER = r"[A-Za-zА-Яа-яЁё]"
LOWER_CY_LAT = r"[a-zа-яё]"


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


def is_page_marker(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if re.search(r"\bстр\.?\s*\d+", s, re.IGNORECASE):
        return True
    if re.match(r"^[-–—]?\s*\d+\s*[-–—]?$", s):
        return True
    return False


def normalize_blank_lines(lines):
    out = []
    blank_run = 0
    removed = 0
    for line in lines:
        if line.strip() == "":
            blank_run += 1
            if blank_run <= 2:
                out.append("")
            else:
                removed += 1
        else:
            blank_run = 0
            out.append(line)
    return out, removed


def clean_text(text: str):
    report = {
        "hyphen_fixes": 0,
        "lines_joined": 0,
        "blank_lines_removed": 0,
    }
    hyphen_samples = []
    join_samples = []

    hyphen_re = re.compile(rf"({CYR_LAT_LETTER})-\r?\n({CYR_LAT_LETTER})")
    soft_hyphen_re = re.compile(rf"({CYR_LAT_LETTER})\x19\r?\n({CYR_LAT_LETTER})")

    def hyphen_repl(match):
        if len(hyphen_samples) < 10:
            raw = match.group(0)
            before = raw.replace("\x19", "\\x19")
            after = match.group(1) + match.group(2)
            hyphen_samples.append({"type": "hyphen", "before": before, "after": after})
        report["hyphen_fixes"] += 1
        return match.group(1) + match.group(2)

    text = hyphen_re.sub(hyphen_repl, text)
    text = soft_hyphen_re.sub(hyphen_repl, text)
    text = text.replace("\x19", "")
    text = text.replace("\u00ad", "")

    raw_lines = text.splitlines()
    lines = [ln.rstrip() for ln in raw_lines]

    joined_lines = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if i + 1 < len(lines):
            next_line = lines[i + 1]
        else:
            next_line = None

        if next_line is None:
            joined_lines.append(line)
            i += 1
            continue

        line_stripped = line.rstrip()
        next_stripped = next_line.lstrip()

        ends_punct = bool(re.search(r"[\.\?\!\:\;]$", line_stripped))
        next_lower = bool(re.match(rf"^\s*{LOWER_CY_LAT}", next_line))

        if (
            line_stripped
            and next_line.strip()
            and not ends_punct
            and next_lower
            and not is_heading(line_stripped)
            and not is_heading(next_stripped)
            and not is_list_item(line_stripped)
            and not is_list_item(next_stripped)
            and not is_page_marker(line_stripped)
            and not is_page_marker(next_stripped)
        ):
            joined = line_stripped + " " + next_stripped
            if len(join_samples) < 10:
                join_samples.append({
                    "type": "join",
                    "before": line_stripped + "\n" + next_stripped,
                    "after": joined,
                })
            report["lines_joined"] += 1
            lines[i + 1] = joined
        else:
            joined_lines.append(line)
        i += 1

    if lines:
        if not joined_lines or joined_lines[-1] != lines[-1]:
            if lines[-1] != (joined_lines[-1] if joined_lines else None):
                joined_lines.append(lines[-1])

    normalized_lines, removed = normalize_blank_lines(joined_lines)
    report["blank_lines_removed"] += removed

    return "\n".join(normalized_lines).strip() + "\n", report, (hyphen_samples, join_samples)


def find_txt_files(source_dir: Path):
    txts = [p for p in source_dir.glob("*.txt") if p.is_file()]
    txts = [p for p in txts if not p.name.endswith(".clean.txt")]
    if any("chapter" in p.name.lower() for p in txts):
        txts = [p for p in txts if "chapter" in p.name.lower()]
    return sorted(txts)

def read_text_best(path: Path) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return data.decode("cp1251", errors="replace")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=".", help="Input folder with source TXT files")
    parser.add_argument("--output", default="_clean_text", help="Output folder")
    args = parser.parse_args()

    source_dir = Path(args.input)
    if not source_dir.exists():
        raise SystemExit(f"Input folder not found: {source_dir}")

    txt_files = find_txt_files(source_dir)
    if not txt_files:
        raise SystemExit(
            "No .txt files found. Set --input to the folder with chapter TXT files."
        )

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    report = {
        "hyphen_fixes": 0,
        "lines_joined": 0,
        "blank_lines_removed": 0,
        "files_processed": 0,
    }
    all_hyphen_samples = []
    all_join_samples = []

    for txt in txt_files:
        if txt.name.endswith(".clean.txt"):
            continue
        text = read_text_best(txt)
        cleaned, rep, samples = clean_text(text)
        for key in ["hyphen_fixes", "lines_joined", "blank_lines_removed"]:
            report[key] += rep.get(key, 0)
        report["files_processed"] += 1
        all_hyphen_samples.extend(samples[0])
        all_join_samples.extend(samples[1])

        out_name = txt.stem + ".clean.txt"
        out_path = output_dir / out_name
        out_path.write_text(cleaned, encoding="utf-8")

    report_path = Path("cleaning_report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    samples_path = Path("before_after_samples.md")
    sample_chunks = (all_hyphen_samples[:5] + all_join_samples[:5])[:10]
    with samples_path.open("w", encoding="utf-8") as f:
        f.write("# Before/After Samples\n\n")
        for idx, sample in enumerate(sample_chunks, 1):
            f.write(f"## Sample {idx} ({sample['type']})\n\n")
            f.write("Before:\n\n")
            f.write("```text\n")
            f.write(sample["before"] + "\n")
            f.write("```\n\n")
            f.write("After:\n\n")
            f.write("```text\n")
            f.write(sample["after"] + "\n")
            f.write("```\n\n")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
