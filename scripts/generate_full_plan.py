import argparse
import json
import logging
import re
import sys
import time
from datetime import datetime
from pathlib import Path

# Add project root to Python path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.rag import retrieve as rag_retrieve
from src.core import llm_client, llm_config, config

# Configure logging with UTF-8 support for Windows console

# File handler with UTF-8 encoding
file_handler = logging.FileHandler('generate_plan.log', encoding='utf-8')
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))

# Stream handler with UTF-8 encoding for console
stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setLevel(logging.INFO)
stream_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))

# Configure root logger
logging.basicConfig(
    level=logging.INFO,
    handlers=[file_handler, stream_handler]
)
logger = logging.getLogger(__name__)

# Reconfigure stdout/stderr to use UTF-8 on Windows
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

SECTION_TITLES = [
    "РЕЗЮМЕ",
    "ОПИСАНИЕ БИЗНЕСА",
    "АНАЛИЗ РЫНКА",
    "МАРКЕТИНГОВЫЙ ПЛАН",
    "ПЛАН ПРОДАЖ",
    "ПРОИЗВОДСТВЕННЫЙ ПЛАН",
    "ОРГАНИЗАЦИОННЫЙ ПЛАН",
    "ФИНАНСОВЫЙ ПЛАН",
    "РИСКИ И ГАРАНТИИ",
]

REQUIRED_FIELDS = [
    "business_type",
    "business_name",
    "product",
    "customers",
    "pricing",
    "costs",
    "team",
    "funding",
]


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def load_presets(path: Path) -> dict:
    try:
        import yaml
    except Exception as exc:
        raise SystemExit("PyYAML is required. Install with: pip install PyYAML") from exc

    if not path.exists():
        raise SystemExit(f"Presets file not found: {path}")

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise SystemExit("presets.yaml must be a mapping of preset_name -> fields.")
    return data


def validate_preset(preset_name: str, preset: dict):
    if not isinstance(preset, dict):
        raise ValueError(f"Preset '{preset_name}' must be a mapping.")
    missing = [f for f in REQUIRED_FIELDS if not preset.get(f)]
    if missing:
        raise ValueError(f"Preset '{preset_name}' missing required fields: {', '.join(missing)}")


def remove_citations(text: str) -> str:
    text = re.sub(r"\[[^\]]*стр\.[^\]]*\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\[[^\]]*pages[^\]]*\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\[[^\]]*source_file[^\]]*\]", "", text, flags=re.IGNORECASE)
    return text


def remove_placeholders(text: str) -> str:
    placeholders = [
        "business",
        "customer",
        "pricing",
        "funding",
        "team",
        "product",
        "costs",
        "business_data",
    ]
    for p in placeholders:
        text = re.sub(rf"\[[^\]]*{p}[^\]]*\]", "", text, flags=re.IGNORECASE)
    return text


def strip_markdown(text: str) -> str:
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)
    text = text.replace("**", "")
    text = text.replace("`", "")
    return text


def localize_kz(text: str) -> str:
    text = text.replace("ООО", "ТОО")
    text = re.sub(r"\bруб\.?\b", "KZT", text, flags=re.IGNORECASE)
    text = text.replace("RUB", "KZT")
    return text


def clean_spacing(text: str) -> str:
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\n\s+", "\n", text)
    return text.strip()


def clean_for_entrepreneur(text: str) -> str:
    text = remove_citations(text)
    text = remove_placeholders(text)
    text = strip_markdown(text)
    text = localize_kz(text)
    text = clean_spacing(text)
    return text


