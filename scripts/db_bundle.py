"""Bagikan / terima database antar anggota tim sebagai bundel ZIP dengan checksum dan manifest skema.

    python scripts\db_bundle.py export --kind products                 # -> dist\voicejob_products_<waktu>.zip
    python scripts\db_bundle.py export --kind jobs --out E:\share
    python scripts\db_bundle.py inspect --bundle dist\voicejob_products_20261220_120000.zip
    python scripts\db_bundle.py import --bundle dist\voicejob_products_20261220_120000.zip            # merge (aman)
    python scripts\db_bundle.py import --bundle ... --mode replace                                    # ganti DB lokal (backup dulu)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.database.bundle import export_bundle, import_bundle, inspect_bundle  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Bundel distribusi database VoiceJob AI")
    sub = parser.add_subparsers(dest="action", required=True)
    exp = sub.add_parser("export")
    exp.add_argument("--kind", choices=["products", "jobs"], required=True)
    exp.add_argument("--out", type=Path, default=None, help="Folder tujuan (default: dist/)")
    exp.add_argument("--db", type=Path, default=None)
    exp.add_argument("--note", default="")
    ins = sub.add_parser("inspect")
    ins.add_argument("--bundle", type=Path, required=True)
    imp = sub.add_parser("import")
    imp.add_argument("--bundle", type=Path, required=True)
    imp.add_argument("--mode", choices=["merge", "replace"], default="merge")
    imp.add_argument("--target", type=Path, default=None)
    imp.add_argument("--force", action="store_true", help="Abaikan ketidakcocokan skema (tidak disarankan)")
    args = parser.parse_args()

    if args.action == "export":
        bundle = export_bundle(args.kind, args.out, args.db, note=args.note)
        info = inspect_bundle(bundle)
        print(f"Bundel dibuat: {bundle} ({bundle.stat().st_size / 1_048_576:.2f} MB)")
        print(f"sha256: {info['manifest']['sha256']}")
        print(f"Tabel : {info['manifest']['tables']}")
        return
    if args.action == "inspect":
        info = inspect_bundle(args.bundle)
        print(json.dumps({k: v for k, v in info.items() if k != "manifest"}, ensure_ascii=False, indent=2))
        print(json.dumps({k: v for k, v in info["manifest"].items() if k != "schema"}, ensure_ascii=False, indent=2))
        return
    try:
        result = import_bundle(args.bundle, mode=args.mode, target_db=args.target, force=args.force)
    except ValueError as exc:
        parser.exit(1, f"Impor bundel gagal: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
