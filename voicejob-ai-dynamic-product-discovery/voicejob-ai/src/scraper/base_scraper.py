"""Kelas dasar adapter scraper: kontrak yang sama untuk setiap sumber lowongan.

Setiap adapter wajib mengimplementasikan `fetch_page(keyword, page)` yang mengembalikan daftar record
mentah (RAW_FIELDS). Kelas dasar menangani pagination, rate limit (via HttpClient), logging,
deteksi perubahan struktur HTML, dan statistik untuk evaluasi scraper.
"""
from __future__ import annotations

import abc
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from src.config import load_settings
from src.scraper.http_client import HttpClient, ScraperBlockedError, ScraperNetworkError
from src.utils.logging_config import get_logger
from src.utils.time_utils import iso_now

logger = get_logger("scraper.base")

# Struktur record mentah (nilai string/angka apa adanya dari sumber, belum dinormalisasi).
RAW_FIELDS = [
    "job_id", "job_title", "company_name", "company_industry", "category_raw", "location_raw", "city_raw",
    "province_raw", "country_raw", "job_type_raw", "work_mode_raw", "education_level_raw",
    "experience_level_raw", "years_of_experience_raw", "required_skills_raw", "salary_min_raw",
    "salary_max_raw", "salary_period_raw", "currency_raw", "job_description_raw", "qualifications_raw",
    "benefits_raw", "posted_date_raw", "expired_date_raw", "source", "job_url", "search_keyword", "scraped_at",
]


class StructureChangedError(RuntimeError):
    """Struktur HTML/JSON sumber berubah sehingga parser tidak menemukan elemen yang diharapkan."""


@dataclass
class ScrapeResult:
    source: str
    search_keyword: str
    records: list[dict[str, Any]] = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    pages_requested: int = 0
    pages_success: int = 0
    records_parsed: int = 0
    parse_failures: int = 0
    avg_response_ms: float | None = None
    status: str = "success"  # success / partial / failed
    structure_warning: bool = False
    error_message: str | None = None
    total_available: int | None = None
    records_skipped_known: int = 0  # detail yang tidak diunduh ulang karena URL sudah tersimpan baru-baru ini

    def to_log_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("records")
        return data


