"""Inisialisasi database SQLite (membuat seluruh tabel dan mengisi job_sources).

Jalankan: python scripts/init_db.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.database.connection import init_db  # noqa: E402


def main() -> None:
    path = init_db()
    print(f"Database siap: {path}")


if __name__ == "__main__":
    main()
