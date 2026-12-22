"""Jalankan Tech Scraper secara terbatas lalu impor hasil ke katalog VoiceJob."""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from src.config import get_path
from src.products.tech_scraper_bridge import import_tech_scraper_snapshot


@dataclass
class LiveScrapeResult:
    status: str
    message: str
    imported: int = 0
    updated: int = 0
    rejected: int = 0
    output: str = ""


def run_live_product_scrape(
    *,
    scraper_root: Path | None = None,
    categories: tuple[str, ...] = ("5", "6", "7", "9", "10"),
    target: int = 60,
    max_pages: int = 2,
    timeout_seconds: int = 900,
) -> LiveScrapeResult:
    """Scrape kategori perangkat kerja dengan batas kecil dan impor aman.

    TECH_SCRAPER_ROOT dapat diarahkan ke folder tech_scraper_v4_1.
    Scraping tidak dijalankan saat pengguna membuka detail lowongan.
    """
    root = Path(scraper_root or os.getenv("TECH_SCRAPER_ROOT", "")).expanduser()
    if not str(root) or not (root / "main.py").is_file():
        return LiveScrapeResult(
            "not_configured",
            "Folder Tech Scraper belum tersedia. Set TECH_SCRAPER_ROOT ke folder tech_scraper_v4_1.",
        )
    command = [
        sys.executable, str(root / "main.py"),
        "--category", ",".join(categories),
        "--sources", "A",
        "--target", str(max(1, min(int(target), 200))),
        "--max-pages", str(max(1, min(int(max_pages), 3))),
        "--page-timeout", "25",
        "--element-timeout", "12",
        "--delay-min", "2",
        "--delay-max", "4",
        "--max-retries", "1",
        "--headless",
        "--label", "voicejob_live_products",
    ]
    try:
        completed = subprocess.run(
            command, cwd=root, capture_output=True, text=True,
            timeout=timeout_seconds, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return LiveScrapeResult("timeout", "Scraping melewati batas waktu; periksa checkpoint sebelum melanjutkan.",
                                output=(exc.stdout or "")[-4000:])
    except OSError as exc:
        return LiveScrapeResult("error", f"Scraper tidak dapat dijalankan: {exc}")

    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    if completed.returncode != 0:
        return LiveScrapeResult("scrape_failed", "Scraper gagal. Lihat log untuk detail.", output=output[-6000:])

    source_db = root / "output" / "db" / "tech_scraper_v4_1.sqlite"
    if not source_db.is_file():
        return LiveScrapeResult("no_database", "Scraper selesai tetapi database output tidak ditemukan.", output=output[-6000:])
    try:
        imported = import_tech_scraper_snapshot(source_db, get_path("products_database"))
    except Exception as exc:
        return LiveScrapeResult("import_failed", f"Impor katalog gagal: {exc}", output=output[-6000:])
    return LiveScrapeResult(
        "success",
        "Scraping selesai dan katalog VoiceJob AI diperbarui.",
        imported=imported.inserted,
        updated=imported.updated,
        rejected=imported.rejected,
        output=output[-6000:],
    )
