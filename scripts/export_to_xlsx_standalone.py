"""
Standalone script to generate XLSX financial template.

Usage:
    python export_to_xlsx_standalone.py --output financials.xlsx
    python export_to_xlsx_standalone.py --output financials.xlsx --currency USD --months 24
"""
import argparse
import sys
from pathlib import Path

# Add project root to Python path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.export.to_xlsx import export_template_xlsx


def main():
    parser = argparse.ArgumentParser(description="Generate XLSX financial template")
    parser.add_argument("--output", required=True, help="Output XLSX file path")
    parser.add_argument("--currency", default="KZT", help="Currency code (default: KZT)")
    parser.add_argument("--months", type=int, default=12, help="Forecast horizon in months (default: 12)")
    args = parser.parse_args()

    # Resolve path relative to project root
    output_path = PROJECT_ROOT / args.output

    print(f"Generating XLSX template: {output_path}")
    print(f"Currency: {args.currency}")
    print(f"Horizon: {args.months} months")

    export_template_xlsx(output_path, currency=args.currency, horizon_months=args.months)

    print(f"✓ XLSX template generated successfully: {output_path}")


if __name__ == "__main__":
    main()
