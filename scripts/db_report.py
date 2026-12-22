"""Laporan ukuran dan jumlah data: data/voicejob.db, data/products.db, cache live, folder impor, cadangan.

    python scripts\db_report.py            # ringkasan ke layar
    python scripts\db_report.py --json     # simpan JSON ke logs/db_report_<waktu>.json dan cetak path
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import get_path  # noqa: E402
from src.database.maintenance import database_report  # noqa: E402


def _mb(value: int | None) -> str:
    return f"{(value or 0) / 1_048_576:.2f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(description="Laporan database VoiceJob AI")
    parser.add_argument("--json", action="store_true", help="Simpan laporan JSON ke logs/")
    args = parser.parse_args()
    report = database_report()
    jobs, products = report["jobs_database"], report["products_database"]
    print("=== DATABASE LOWONGAN ===")
    if jobs.get("exists"):
        print(f"File   : {jobs['path']} ({_mb(jobs['size_bytes'])})")
        print(f"Tabel  : {jobs['tables']}")
        print(f"Sumber : {jobs['jobs_by_source']}  mode: {jobs['jobs_by_data_mode']}  terakhir: {jobs['last_scraped_at']}")
    else:
        print(f"Belum ada: {jobs['path']}")
    print("\n=== KATALOG PRODUK ===")
    if products.get("exists"):
        print(f"File     : {products['path']} ({_mb(products['size_bytes'])}, {products['rows']} baris, "
              f"freelist {products['freelist_count']} halaman)")
        print(f"Kategori : {products['by_category']}")
        print(f"Sumber   : {products['by_source']}")
        print(f"Kosong   : {products['null_counts']}")
        print(f"source_record: {_mb(products['source_record_bytes'])} · indeks: {products['indexes']}")
        print(f"Rentang scraped_at: {products['scraped_at_min']} .. {products['scraped_at_max']}")
    else:
        print(f"Belum ada: {products['path']}")
    print("\n=== CACHE LIVE ===")
    print(f"{report['live_cache']['path']} ada={report['live_cache']['exists']} ({_mb(report['live_cache']['size_bytes'])})")
    print("\n=== FOLDER IMPOR ===")
    print(f"{report['import_dir']['path']}: jobs={report['import_dir']['jobs_files']} products={report['import_dir']['products_files']}")
    print("\n=== CADANGAN TERBARU ===")
    for item in report["backups"]:
        print(f"  {item['file']} ({_mb(item['size_bytes'])}, {item['modified']})")
    if args.json:
        out = get_path("logs_dir") / f"db_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"\nLaporan JSON: {out}")


if __name__ == "__main__":
    main()
