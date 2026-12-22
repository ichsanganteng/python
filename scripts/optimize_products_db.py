"""Optimasi katalog produk SQLite tanpa menghapus data (backup otomatis, laporan sebelum/sesudah).

    python scripts\optimize_products_db.py --dry-run      # hitung dampak tanpa mengubah apa pun
    python scripts\optimize_products_db.py                # backup -> klasifikasi ulang -> padatkan source_record -> indeks -> VACUUM
    python scripts\optimize_products_db.py --no-vacuum    # tanpa VACUUM
Lihat src/products/optimize.py untuk rincian setiap langkah.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.products.optimize import optimize_products_db  # noqa: E402


def _mb(value: int | None) -> str:
    return f"{(value or 0) / 1_048_576:.2f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(description="Optimasi katalog produk VoiceJob AI")
    parser.add_argument("--db", type=Path, default=None, help="Path katalog (default: data/products.db)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-reclassify", action="store_true")
    parser.add_argument("--no-compact", action="store_true")
    parser.add_argument("--no-vacuum", action="store_true")
    args = parser.parse_args()
    report = optimize_products_db(args.db, do_reclassify=not args.no_reclassify, do_compact=not args.no_compact,
                                  do_vacuum=not args.no_vacuum, dry_run=args.dry_run)
    before, after = report.before, report.after
    print("=== OPTIMASI KATALOG PRODUK" + (" (DRY-RUN)" if args.dry_run else "") + " ===")
    print(f"Database        : {report.database}")
    print(f"Backup          : {report.backup}")
    print(f"Ukuran          : {_mb(before['size_bytes'])} -> {_mb(after['size_bytes'])}")
    print(f"Baris           : {before['rows']} -> {after['rows']} (konsisten: {report.rows_consistent})")
    print(f"Kategori sebelum: {before['by_category']}")
    print(f"Kategori sesudah: {after['by_category']}")
    print(f"Diklasifikasi ulang: {report.reclassified} {report.reclassified_transitions}")
    print(f"source_record   : {_mb(before['source_record_bytes'])} -> {_mb(after['source_record_bytes'])} "
          f"({report.compacted_source_records} baris dipadatkan)")
    print(f"Duplikat        : identitas={report.duplicate_identity_groups} url={report.duplicate_url_groups} "
          f"nama+toko+harga mirip={report.similar_listing_groups} (hanya dilaporkan, tidak dihapus)")
    print(f"Indeks ditambah : {report.indexes_added}  VACUUM: {report.vacuumed}")
    print(f"Laporan JSON    : {report.report_path}")


if __name__ == "__main__":
    main()
