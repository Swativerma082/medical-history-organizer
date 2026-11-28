"""CLI script to extract MedicalSummary JSON from one file or a folder of files.

Examples:
    python scripts/run_extraction.py samples/03_discharge_summary.txt
    python scripts/run_extraction.py samples/ --limit 3
"""

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Callable

# Allow running directly via `python scripts/run_extraction.py`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.extractor import (
    IMAGE_MIME_TYPES,
    TEXT_EXTENSIONS,
    ConfigurationError,
    ExtractionError,
    extract_summary,
)
from app.models import MedicalSummary

SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | set(IMAGE_MIME_TYPES.keys())
DEFAULT_BATCH_DELAY_SECONDS = 2.0


def _collect_input_files(target: Path, limit: int | None) -> list[Path]:
    """Return a single file or up to `limit` supported files in a directory."""
    if target.is_file():
        return [target]
    if target.is_dir():
        files = sorted(
            item
            for item in target.iterdir()
            if item.is_file() and item.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        return files[:limit] if limit is not None else files
    return [target]


def run_batch(
    files: list[Path],
    *,
    delay_seconds: float = DEFAULT_BATCH_DELAY_SECONDS,
    extractor_fn: Callable[[Path], MedicalSummary | ExtractionError] = extract_summary,
) -> list[dict]:
    """Extract a list of files, pausing briefly between files to protect rate limits."""
    results: list[dict] = []
    for index, file_path in enumerate(files):
        if index > 0 and delay_seconds > 0:
            time.sleep(delay_seconds)
        results.append(extractor_fn(file_path).model_dump())
    return results


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Extract structured ER-ready medical JSON using Gemini."
    )
    parser.add_argument(
        "path",
        help="Path to a single medical document or a directory of documents.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of files to process when running on a directory.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_BATCH_DELAY_SECONDS,
        help="Seconds to pause between files during batch runs (default: 2.0).",
    )
    return parser.parse_args()


def main() -> int:
    """Run extraction on the requested file(s) and print JSON output."""
    args = parse_args()
    if args.limit is not None and args.limit < 1:
        print("Error: --limit must be at least 1.", file=sys.stderr)
        return 1
    if args.delay < 0:
        print("Error: --delay cannot be negative.", file=sys.stderr)
        return 1

    target = Path(args.path)
    files = _collect_input_files(target, args.limit)
    if not files:
        print(f"No supported documents found in {target}.", file=sys.stderr)
        return 1

    try:
        if len(files) == 1 and target.is_file():
            result = extract_summary(files[0])
            print(result.model_dump_json(indent=2))
            return 0

        batch_results = run_batch(files, delay_seconds=args.delay)
        print(json.dumps(batch_results, indent=2))
        return 0
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
