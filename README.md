# Business Plan Generator

This repo generates a narrative business plan using RAG + Gemini and can export to DOCX and/or Excel template formats.

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up environment variables (choose one method):

**Option A: Using `.env` file** (recommended)
```bash
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-2.5-flash
GEMINI_ALLOW_FALLBACK=false
```

**Option B: Set environment variables directly**

PowerShell:
```powershell
$env:GEMINI_API_KEY = "your_api_key_here"
# Optional: force mock mode (no API key required)
$env:LLM_MODE = "mock"
```

Bash:
```bash
export GEMINI_API_KEY="your_api_key_here"
# Optional: force mock mode (no API key required)
export LLM_MODE="mock"
```

**Note:** The API key is resolved in this order:
1. `GOOGLE_API_KEY`
2. `GEMINI_API_KEY`
3. `GENAI_API_KEY`

## Usage

### 🌐 Web UI (Recommended for Non-Technical Users)

Launch the interactive web interface:
```bash
streamlit run app.py
```

The web UI will open in your browser (usually at `http://localhost:8501`) with:
- ✅ **Easy preset selection** from dropdown menu
- ✅ **Visual configuration** for title and location
- ✅ **Checkbox options** for output formats
- ✅ **Real-time progress** indicators
- ✅ **Direct download** buttons for generated files
- ✅ **No command-line knowledge** required

**Perfect for:**
- Business owners and entrepreneurs
- Non-technical users
- Quick iterations and testing
- Visual feedback during generation

### 💻 Command-Line Interface (For Developers)

For automated workflows and scripting:

#### Generate DOCX and XLSX template:
```bash
python scripts/generate_full_plan.py --preset medical_centre --force --docx --xlsx-template
```

#### Generate only DOCX:
```bash
python scripts/generate_full_plan.py --preset coffee --force --docx --title "Coffee Shop Business Plan" --location "Almaty, Kazakhstan"
```

#### Generate only XLSX template:
```bash
python scripts/generate_full_plan.py --preset restaurant --force --xlsx-template
```

### Command-line Options

- `--preset PRESET` - Business preset key from `presets.yaml` (required)
- `--force` - Force regeneration of all sections
- `--docx` - Generate business plan DOCX
- `--xlsx-template` - Generate universal financials Excel template
- `--title "TITLE"` - Custom title for DOCX (default: from preset)
- `--location "LOCATION"` - Location for DOCX title page (default: "Казахстан")
- `--mock` - Use mock LLM mode (no API key required)

### Output Location

All outputs are saved to timestamped directories:
```
outputs/<preset_YYYYMMDD_HHMMSS>/
├── business_plan.docx           # Business plan document
└── financials_template.xlsx     # Financial template
```

### YAML-driven Formats

You can also configure output formats in `presets.yaml`:
```yaml
output_formats: [docx, xlsx_template]
```

## DOCX Features
- Title page with business name, location, and date
- Table of contents (update fields in Word to populate)
- Formatted sections with headings
- Tables for financial data and assumptions

## Project Structure

```
business_plan_project/
├── src/                    # Source code
│   ├── core/              # Core modules (LLM, config)
│   ├── rag/               # RAG functionality
│   ├── export/            # Export modules (DOCX, XLSX)
│   └── utils/             # Utilities
├── data/                  # Data files
│   ├── raw/              # Source PDFs
│   └── processed/        # Processed text
├── scripts/              # Entry point scripts
├── tests/                # Test files
├── prompts/              # Prompt templates
├── rag/                  # RAG chunks and index
└── outputs/              # Generated outputs
```