class BaseScraper(abc.ABC):
    source_code: str = ""
    source_name: str = ""
    base_url: str = ""
    # Jalur yang diakses harus diizinkan robots.txt; dicatat untuk dokumentasi dan pengujian.
    robots_paths_used: list[str] = []
    # False bila sumber tidak menyediakan pagination server-side (hanya halaman pertama yang diminta).
    supports_pagination: bool = True
    # Adapter yang menyaring hasil secara lokal (mis. Karirhub: daftar terbaru disaring judul) mengisi atribut ini
    # dengan jumlah item mentah halaman terakhir, agar halaman tanpa kecocokan tidak dianggap akhir pagination.
    _last_page_item_count: int | None = None

    def __init__(self, client: HttpClient | None = None, max_pages: int | None = None,
                 skip_urls: set[str] | None = None) -> None:
        cfg = load_settings()["scraper"]
        self.client = client or HttpClient()
        self.max_pages = int(cfg["max_pages_per_source"] if max_pages is None else max_pages)
        # URL yang sudah tersimpan baru-baru ini: adapter yang mengunduh halaman detail per lowongan melewatinya
        # (data lama tetap dipakai dari database) sehingga permintaan HTTP dan jeda rate limit tidak terbuang.
        self.skip_urls: set[str] = set(skip_urls or ())
        self._skipped_known = 0

    def should_skip(self, url: str | None) -> bool:
        if url and url in self.skip_urls:
            self._skipped_known += 1
            return True
        return False

    # ------------------------------------------------------------ contract
    @abc.abstractmethod
    def fetch_page(self, keyword: str, page: int, location: str | None = None) -> tuple[list[dict[str, Any]], int | None]:
        """Mengambil satu halaman hasil. Mengembalikan (records, total_available_atau_None).

        Harus melempar StructureChangedError bila elemen kunci tidak ditemukan.
        """

    # ------------------------------------------------------------- helpers
    def new_record(self, **values: Any) -> dict[str, Any]:
        record = {f: None for f in RAW_FIELDS}
        record.update(values)
        record["source"] = self.source_code
        record["scraped_at"] = iso_now()
        return record

    # ---------------------------------------------------------------- run
    def search(self, keyword: str, location: str | None = None, max_pages: int | None = None,
               progress=None) -> ScrapeResult:
        """Menjalankan pencarian lintas halaman dengan penanganan error per halaman."""
        pages = int(max_pages or self.max_pages)
        if not self.supports_pagination:
            pages = 1
        result = ScrapeResult(source=self.source_code, search_keyword=keyword, started_at=iso_now())
        seen_urls: set[str] = set()
        self._skipped_known = 0
        for page in range(1, pages + 1):
            result.pages_requested += 1
            if progress:
                progress(f"{self.source_name}: halaman {page}/{pages}")
            try:
                records, total = self.fetch_page(keyword, page, location)
                result.pages_success += 1
                if total is not None:
                    result.total_available = total
                new_records = 0
                for rec in records:
                    if not rec.get("job_url") or rec["job_url"] in seen_urls:
                        continue
                    seen_urls.add(rec["job_url"])
                    rec["search_keyword"] = keyword
                    result.records.append(rec)
                    new_records += 1
                result.records_parsed += len(records)
                logger.info("%s kw='%s' halaman %d: %d record (%d baru)", self.source_code, keyword, page,
                            len(records), new_records)
                if not records and not self._last_page_item_count:
                    break  # tidak ada hasil lagi (halaman kosong)
            except StructureChangedError as exc:
                result.structure_warning = True
                result.status = "partial" if result.records else "failed"
                result.error_message = f"Struktur sumber berubah: {exc}"
                logger.error("%s: %s", self.source_code, result.error_message)
                break
            except ScraperBlockedError as exc:
                result.status = "partial" if result.records else "failed"
                result.error_message = str(exc)
                logger.error("%s: %s", self.source_code, exc)
                break
            except ScraperNetworkError as exc:
                result.status = "partial" if result.records else "failed"
                result.error_message = f"Gangguan jaringan: {exc}"
                logger.error("%s: %s", self.source_code, exc)
                break
            except Exception as exc:  # parser error tak terduga dianggap perubahan struktur
                result.parse_failures += 1
                result.structure_warning = True
                result.status = "partial" if result.records else "failed"
                result.error_message = f"Parser gagal: {exc.__class__.__name__}: {exc}"
                logger.exception("%s: parser gagal pada halaman %d", self.source_code, page)
                break
        result.finished_at = iso_now()
        result.avg_response_ms = self.client.stats.avg_response_ms
        result.records_skipped_known = self._skipped_known
        if result.status == "success" and result.pages_success == 0:
            result.status = "failed"
        return result


def scraping_log_fields(result: ScrapeResult) -> dict[str, Any]:
    """Menyusun baris scraping_logs termasuk statistik validasi per eksekusi (valid/duplikat/tidak valid).

    Statistik dihitung dengan menjalankan cleaner pada record eksekusi ini saja, sehingga metrik
    valid record rate dan duplicate rate per eksekusi tersedia di tabel log (bukan hanya dari file tersimpan).
    """
    from src.scraper.data_cleaner import clean_records  # impor lokal menghindari siklus impor

    valid = dup = invalid = None
    if result.records:
        _, rep = clean_records(result.records)
        valid, dup, invalid = rep.valid_count, rep.duplicate_count, rep.invalid_count
    return dict(
        source=result.source, search_keyword=result.search_keyword, started_at=result.started_at,
        finished_at=result.finished_at, pages_requested=result.pages_requested, pages_success=result.pages_success,
        records_parsed=result.records_parsed, records_valid=valid, records_duplicate=dup, records_invalid=invalid,
        avg_response_ms=result.avg_response_ms, status=result.status, structure_warning=result.structure_warning,
        error_message=result.error_message,
    )


def timed(fn):
    """Decorator kecil untuk mengukur durasi fungsi (ms) pada atribut hasil bila berupa dict."""

    def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        out = fn(*args, **kwargs)
        if isinstance(out, dict):
            out["processing_time_ms"] = int((time.perf_counter() - t0) * 1000)
        return out

    return wrapper
