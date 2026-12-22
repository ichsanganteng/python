"""Adapter Remotive (remotive.com) melalui API publik resmi: lowongan remote internasional.

Hasil verifikasi (18 Des 2026):
- Dokumentasi resmi (github.com/remotive-com/remote-jobs-api, "0-legal-notice" pada respons API): akses diberikan
  agar pengembang menyebarkan lowongan; WAJIB mencantumkan Remotive sebagai sumber dan menautkan ke URL Remotive;
  jangan dikirim ke situs pihak ketiga (Jooble, LinkedIn, dll.); data tertunda 24 jam; cukup beberapa permintaan
  per hari (maks. 4/hari; >2/menit diblokir). robots.txt melarang crawler HTML di /api/*, tetapi endpoint ini
  memang disediakan untuk klien program, bukan untuk dirayapi sebagai halaman web; HTML situs tidak diakses.
- Endpoint: GET https://remotive.com/api/remote-jobs (opsional ?search=, ?category=, ?limit=). Respons:
  {"job-count": N, "jobs": [{id, url, title, company_name, category, tags, job_type, publication_date,
  candidate_required_location, salary, description(HTML)}]}. Saat verifikasi hanya 12 lowongan tersedia
  (6 "Worldwide", 0 menyebut Indonesia); volume kecil dan berubah dari waktu ke waktu.
- Kebijakan adapter: respons disimpan di cache lokal (default 6 jam, sesuai batas 4 permintaan/hari); penyaringan
  kata kunci dilakukan lokal; HANYA lowongan yang wilayah pelamarnya mencakup Indonesia (Worldwide, Anywhere,
  Global, Asia, APAC, Indonesia) yang disimpan, dengan country = "Remote Worldwide" dan work_mode = Remote.
  Gaji non-IDR tidak dikonversi ke Rupiah (skor gaji netral/tidak diketahui).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from src.config import get_path, load_settings
from src.scraper.base_scraper import BaseScraper, StructureChangedError
from src.utils.logging_config import get_logger
from src.utils.text import normalize_key
from src.utils.time_utils import iso_now

logger = get_logger("scraper.remotive")

ENDPOINT = "https://remotive.com/api/remote-jobs"
ELIGIBLE_RE = re.compile(r"\b(worldwide|anywhere|global|asia|apac|asia[- ]pacific|southeast asia|south east asia|indonesia)\b", re.I)
JOB_TYPE_MAP = {"full_time": "Full-time", "part_time": "Part-time", "contract": "Contract", "freelance": "Freelance",
                "internship": "Internship"}
MATCH_ALL = {"", "*", "semua"}


class RemotiveAdapter(BaseScraper):
    source_code = "remotive"
    source_name = "Remotive (API resmi, remote internasional)"
    base_url = "https://remotive.com"
    robots_paths_used = ["/api/remote-jobs (endpoint API resmi untuk pengembang; HTML situs tidak diakses)"]
    supports_pagination = False

    def __init__(self, *args: Any, cache_hours: float | None = None, cache_path: Path | None = None,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cfg = load_settings()["scraper"]
        self.cache_hours = float(cfg.get("remotive_cache_hours", 6) if cache_hours is None else cache_hours)
        self.cache_path = Path(cache_path) if cache_path else get_path("raw_dir") / ".cache" / "remotive_jobs.json"
        self.ineligible_count = 0
        self.served_from_cache = False

    # --------------------------------------------------------------- data
    def load_jobs(self, force: bool = False) -> list[dict[str, Any]]:
        """Daftar lowongan dari cache lokal bila masih segar; selain itu satu permintaan GET ke API resmi."""
        if not force and self.cache_path.exists():
            age_h = (time.time() - self.cache_path.stat().st_mtime) / 3600
            if age_h < self.cache_hours:
                try:
                    cached = json.loads(self.cache_path.read_text(encoding="utf-8"))
                    if isinstance(cached, dict) and isinstance(cached.get("jobs"), list):
                        self.served_from_cache = True
                        return cached["jobs"]
                except (json.JSONDecodeError, OSError):
                    pass
        resp = self.client.get(ENDPOINT)
        try:
            data = resp.json()
        except ValueError as exc:
            raise StructureChangedError("respons API Remotive bukan JSON") from exc
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list):
            raise StructureChangedError("respons API Remotive tidak memuat daftar 'jobs'")
        self._write_cache({"fetched_at": iso_now(), "job_count": data.get("job-count"), "jobs": jobs})
        self.served_from_cache = False
        return jobs

    def _write_cache(self, payload: dict[str, Any]) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.cache_path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False)
            os.replace(tmp, self.cache_path)
        except OSError as exc:
            logger.warning("Cache Remotive tidak dapat ditulis: %s", exc)

    # ---------------------------------------------------------------- run
    def fetch_page(self, keyword: str, page: int, location: str | None = None) -> tuple[list[dict[str, Any]], int | None]:
        if page > 1:
            return [], None
        jobs = self.load_jobs()
        matched = [j for j in jobs if isinstance(j, dict) and self.keyword_matches(j, keyword)]
        records = []
        for job in matched:
            rec = self._job_to_record(job)
            if rec is None:
                self.ineligible_count += 1
            else:
                records.append(rec)
        logger.info("Remotive: %d cocok kata kunci '%s', %d memenuhi wilayah pelamar (cache=%s)",
                    len(matched), keyword, len(records), self.served_from_cache)
        return records, len(matched)

    @staticmethod
    def keyword_matches(job: dict[str, Any], keyword: str | None) -> bool:
        kw = normalize_key(keyword or "")
        if kw in MATCH_ALL:
            return True
        tokens = [t for t in kw.split() if len(t) > 1]
        hay = normalize_key(" ".join([str(job.get("title") or ""), str(job.get("category") or ""),
                                      " ".join(str(t) for t in (job.get("tags") or []))]))
        words = set(hay.split())
        return bool(tokens) and all(t in words for t in tokens)

    # -------------------------------------------------------------- parser
    def _job_to_record(self, job: dict[str, Any]) -> dict[str, Any] | None:
        title = str(job.get("title") or "").strip()
        url = str(job.get("url") or "").strip()
        if not title or not url:
            return None
        scope = str(job.get("candidate_required_location") or "").strip()
        if not ELIGIBLE_RE.search(scope):
            return None  # tidak terbuka untuk pelamar dari Indonesia
        lo, hi, period, currency = parse_remotive_salary(job.get("salary"))
        tags = [str(t) for t in (job.get("tags") or []) if t]
        return self.new_record(
            job_id=f"remotive-{job.get('id') or abs(hash(url))}",
            job_title=title,
            company_name=str(job.get("company_name") or "").strip() or None,
            category_raw=job.get("category"),
            location_raw=scope or None,
            country_raw=scope or "Worldwide",
            job_type_raw=JOB_TYPE_MAP.get(str(job.get("job_type") or "").lower(), job.get("job_type") or None),
            work_mode_raw="Remote",
            required_skills_raw=", ".join(tags) or None,
            salary_min_raw=lo,
            salary_max_raw=hi,
            salary_period_raw=period,
            currency_raw=currency,
            job_description_raw=job.get("description"),
            posted_date_raw=job.get("publication_date"),
            job_url=url,
        )


def parse_remotive_salary(text: Any) -> tuple[float | None, float | None, str | None, str | None]:
    """'$170k - $200k' -> (170000, 200000, 'year', 'USD'); '$25/hour' -> (25, None, 'hour', 'USD'); '' -> kosong."""
    if not text or not isinstance(text, str):
        return None, None, None, None
    t = text.replace("\xa0", " ").strip()
    low = t.lower()
    currency = ("USD" if "$" in t or "usd" in low else "EUR" if "€" in t or "eur" in low
                else "GBP" if "£" in t or "gbp" in low else "IDR" if "rp" in low or "idr" in low else None)
    values = []
    for num, k in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(k)?", low):
        try:
            if re.fullmatch(r"\d+,\d{1,2}", num):  # "35,3k" = koma desimal (gaya Eropa), bukan pemisah ribuan
                value = float(num.replace(",", "."))
            else:
                value = float(num.replace(",", ""))
        except ValueError:
            continue
        values.append(value * (1000 if k else 1))
    period = ("hour" if re.search(r"/\s*h(?:ou)?r\b|hourly|per hour", low) else
              "month" if re.search(r"/\s*mo(?:nth)?\b|monthly|per month", low) else
              "day" if re.search(r"/\s*day\b|daily|per day", low) else "year")
    if not values:
        return None, None, None, currency
    if len(values) == 1:
        return values[0], None, period, currency
    return min(values[:2]), max(values[:2]), period, currency
