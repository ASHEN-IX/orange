"""Export deterministic synthetic CX PULSE records to JSON."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.data.provider import get_dataset
from app.settings import get_settings


def serialize_date(value: object) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="data/fixtures/cx-pulse-synthetic.json",
        help="Output JSON path, or '-' to write to stdout.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing output file.",
    )
    args = parser.parse_args()

    payload = asdict(get_dataset(get_settings()))
    encoded = json.dumps(payload, default=serialize_date, indent=2)
    if args.output == "-":
        print(encoded)
        return 0

    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    if output.exists() and not args.force:
        parser.error(f"{output} already exists; pass --force to replace it.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(encoded + "\n", encoding="utf-8")
    print(f"Wrote deterministic synthetic fixtures to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
