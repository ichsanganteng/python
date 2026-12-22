"""Menjalankan scraper secara mandiri untuk membangun dataset (raw, cleaned, SQLite).

Contoh:
    python scripts/run_scraper.py --keywords "programmer" "data analyst" --sources kalibrr lokerindonesia --pages 2
    python scripts/run_scraper.py --keywords-file data/test_dataset/scrape_keywords.txt --pages 3
Hasil disimpan di data/raw/jobs_raw.{csv,json}, data/cleaned/jobs_cleaned.{csv,json}, dan data/voicejob.db.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import load_settings  # noqa: E402
from src.database.repository import Repository  # noqa: E402
from src.pipeline.orchestrator import ADAPTERS  # noqa: E402
from src.scraper.base_scraper import scraping_log_fields  # noqa: E402
from src.scraper.data_cleaner import clean_records  # noqa: E402
from src.scraper.exporter import save_cleaned, save_quality_report, save_raw  # noqa: E402


def main() -> None:
    cfg = load_settings()["scraper"]
    parser = argparse.ArgumentParser(description="Scraper lowongan VoiceJob AI")
    parser.add_argument("--keywords", nargs="*", default=[], help="Kata kunci pencarian")
    parser.add_argument("--keywords-file", help="File teks, satu kata kunci per baris")
    parser.add_argument("--sources", nargs="*", default=cfg["default_sources"], choices=sorted(ADAPTERS))
    parser.add_argument("--pages", type=int, default=cfg["max_pages_per_source"])
    parser.add_argument("--location", default=None)
    parser.add_argument("--skip-known-days", type=int, default=0,
                        help="Lewati halaman detail yang URL-nya sudah tersimpan dalam N hari terakhir (0 = unduh ulang semua)")
    args = parser.parse_args()

    keywords = list(args.keywords)
    if args.keywords_file:
        keywords += [l.strip() for l in Path(args.keywords_file).read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    if not keywords:
        parser.error("Berikan --keywords atau --keywords-file")

    repo = Repository()
    known = repo.recent_job_urls(args.skip_known_days) if args.skip_known_days > 0 else set()
    all_raw = []
    for source in args.sources:
        adapter = ADAPTERS[source](max_pages=args.pages, skip_urls=known)
        for kw in keywords:
            print(f"[{source}] mencari '{kw}' ({args.pages} halaman)…", flush=True)
            res = adapter.search(kw, location=args.location, max_pages=args.pages,
                                 progress=lambda m: print("   ", m, flush=True))
            print(f"   status={res.status} halaman_ok={res.pages_success}/{res.pages_requested} "
                  f"record={len(res.records)} dilewati={res.records_skipped_known} total_tersedia={res.total_available} "
                  f"avg_resp={res.avg_response_ms} ms err={res.error_message}")
            repo.insert_scraping_log(**scraping_log_fields(res))
            all_raw.extend(res.records)
    if not all_raw:
        print("Tidak ada record yang berhasil diambil.")
        return
    paths = save_raw(all_raw)
    cleaned, report = clean_records(all_raw)
    save_quality_report(report.to_dict())
    cpaths = save_cleaned(cleaned)
    n = repo.upsert_jobs(cleaned, data_mode="live")
    print("\n=== LAPORAN KUALITAS DATA ===")
    for k, v in report.to_dict().items():
        print(f"{k}: {v}")
    print(f"\nRaw: {paths['csv']}\nCleaned: {cpaths['csv']}\nSQLite upsert: {n} baris; total di DB: {repo.count_jobs()}")


if __name__ == "__main__":
    main()
