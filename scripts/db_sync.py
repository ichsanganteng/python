"""CLI sinkronisasi database ke Hugging Face Dataset (lihat src/utils/db_sync.py).

    python scripts/db_sync.py restore [--force] [--quiet]
    python scripts/db_sync.py upload
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.utils import db_sync  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["restore", "upload", "status"])
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    if args.action == "restore":
        db_sync.restore(force=args.force, quiet=args.quiet)
    elif args.action == "upload":
        print("Berhasil" if db_sync.upload_now() else "Tidak diunggah (nonaktif atau gagal; lihat logs/app.log)")
    else:
        print(db_sync.status())


if __name__ == "__main__":
    main()
