"""CLI script to import a curated JSON or CSV Indian startup dataset into SQLite."""

import argparse
from pathlib import Path
import sys

# Allow executing via `python scripts/import_curated_data.py` or `python -m scripts.import_curated_data`
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import SessionLocal, init_db
from app.services.importer import import_curated_dataset, load_curated_dataset


def main() -> int:
    parser = argparse.ArgumentParser(description="Import curated Indian startups & founders into LaunchReach SQLite.")
    parser.add_argument(
        "--file",
        default=str(BACKEND_ROOT / "data" / "curated_indian_startups.json"),
        help="Path to curated .json or .csv dataset file.",
    )
    parser.add_argument(
        "--replace-demo",
        action="store_true",
        help="Remove illustrative demo records before importing curated startups.",
    )
    args = parser.parse_args()

    dataset_path = Path(args.file)
    if not dataset_path.exists():
        print(f"ERROR: Dataset file not found: {dataset_path}", file=sys.stderr)
        return 1

    init_db()
    dataset = load_curated_dataset(dataset_path)
    with SessionLocal() as db:
        summary = import_curated_dataset(db, dataset, replace_demo=args.replace_demo)

    print(
        f"Import complete: "
        f"startups created={summary.startups_created}, updated={summary.startups_updated}; "
        f"founders created={summary.founders_created}, updated={summary.founders_updated}; "
        f"sources={summary.sources_written}; demo_removed={summary.demo_startups_removed}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