def build_prompt(section_name: str, business_profile: dict, retrieved_chunks: list, mode: str) -> str:
    if mode == "entrepreneur_kz":
        template = load_text(PROJECT_ROOT / "prompts/section_writer_entrepreneur_kz.txt")
        table_requirements = {
            "РЕЗЮМЕ": [
                "Project snapshot: Business type, City, Format, Target audience, Legal form, Currency",
                "Key financial highlights: Monthly revenue, Monthly profit, Break-even point, Initial investment",
                "Key risks & mitigations: Risk, Mitigation",
            ],
            "ОПИСАНИЕ БИЗНЕСА": [
                "Business model overview: Product/service, Clients, Revenue model, Pricing logic",
                "Products/services list: Name, Description, Share of sales, Price range",
                "Operating assumptions: Location, Working days, Hours, Capacity assumptions",
            ],
            "АНАЛИЗ РЫНКА": [
                "Target audience segments: Segment, Description, Estimated size, Frequency of purchase",
                "Local market size assumptions: Metric, Conservative, Base, Optimistic",
                "Competitor snapshot: Type of competitor, Avg price, Strengths, Weaknesses",
            ],
            "МАРКЕТИНГОВЫЙ ПЛАН": [
                "Marketing channels: Channel, Goal, Monthly budget, Expected effect",
                "Pricing strategy: Product group, Avg price, Rationale",
                "Promotion calendar: Action, Frequency, Purpose",
            ],
            "ПЛАН ПРОДАЖ": [
                "Sales assumptions: Clients/day, Avg check, Conversion, Growth rate",
                "Monthly sales forecast: Month, Clients, Revenue",
                "Sales channels: Channel, Share, Notes",
            ],
            "ПРОИЗВОДСТВЕННЫЙ ПЛАН": [
                "Key operational processes: Process, Description, Responsibility",
                "Equipment & resources: Item, Purpose, Quantity",
                "Capacity assumptions: Metric, Value, Comment",
            ],
            "ОРГАНИЗАЦИОННЫЙ ПЛАН": [
                "Organizational structure: Role, Headcount, Key responsibilities",
                "Staffing assumptions: Position, Salary, Schedule",
                "Key management processes: Process, Frequency, Responsible",
            ],
            "ФИНАНСОВЫЙ ПЛАН": [
                "Key assumptions",
                "CAPEX",
                "Monthly P&L",
                "Cash Flow",
                "Break-even analysis",
            ],
            "РИСКИ И ГАРАНТИИ": [
                "Risk register: Risk, Probability, Impact, Mitigation",
                "Operational guarantees: Area, Control mechanism",
            ],
        }
        reqs = "\n".join([f"- {r}" for r in table_requirements.get(section_name, [])])
        return (
            template
            + "\n\n"
            + f"Исходные данные бизнеса: {json.dumps(business_profile, ensure_ascii=False)}\n\n"
            + "Структурируй информацию в таблицах (можно в виде таблиц с разделителем |).\n"
            + "После каждой таблицы добавь 1-2 коротких предложения с выводом для предпринимателя.\n"
            + "Нужно минимум 1 таблица на раздел, а для раздела с требованиями — таблицы по каждому пункту.\n"
            + f"Требуемые таблицы:\n{reqs}\n\n"
            + f"Раздел: {section_name}\n"
        )

    citations_block = llm_client.format_chunk_citations(retrieved_chunks)
    return (
        "Ты эксперт по бизнес-планированию для малого и среднего бизнеса.\n\n"
        f"Исходные данные бизнеса: {json.dumps(business_profile, ensure_ascii=False)}\n\n"
        "Руководство из книги (цитируй фрагменты в формате [source_file, стр. X-Y]):\n"
        f"{citations_block}\n\n"
        f"Задача: Напиши раздел бизнес-плана \"{section_name}\".\n\n"
        "Требования:\n\n"
        "Пиши на русском, для МСБ.\n\n"
        "Используй данные из руководства.\n\n"
        "Если данных нет, явно укажи допущения.\n\n"
        "Включи таблицы с расчетами где уместно.\n\n"
        "Раздел:\n"
        "text\n"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--preset", required=True, help="Business preset key from presets.yaml")
    parser.add_argument("--xlsx-template", action="store_true", help="Generate universal financials template XLSX")
    parser.add_argument("--docx", action="store_true", help="Generate business plan DOCX")
    parser.add_argument("--title", default="", help="Business plan title for DOCX (default: from preset)")
    parser.add_argument("--location", default="Казахстан", help="Location for DOCX title page")
    args = parser.parse_args()

    # Use absolute paths relative to project root
    out_dir = PROJECT_ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "plan_state.json"

    logger.info(f"Starting business plan generation with preset: {args.preset}")
    mode = config.OUTPUT_MODE
    presets = load_presets(PROJECT_ROOT / "presets.yaml")
    if args.preset not in presets:
        available = ", ".join(sorted(presets.keys()))
        logger.error(f"Preset '{args.preset}' not found")
        raise ValueError(f"Preset '{args.preset}' not found. Available presets: {available}")

    business_profile = presets[args.preset]
    validate_preset(args.preset, business_profile)
    business_type = business_profile.get("business_type", "")

    logger.info(f"Loaded preset: {args.preset}, Business type: {business_type}")
    sys.stdout.buffer.write(f"Loaded preset: {args.preset}\n".encode("utf-8", errors="backslashreplace"))
    sys.stdout.buffer.write(f"Business type: {business_type}\n".encode("utf-8", errors="backslashreplace"))

    state = {}
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        logger.debug(f"Loaded existing state from {state_path}")

    if "sections" not in state:
        state["sections"] = {}

    generated = []
    skipped = []

    for section in SECTION_TITLES:
        if not args.force and section in state["sections"] and state["sections"][section].get("text"):
            logger.info(f"Skipping existing section: {section}")
            skipped.append(section)
            continue

        logger.info(f"Generating section: {section}")
        retrieved = rag_retrieve.retrieve(section, k=6, business_type=business_type)
        logger.debug(f"Retrieved {len(retrieved)} chunks for section: {section}")
        prompt = build_prompt(section, business_profile, retrieved, mode)

        try:
            draft = llm_client.generate_text(load_text(PROJECT_ROOT / "prompts/system.txt"), prompt)
            model_used = "gemini"
            logger.info(f"Successfully generated section: {section}")
        except Exception as exc:
            logger.error(f"Failed to generate section '{section}': {type(exc).__name__}: {exc}")
            state["sections"][section] = {
                "title": section,
                "text": "",
                "citations": llm_client.format_chunk_citations(retrieved),
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "model": "gemini",
                "query": section,
                "error": str(exc),
            }
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            sys.stdout.buffer.write(
                f"Error generating section '{section}': {exc}\n".encode("utf-8", errors="backslashreplace")
            )
            break

        final_text = draft
        if mode == "entrepreneur_kz":
            final_text = clean_for_entrepreneur(draft)

        state["sections"][section] = {
            "title": section,
            "text": final_text.strip(),
            "raw_text": draft.strip(),
            "citations": llm_client.format_chunk_citations(retrieved),
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model": model_used,
            "query": section,
        }
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        generated.append(section)

    output = []
    for section in SECTION_TITLES:
        sec = state["sections"].get(section, {})
        text = sec.get("text", "")
        if not text:
            continue
        output.append(section)
        output.append(text)
        output.append("")

    full_text = "\n".join(output).strip() + "\n"
    (PROJECT_ROOT / "generated_full_plan.txt").write_text(full_text, encoding="utf-8")

    if mode == "entrepreneur_kz":
        note = (
            "Примечание: точный налоговый режим и требования к разрешениям зависят от региона, "
            "их стоит подтвердить у местного бухгалтера/юриста."
        )
        (PROJECT_ROOT / "generated_full_plan.txt").write_text(full_text + "\n" + note + "\n", encoding="utf-8")

    output_formats = business_profile.get("output_formats") or ["docx"]
    if isinstance(output_formats, str):
        output_formats = [output_formats]
    if args.xlsx_template and "xlsx_template" not in output_formats:
        output_formats.append("xlsx_template")
    if args.docx and "docx" not in output_formats:
        output_formats.append("docx")

    # Create outputs directory with timestamp
    job_id = f"{args.preset}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    outputs_dir = PROJECT_ROOT / "outputs" / job_id
    outputs_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"Created output directory: {outputs_dir}")

    exported = []

    # Export DOCX
    if "docx" in output_formats:
        logger.info("Generating DOCX document")
        from src.export.to_docx import export_to_docx

        docx_path = outputs_dir / "business_plan.docx"
        title = args.title or business_profile.get("business_name", "Бизнес-план")
        date_str = datetime.now().strftime("%Y-%m-%d")
        export_to_docx(full_text, docx_path, title, args.location, date_str)
        exported.append(str(docx_path))
        logger.info(f"DOCX generated: {docx_path}")

    # Export XLSX template
    if "xlsx_template" in output_formats:
        logger.info("Generating XLSX template")
        from src.export.to_xlsx import export_template_xlsx

        xlsx_path = outputs_dir / "financials_template.xlsx"
        export_template_xlsx(xlsx_path, currency="KZT", horizon_months=12)
        exported.append(str(xlsx_path))
        logger.info(f"XLSX generated: {xlsx_path}")

    status = "completed" if len(state["sections"]) >= len(SECTION_TITLES) else "remaining"
    logger.info(f"Generation complete. Status: {status}, Generated: {len(generated)}, Skipped: {len(skipped)}, Exported: {len(exported)}")
    sys.stdout.buffer.write(f"Mode: {mode}\n".encode("utf-8", errors="backslashreplace"))
    sys.stdout.buffer.write(
        f"Model used: gemini\n".encode("utf-8", errors="backslashreplace")
    )
    sys.stdout.buffer.write(
        f"Generated sections: {', '.join(generated) if generated else 'none'}\n".encode(
            "utf-8", errors="backslashreplace"
        )
    )
    sys.stdout.buffer.write(
        f"Skipped sections: {', '.join(skipped) if skipped else 'none'}\n".encode("utf-8", errors="backslashreplace")
    )
    sys.stdout.buffer.write(f"Status: {status}\n".encode("utf-8", errors="backslashreplace"))
    if exported:
        sys.stdout.buffer.write(f"Outputs: {', '.join(exported)}\n".encode("utf-8", errors="backslashreplace"))


if __name__ == "__main__":
    main()
