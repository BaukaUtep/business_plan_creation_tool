import json
import re
from pathlib import Path

SECTION_TITLES = [
    "Резюме",
    "Описание бизнеса",
    "Анализ рынка",
    "Маркетинговый план",
    "План продаж",
    "Производственный план",
    "Организационный план",
    "Финансовый план",
    "Риски и гарантии",
]


def main():
    plan_path = Path("generated_full_plan.txt")
    if not plan_path.exists():
        raise SystemExit("generated_full_plan.txt not found")

    text = plan_path.read_text(encoding="utf-8")

    missing = [s for s in SECTION_TITLES if f"# {s}" not in text]
    citation_hits = len(re.findall(r"\[[^\]]+,\s*стр\.\s*[^\]]+\]", text))
    has_assumptions = bool(re.search(r"допущ", text, re.IGNORECASE))

    report = {
        "missing_sections": missing,
        "citation_count": citation_hits,
        "has_assumptions": has_assumptions,
        "status": "ok" if not missing else "incomplete",
    }

    Path("validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
