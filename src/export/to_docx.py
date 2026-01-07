from pathlib import Path
import re


def bold_cell(cell):
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.bold = True


def set_table_borders(table):
    """Set black borders for table"""
    try:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
    except Exception:
        return

    tbl = table._element
    tbl_pr = tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, tbl_pr)

    # Create table borders element
    tbl_borders = OxmlElement("w:tblBorders")

    # Define border types
    border_types = ["top", "left", "bottom", "right", "insideH", "insideV"]

    for border_type in border_types:
        border = OxmlElement(f"w:{border_type}")
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "4")  # Border size (1/8 pt, so 4 = 0.5pt)
        border.set(qn("w:space"), "0")
        border.set(qn("w:color"), "000000")  # Black color
        tbl_borders.append(border)

    tbl_pr.append(tbl_borders)


def add_page_numbers(section):
    try:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
    except Exception:
        return

    footer = section.footer
    paragraph = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    paragraph.alignment = 1

    run = paragraph.add_run()
    fld_char_begin = OxmlElement("w:fldChar")
    fld_char_begin.set(qn("w:fldCharType"), "begin")

    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"

    fld_char_end = OxmlElement("w:fldChar")
    fld_char_end.set(qn("w:fldCharType"), "end")

    run._r.append(fld_char_begin)
    run._r.append(instr_text)
    run._r.append(fld_char_end)


def is_separator_row(row: list[str]) -> bool:
    """Check if a row is a markdown table separator (contains only dashes, colons, and spaces)"""
    if not row:
        return False
    for cell in row:
        # Remove whitespace and alignment colons
        cleaned = cell.strip().replace(":", "")
        # If the cell is not empty and not all dashes, it's not a separator
        if cleaned and not re.match(r"^-+$", cleaned):
            return False
    return True


def split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]

    cols = [c.strip() for c in stripped.split("|")]
    return cols


def apply_document_theme(doc):
    try:
        from docx.shared import Cm, Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except Exception:
        return

    for section in doc.sections:
        section.page_height = Cm(29.7)
        section.page_width = Cm(21.0)
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.paragraph_format.first_line_indent = Cm(0.5)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    h1 = styles["Heading 1"]
    h1.font.name = "Calibri"
    h1.font.size = Pt(14)
    h1.font.bold = True
    h1.paragraph_format.space_before = Pt(12)
    h1.paragraph_format.space_after = Pt(6)

    h2 = styles["Heading 2"]
    h2.font.name = "Calibri"
    h2.font.size = Pt(12)
    h2.font.bold = True
    h2.paragraph_format.space_before = Pt(10)
    h2.paragraph_format.space_after = Pt(4)


def build_title_page(doc, title: str, location: str, date_str: str):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("БИЗНЕС-ПЛАН")
    run.bold = True
    run.font.size = Pt(20)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(16)

    if location:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(location)
        run.font.size = Pt(12)

    if date_str:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(date_str)
        run.font.size = Pt(12)

    doc.add_page_break()


def build_toc_page(doc):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    title = doc.add_paragraph("СОДЕРЖАНИЕ")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.style = "Heading 1"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT

    fld_simple = OxmlElement("w:fldSimple")
    fld_simple.set(qn("w:instr"), 'TOC \\o "1-2" \\h \\z \\u')
    p._p.append(fld_simple)

    doc.add_page_break()


def normalize_heading(text: str) -> str:
    s = text.strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[:;.,]+$", "", s)
    return s.upper()


def extract_section_titles(lines: list[str]) -> list[str]:
    titles = []
    seen = set()
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped != stripped.upper():
            continue
        if not re.search(r"[A-ZА-ЯЁ]", stripped):
            continue
        key = normalize_heading(stripped)
        if key in seen:
            continue
        seen.add(key)
        titles.append(stripped)
    return titles


def export_to_docx(text: str, output_path: Path, title: str, location: str, date_str: str):
    try:
        from docx import Document
        from docx.enum.section import WD_SECTION
    except Exception as exc:
        raise SystemExit("python-docx is required to export to .docx") from exc

    doc = Document()
    apply_document_theme(doc)
    build_title_page(doc, title, location, date_str)
    build_toc_page(doc)

    content_section = doc.add_section(WD_SECTION.NEW_PAGE)
    content_section.page_number_start = 1

    lines = text.splitlines()
    i = 0
    section_titles = extract_section_titles(lines)
    section_title_keys = {normalize_heading(t) for t in section_titles}
    emitted_sections = set()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        key = normalize_heading(stripped)
        if key in section_title_keys:
            if key in emitted_sections:
                i += 1
                continue
            emitted_sections.add(key)
            doc.add_heading(stripped, level=1)
            i += 1
            j = i
            while j < len(lines) and lines[j].strip() == "":
                j += 1
            if j < len(lines) and normalize_heading(lines[j]) == key:
                i = j + 1
            else:
                i = j
            continue

        if stripped.startswith("|") and "|" in stripped:
            table_lines = []
            j = i
            while j < len(lines) and "|" in lines[j]:
                table_lines.append(lines[j])
                j += 1

            rows = []
            for tl in table_lines:
                row = split_table_row(tl)
                if row and not is_separator_row(row):
                    rows.append(row)

            if rows:
                max_cols = max(len(r) for r in rows)
                if max_cols == 0:
                    i = j
                    continue
                table = doc.add_table(rows=1, cols=max_cols)
                hdr_cells = table.rows[0].cells
                header = rows[0] + [""] * (max_cols - len(rows[0]))
                for idx, val in enumerate(header[:max_cols]):
                    hdr_cells[idx].text = val
                    bold_cell(hdr_cells[idx])
                for r in rows[1:]:
                    row_cells = table.add_row().cells
                    padded = r + [""] * (max_cols - len(r))
                    for idx, val in enumerate(padded[:max_cols]):
                        row_cells[idx].text = val
                # Set black borders for the table
                set_table_borders(table)
            i = j
            continue

        cleaned = stripped
        md_heading = False
        if re.match(r"^#{1,6}\s+", cleaned):
            cleaned = re.sub(r"^#{1,6}\s+", "", cleaned)
            md_heading = True
        cleaned = cleaned.replace("**", "")
        cleaned = cleaned.replace("`", "")
        cleaned = cleaned.replace("*", "")
        cleaned = cleaned.replace("|", " ")

        if cleaned:
            cleaned_key = normalize_heading(cleaned)
            if cleaned_key in section_title_keys:
                i += 1
                continue
            if md_heading and cleaned_key not in section_title_keys:
                doc.add_heading(cleaned, level=2)
            else:
                doc.add_paragraph(cleaned, style="Normal")
        else:
            doc.add_paragraph("", style="Normal")
        i += 1

    add_page_numbers(content_section)
    doc.save(output_path)


def main():
    import argparse
    from datetime import datetime

    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="generated_full_plan.txt")
    parser.add_argument("--output", default="business_plan_full.docx")
    parser.add_argument("--title", default="Бизнес-план")
    parser.add_argument("--location", default="Казахстан")
    parser.add_argument("--date", default="")
    args = parser.parse_args()

    src = Path(args.input)
    if not src.exists():
        raise SystemExit(f"Input file not found: {src}")

    date_str = args.date or datetime.now().strftime("%Y-%m-%d")
    export_to_docx(src.read_text(encoding="utf-8"), Path(args.output), args.title, args.location, date_str)


if __name__ == "__main__":
    main()
