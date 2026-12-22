"""Adapter Jooble Indonesia melalui API resmi (bukan scraping HTML).

Hasil verifikasi (15 Des 2026):
- robots.txt id.jooble.org melarang /SearchResult, /desc/, /away/ dan halaman hasil lain; halaman situs dan
  halaman dokumentasi /api/about membalas HTTP 403 (Cloudflare challenge) untuk klien non-browser.
  Karena itu HTML Jooble TIDAK di-scrape.
- Jooble menyediakan API publik untuk pengembang (https://id.jooble.org/api/about): daftar gratis untuk
  mendapatkan API key, lalu POST JSON ke https://id.jooble.org/api/<API_KEY> dengan body
  {"keywords": "...", "location": "...", "page": n}. Respons: {"totalCount": N, "jobs": [{"title", "location",
  "snippet", "salary", "source", "type", "link", "company", "updated", "id"}]}.
- API key disimpan di .env sebagai VOICEJOB_JOOBLE_API_KEY (lihat .env.example). Tanpa key, adapter
  mengembalikan status "skipped" dengan pesan jelas dan tidak melakukan permintaan apa pun.
- Status pengujian: struktur respons diuji dengan tiruan (tests/test_jooble_adapter.py); eksekusi live
  menunggu API key dari tim. Jika respons tidak sesuai dokumentasi, adapter melempar StructureChangedError.
"""
from __future__ import annotations

import os
import re
from typing import Any

import requests

from src.scraper.base_scraper import BaseScraper, ScrapeResult, StructureChangedError
from src.scraper.http_client import ScraperBlockedError, ScraperNetworkError
from src.utils.logging_config import get_logger
from src.utils.time_utils import iso_now

logger = get_logger("scraper.jooble")

ENV_KEY = "VOICEJOB_JOOBLE_API_KEY"
JOB_FIELDS = ("title", "location", "snippet", "salary", "source", "type", "link", "company", "updated", "id")
TYPE_MAP = {"full-time": "Full-time", "fulltime": "Full-time", "part-time": "Part-time", "parttime": "Part-time",
            "temporary": "Temporary", "internship": "Internship", "contract": "Contract", "freelance": "Freelance",
            "penuh waktu": "Full-time", "paruh waktu": "Part-time", "magang": "Internship", "kontrak": "Contract"}


class JoobleAdapter(BaseScraper):
    source_code = "jooble"
    source_name = "Jooble Indonesia (API resmi)"
    base_url = "https://id.jooble.org"
    robots_paths_used = ["/api/<API_KEY> (endpoint API resmi, bukan halaman web)"]
    supports_pagination = True

    def __init__(self, *args: Any, api_key: str | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.api_key = (api_key or os.environ.get(ENV_KEY) or "").strip()

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/api/{self.api_key}"

    # ---------------------------------------------------------------- run
    def search(self, keyword: str, location: str | None = None, max_pages: int | None = None,
               progress=None) -> ScrapeResult:
        if not self.api_key:
            logger.info("Jooble dilewati: %s belum diisi di .env", ENV_KEY)
            return ScrapeResult(source=self.source_code, search_keyword=keyword, started_at=iso_now(),
                                finished_at=iso_now(), status="skipped",
                                error_message=f"API key Jooble belum diisi ({ENV_KEY} di .env). Daftar gratis di "
                                              f"{self.base_url}/api/about.")
        return super().search(keyword, location=location, max_pages=max_pages, progress=progress)

    def fetch_page(self, keyword: str, page: int, location: str | None = None) -> tuple[list[dict[str, Any]], int | None]:
        payload: dict[str, Any] = {"keywords": keyword, "page": page}
        payload["location"] = location or "Indonesia"
        data = self._post(payload)
        jobs = data.get("jobs")
        if not isinstance(jobs, list):
            raise StructureChangedError("respons API tidak memuat daftar 'jobs'")
        total = data.get("totalCount") if isinstance(data.get("totalCount"), int) else None
        records = [self._job_to_record(j) for j in jobs if isinstance(j, dict)]
        return [r for r in records if r], total

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST JSON ke API dengan rate limit dan retry yang sama seperti HttpClient (dipanggil langsung karena POST)."""
        client = self.client
        last_error: Exception | None = None
        for attempt in range(1, client.max_retries + 1):
            client._respect_rate_limit()
            client.stats.requests_made += 1
            try:
                import time as _t

                t0 = _t.perf_counter()
                resp = client.session.post(self.endpoint, json=payload, timeout=client.timeout_sec,
                                           headers={"Content-Type": "application/json"})
                client._last_request_at = _t.monotonic()
                elapsed = (_t.perf_counter() - t0) * 1000
                if resp.status_code in (401, 403):
                    raise ScraperBlockedError(
                        f"API Jooble menolak permintaan (HTTP {resp.status_code}). Periksa API key atau kuota.")
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
                resp.raise_for_status()
                client.stats.requests_success += 1
                client.stats.response_times_ms.append(elapsed)
                try:
                    data = resp.json()
                except ValueError as exc:
                    raise StructureChangedError("respons API bukan JSON") from exc
                if not isinstance(data, dict):
                    raise StructureChangedError("respons API bukan objek JSON")
                return data
            except ScraperBlockedError:
                raise
            except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
                last_error = exc
                if attempt < client.max_retries:
                    import time as _t

                    _t.sleep(client.backoff_factor ** (attempt - 1))
        raise ScraperNetworkError(f"API Jooble gagal setelah {client.max_retries} percobaan: "
                                  f"{last_error.__class__.__name__ if last_error else 'unknown'}")

    # -------------------------------------------------------------- parser
    def _job_to_record(self, job: dict[str, Any]) -> dict[str, Any] | None:
        title = (job.get("title") or "").strip()
        link = (job.get("link") or "").strip()
        job_id = job.get("id")
        if not title or not link:
            return None
        salary_min, salary_max, currency = _parse_salary_text(job.get("salary"))
        jtype = (job.get("type") or "").strip()
        return self.new_record(
            job_id=f"jooble-{job_id or abs(hash(link))}",
            job_title=title,
            company_name=(job.get("company") or "").strip() or None,
            location_raw=(job.get("location") or "").strip() or None,
            city_raw=(job.get("location") or "").split(",")[0].strip() or None,
            country_raw="Indonesia",
            job_type_raw=TYPE_MAP.get(jtype.lower(), jtype) or None,
            work_mode_raw=None,
            job_description_raw=job.get("snippet"),
            salary_min_raw=salary_min,
            salary_max_raw=salary_max,
            salary_period_raw="month" if salary_min or salary_max else None,
            currency_raw=currency,
            posted_date_raw=job.get("updated"),
            job_url=link,
        )


def _parse_salary_text(text: Any) -> tuple[float | None, float | None, str | None]:
    """Teks gaji Jooble seperti 'Rp 5.000.000 - Rp 8.000.000' atau 'IDR 7000000'."""
    if not text or not isinstance(text, str):
        return None, None, None
    t = text.replace("\xa0", " ")
    currency = "IDR" if re.search(r"\b(rp|idr)\b", t, re.I) else ("USD" if "$" in t or "usd" in t.lower() else None)
    nums = [float(re.sub(r"[.,](?=\d{3}\b)", "", n).replace(",", ".")) for n in re.findall(r"\d[\d.,]*", t)]
    nums = [n for n in nums if n >= 1000]
    if not nums:
        return None, None, currency
    if len(nums) == 1:
        return nums[0], None, currency
    return min(nums[:2]), max(nums[:2]), currency
