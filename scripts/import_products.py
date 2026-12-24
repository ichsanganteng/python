"""Impor dataset produk anggota tim (CSV/JSON/JSONL/XLSX) ke katalog data/products.db.

Contoh (PowerShell, dari root proyek, venv aktif):
    python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia --dry-run
    python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia
Kolom wajib: product_name, product_url. Kolom lain opsional (lihat docs/PRODUCT_DATA_SCHEMA.md).
Importer mencadangkan katalog ke backups/, menolak duplikat identitas/URL, dan tidak menimpa data yang lebih baru.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.products.dataset_import import import_products  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Impor dataset produk ke katalog SQLite VoiceJob AI")
    parser.add_argument("--file", required=True, type=Path, help="File dataset (.csv/.json/.jsonl/.xlsx)")
    parser.add_argument("--source", required=True, help="Kode sumber default (source_id) bila kolom source_id kosong, mis. tokopedia")
    parser.add_argument("--dry-run", action="store_true", help="Hanya validasi; tidak menulis database")
    parser.add_argument("--update-existing", action="store_true", help="Perbarui produk dengan identitas yang sudah ada")
    parser.add_argument("--target", type=Path, default=None, help="Katalog tujuan (default: data/products.db)")
    parser.add_argument("--json", action="store_true", help="Cetak laporan lengkap sebagai JSON")
    args = parser.parse_args()
    try:
        history_repo = None
        if not args.dry_run and args.target is None:
            from src.database.repository import Repository

            history_repo = Repository()  # riwayat impor dicatat di tabel audit import_history (voicejob.db)
        report = import_products(args.file, source=args.source, target_db=args.target, dry_run=args.dry_run,
                                 history_repo=history_repo, channel="cli", update_existing=args.update_existing)
    except (ValueError, FileNotFoundError) as exc:
        parser.exit(1, f"Impor gagal: {exc}\n")

    print("=== LAPORAN IMPOR PRODUK" + (" (DRY-RUN, tidak ada perubahan)" if args.dry_run else "") + " ===")
    print(f"File              : {report.file}")
    print(f"Sumber default    : {report.source}")
    print(f"Baris dibaca      : {report.read}")
    print(f"Lolos validasi    : {report.valid}")
    print(f"Ditolak validasi  : {len(report.invalid)} {dict(report.invalid_reasons) if report.invalid_reasons else ''}")
    print(f"Duplikat di file  : {report.duplicates_in_file}")
    print(f"Prediksi kategori : {report.predicted_categories}")
    print(f"Valid belum terpetakan: {report.unmapped}")
    if not args.dry_run:
        print(f"Ditambahkan       : {report.inserted}")
        print(f"Diperbarui        : {report.updated}")
        print(f"Tidak berubah     : {report.unchanged}")
        print(f"Sudah ada         : {report.skipped_existing}")
        print(f"Duplikat URL (DB) : {report.duplicate_url}")
        print(f"Ditolak normalisasi: {report.rejected_by_normalizer}")
        print(f"Tanpa kategori    : {report.without_category}")
        print(f"Total di katalog  : {report.total_products_after}")
        print(f"Backup            : {report.backup}")
    if report.invalid:
        print("Contoh baris ditolak:")
        for item in report.invalid[:5]:
            print(f"  baris {item['row']}: {item['reasons']} ({item.get('product_name')})")
    print(f"Laporan JSON      : {report.report_path}")
    if args.dry_run:
        print("Jalankan ulang tanpa --dry-run untuk menulis ke katalog.")
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str))
    if report.status == "failed":
        parser.exit(1, f"Impor gagal: {report.error_message}\n")


if __name__ == "__main__":
    main()
