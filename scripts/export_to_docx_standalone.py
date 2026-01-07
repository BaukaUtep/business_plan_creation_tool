"""
Standalone script to export text files to DOCX format.

Usage:
    python export_to_docx_standalone.py --input generated_full_plan.txt --output business_plan.docx
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

# Add project root to Python path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.export.to_docx import export_to_docx


def main():
    parser = argparse.ArgumentParser(description="Export text file to DOCX format")
    parser.add_argument("--input", required=True, help="Input text file path")
    parser.add_argument("--output", required=True, help="Output DOCX file path")
    parser.add_argument("--title", default="Бизнес-план", help="Document title")
    parser.add_argument("--location", default="Казахстан", help="Location for title page")
    args = parser.parse_args()

    # Resolve paths relative to project root
    input_path = PROJECT_ROOT / args.input
    output_path = PROJECT_ROOT / args.output

    # Check if input file exists
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        sys.exit(1)

    # Read input text
    print(f"Reading input: {input_path}")
    text = input_path.read_text(encoding="utf-8")

    # Generate DOCX
    date_str = datetime.now().strftime("%Y-%m-%d")
    print(f"Generating DOCX: {output_path}")
    print(f"Title: {args.title}")
    print(f"Location: {args.location}")
    print(f"Date: {date_str}")

    export_to_docx(text, output_path, args.title, args.location, date_str)

    print(f"✓ DOCX generated successfully: {output_path}")


if __name__ == "__main__":
    main()
