"""CLI: python -m src.products --source PATH [--target PATH]."""
from __future__ import annotations

import argparse
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from src.config import get_path
from src.products.importer import import_snapshot
from src.products.tech_scraper_bridge import import_tech_scraper_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description="Impor snapshot SQLite scraper produk lama.")
    parser.add_argument("--source", type=Path, required=True, help="Database SQLite scraper lama")
    parser.add_argument("--target", type=Path, help="Database produk tujuan")
    parser.add_argument("--tech-scraper", action="store_true", help="Petakan snapshot mentah Tech Scraper V4.x")
    args = parser.parse_args()
    try:
        importer = import_tech_scraper_snapshot if args.tech_scraper else import_snapshot
        result = importer(args.source, args.target or get_path("products_database"))
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"Impor gagal: {exc}\n")
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
