"""Evaluasi Web Scraper: parsing success rate, valid record rate, duplicate rate, data completeness, response time.

Definisi:
- Parsing success rate  = halaman yang berhasil diparsing / halaman yang diminta x 100%
- Valid record rate     = record valid / record mentah x 100%
- Duplicate rate        = record duplikat / record mentah x 100%
- Data completeness     = rata-rata persentase atribut terisi pada dataset bersih
- Average response time = rata-rata waktu respons HTTP (ms)
Sumber angka: tabel scraping_logs (eksekusi aktual) dan laporan kualitas data terakhir.
"""
from __future__ import annotations

import json
from typing import Any

from src.config import get_path
from src.database.repository import Repository
from src.scraper.data_cleaner import clean_records
from src.scraper.exporter import load_raw


def evaluate_scraper(repo: Repository | None = None) -> dict[str, Any]:
    repo = repo or Repository()
    logs = repo.fetch_scraping_logs(limit=1000)
    raw = load_raw()
    if not logs and not raw:
        return {"status": "Belum diuji", "sample_size": 0}
    per_source: dict[str, dict[str, Any]] = {}
    for log in logs:
        s = per_source.setdefault(log["source"], {"pages_requested": 0, "pages_success": 0, "records_parsed": 0,
                                                   "runs": 0, "runs_failed": 0, "structure_warnings": 0,
                                                   "response_times": []})
        s["pages_requested"] += log.get("pages_requested") or 0
        s["pages_success"] += log.get("pages_success") or 0
        s["records_parsed"] += log.get("records_parsed") or 0
        s["runs"] += 1
        s["runs_failed"] += 1 if log.get("status") == "failed" else 0
        s["structure_warnings"] += 1 if log.get("structure_warning") else 0
        if log.get("avg_response_ms"):
            s["response_times"].append(log["avg_response_ms"])
    # Cleaning ulang seluruh raw untuk angka valid/duplikat yang konsisten
    cleaned, report = clean_records(raw) if raw else ([], None)
    per_source_raw: dict[str, int] = {}
    for r in raw:
        per_source_raw[r.get("source")] = per_source_raw.get(r.get("source"), 0) + 1
    per_source_clean: dict[str, int] = {}
    for c in cleaned:
        per_source_clean[c.get("source")] = per_source_clean.get(c.get("source"), 0) + 1
    summary = {}
    for src, s in per_source.items():
        psr = s["pages_success"] / s["pages_requested"] if s["pages_requested"] else None
        summary[src] = {
            "runs": s["runs"], "runs_failed": s["runs_failed"], "structure_warnings": s["structure_warnings"],
            "pages_requested": s["pages_requested"], "pages_success": s["pages_success"],
            "parsing_success_rate": round(psr * 100, 2) if psr is not None else None,
            "records_parsed": s["records_parsed"], "raw_records_stored": per_source_raw.get(src, 0),
            "cleaned_records": per_source_clean.get(src, 0),
            "avg_response_ms": round(sum(s["response_times"]) / len(s["response_times"]), 1) if s["response_times"] else None,
        }
    total_pages_req = sum(s["pages_requested"] for s in per_source.values())
    total_pages_ok = sum(s["pages_success"] for s in per_source.values())
    # Statistik per eksekusi dari scraping_logs (baris yang sudah memuat records_valid/duplicate/invalid).
    run_logs = [l for l in logs if l.get("records_valid") is not None]
    run_parsed = sum(l.get("records_parsed") or 0 for l in run_logs)
    run_valid = sum(l.get("records_valid") or 0 for l in run_logs)
    run_dup = sum(l.get("records_duplicate") or 0 for l in run_logs)
    run_invalid = sum(l.get("records_invalid") or 0 for l in run_logs)
    overall = {
        "status": "Diuji",
        "sample_size": len(raw),
        "total_runs": len(logs),
        "parsing_success_rate": round(total_pages_ok / total_pages_req * 100, 2) if total_pages_req else None,
        # Dari file raw tersimpan (sudah dideduplikasi per URL saat disimpan): mencerminkan dataset akhir.
        "valid_record_rate": round(report.valid_count / report.raw_count * 100, 2) if report and report.raw_count else None,
        "duplicate_rate": round(report.duplicate_count / report.raw_count * 100, 2) if report and report.raw_count else None,
        # Dari log per eksekusi (termasuk duplikat antar kata kunci/sumber saat scraping berlangsung).
        "runs_with_validation_stats": len(run_logs),
        "run_valid_record_rate": round(run_valid / run_parsed * 100, 2) if run_parsed else None,
        "run_duplicate_rate": round(run_dup / run_parsed * 100, 2) if run_parsed else None,
        "run_invalid_rate": round(run_invalid / run_parsed * 100, 2) if run_parsed else None,
        "invalid_rate": round(report.invalid_count / report.raw_count * 100, 2) if report and report.raw_count else None,
        "data_completeness_avg": round(sum(report.completeness_pct.values()) / len(report.completeness_pct), 2)
        if report and report.completeness_pct else None,
        "completeness_per_field": report.completeness_pct if report else {},
        "invalid_reasons": report.invalid_reasons if report else {},
        "expired_count": report.expired_count if report else 0,
        "cleaned_count": report.cleaned_count if report else 0,
        "avg_response_ms": round(sum(x for s in per_source.values() for x in s["response_times"]) /
                                 max(1, sum(len(s["response_times"]) for s in per_source.values())), 1)
        if any(s["response_times"] for s in per_source.values()) else None,
        "per_source": summary,
    }
    return overall


def load_quality_history() -> list[dict[str, Any]]:
    path = get_path("cleaned_dir") / "data_quality_report.json"
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
