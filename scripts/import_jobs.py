"""Impor dataset lowongan anggota tim (CSV/JSON/JSONL/XLSX) ke data/voicejob.db.

Contoh (PowerShell, dari root proyek, venv aktif):
    python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a --dry-run
    python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a
Kolom wajib: job_title, job_url. Kolom lain opsional (lihat docs/JOB_DATA_SCHEMA.md).
Sebelum menulis, database dicadangkan ke backups/. Laporan JSON ditulis ke logs/import/.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.database.job_import import import_jobs  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Impor dataset lowongan ke SQLite VoiceJob AI")
    parser.add_argument("--file", required=True, type=Path, help="File dataset (.csv/.json/.jsonl/.xlsx)")
    parser.add_argument("--source", required=True, help="Kode sumber, huruf kecil tanpa spasi, mis. tim_a / kampus")
    parser.add_argument("--source-name", default=None, help="Nama tampilan sumber (opsional)")
    parser.add_argument("--dry-run", action="store_true", help="Hanya validasi + cleaning; tidak menulis database")
    parser.add_argument("--no-backup", action="store_true", help="Lewati backup (tidak disarankan)")
    parser.add_argument("--db", type=Path, default=None, help="Path database tujuan (default: data/voicejob.db)")
    args = parser.parse_args()

    repo = None
    if args.db:
        from src.database.repository import Repository

        repo = Repository(db_path=args.db)
    try:
        report = import_jobs(args.file, source=args.source, repo=repo, dry_run=args.dry_run,
                             backup=not args.no_backup, source_name=args.source_name)
    except (ValueError, FileNotFoundError) as exc:
        parser.exit(1, f"Impor gagal: {exc}\n")

    print("=== LAPORAN IMPOR LOWONGAN" + (" (DRY-RUN, tidak ada perubahan)" if args.dry_run else "") + " ===")
    print(f"File            : {report.file}")
    print(f"Sumber          : {report.source}")
    print(f"Baris dibaca    : {report.read}")
    print(f"Lolos validasi  : {report.valid}")
    print(f"Ditolak validasi: {len(report.invalid)} {dict(report.invalid_reasons) if report.invalid_reasons else ''}")
    print(f"Ditolak cleaner : {sum(report.rejected_by_cleaner.values())} {report.rejected_by_cleaner or ''}")
    print(f"Duplikat        : {report.duplicates}")
    print(f"Bersih (siap)   : {report.cleaned}")
    if not args.dry_run:
        print(f"Ditambahkan     : {report.inserted}")
        print(f"Diperbarui      : {report.updated}")
        print(f"Total di DB     : {report.total_jobs_after}")
        print(f"Backup          : {report.backup}")
    if report.invalid:
        print("Contoh baris ditolak:")
        for item in report.invalid[:5]:
            print(f"  baris {item['row']}: {item['reasons']} ({item.get('job_title')})")
    print(f"Laporan JSON    : {report.report_path}")
    if args.dry_run:
        print("Jalankan ulang tanpa --dry-run untuk menulis ke database.")
    if "--json" in sys.argv:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
