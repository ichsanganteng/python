"""Adapter Dealls (dealls.com).

Hasil verifikasi (13 Des 2026):
- robots.txt: "User-agent: * / Allow: /" dengan Sitemap https://dealls.com/sitemap.xml.
- Syarat & Ketentuan (/terms-and-condition) melarang mengganggu server dan mengekstraksi kode sumber,
  tidak memuat larangan pengambilan data lowongan publik.
- Daftar lowongan pada /loker dimuat client-side (API), sehingga adapter TIDAK memakai pencarian situs.
  Sebagai gantinya: sitemap resmi https://dealls.com/sitemap-dynamic.xml (±5.400 URL /loker/<slug>~<company>)
  disaring berdasarkan kata kunci pada slug, lalu halaman detail diambil (maks. `max_details` per kata kunci).
- Halaman detail server-rendered: <script id="__NEXT_DATA__"> berisi dehydratedState dengan objek job
  (role, employmentTypes, workplaceType, location.city/country, salaryRange, publishedAt, closed,
  candidatePreference.skills/lastEducations, company) dan <script type="application/ld+json"> JobPosting.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from bs4 import BeautifulSoup

from src.scraper.base_scraper import BaseScraper, StructureChangedError
from src.utils.logging_config import get_logger
from src.utils.text import normalize_key

logger = get_logger("scraper.dealls")

EMPLOYMENT_TYPES = {"fullTime": "Full-time", "partTime": "Part-time", "internship": "Internship",
                    "freelance": "Freelance", "contract": "Contract", "temporary": "Temporary"}
WORKPLACE_TYPES = {"onSite": "On-site", "remote": "Remote", "hybrid": "Hybrid"}
_SITEMAP_TTL_SEC = 1800


class DeallsAdapter(BaseScraper):
    source_code = "dealls"
    source_name = "Dealls"
    base_url = "https://dealls.com"
    robots_paths_used = ["/sitemap-dynamic.xml", "/loker/{slug}~{company}"]
    supports_pagination = False
    max_details = 10

    _sitemap_cache: tuple[float, list[str]] | None = None

    # ------------------------------------------------------------- sitemap
    def load_sitemap_urls(self) -> list[str]:
        cache = DeallsAdapter._sitemap_cache
        if cache and time.monotonic() - cache[0] < _SITEMAP_TTL_SEC:
            return cache[1]
        resp = self.client.get(f"{self.base_url}/sitemap-dynamic.xml")
        urls = re.findall(r"<loc>\s*(https://dealls\.com/loker/[^<\s]+)\s*</loc>", resp.text)
        if not urls:
            raise StructureChangedError("sitemap-dynamic.xml tidak memuat URL /loker/")
        DeallsAdapter._sitemap_cache = (time.monotonic(), urls)
        return urls

    @staticmethod
    def match_urls(urls: list[str], keyword: str, limit: int) -> list[str]:
        """Memilih URL yang slug-nya memuat seluruh token kata kunci (mis. 'data analyst' -> data-analyst-3~pt-x)."""
        tokens = [t for t in normalize_key(keyword).split() if len(t) > 1]
        if not tokens:
            return []
        exact, partial = [], []
        joined = "-".join(tokens)
        for url in urls:
            slug = url.rsplit("/loker/", 1)[-1].split("~")[0].lower()
            if joined in slug:
                exact.append(url)
            elif all(t in slug.split("-") for t in tokens):
                partial.append(url)
        picked = exact + partial
        return picked[:limit]

    # ----------------------------------------------------------------- run
    def fetch_page(self, keyword: str, page: int, location: str | None = None) -> tuple[list[dict[str, Any]], int | None]:
        if page > 1:
            return [], None
        urls = self.load_sitemap_urls()
        matched = [u for u in self.match_urls(urls, keyword, self.max_details * 3) if not self.should_skip(u)]
        matched = matched[: self.max_details]
        total_match = len([u for u in urls if normalize_key(keyword).replace(" ", "-") in u.lower()])
        records = []
        for url in matched:
            try:
                resp = self.client.get(url)
                record = self.parse_detail_html(resp.text, url)
                if record:
                    records.append(record)
            except StructureChangedError:
                raise
            except Exception as exc:  # satu detail gagal tidak menghentikan kata kunci
                logger.warning("Detail gagal %s: %s", url, exc.__class__.__name__)
        return records, total_match or None

    # -------------------------------------------------------------- parser
    def parse_detail_html(self, html: str, url: str) -> dict[str, Any] | None:
        soup = BeautifulSoup(html, "lxml")
        script = soup.find("script", id="__NEXT_DATA__")
        if script is None or not script.string:
            raise StructureChangedError("script __NEXT_DATA__ tidak ditemukan pada halaman detail")
        try:
            page_props = json.loads(script.string)["props"]["pageProps"]
            queries = page_props["dehydratedState"]["queries"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise StructureChangedError(f"struktur __NEXT_DATA__ berubah: {exc}") from exc
        job = None
        for q in queries:
            data = (q.get("state") or {}).get("data")
            if isinstance(data, dict) and "role" in data and "employmentTypes" in data:
                job = data
                break
        if job is None:
            raise StructureChangedError("objek job (role/employmentTypes) tidak ditemukan di dehydratedState")
        posting = self._jsonld_posting(soup)
        if job.get("closed") or job.get("status") not in (None, "active"):
            logger.info("Lowongan Dealls ditutup/dilewati: %s", url)
        loc = job.get("location") or {}
        city = ((loc.get("city") or {}).get("name")) if isinstance(loc, dict) else None
        country = ((loc.get("country") or {}).get("name")) if isinstance(loc, dict) else None
        company = job.get("company") or {}
        pref = job.get("candidatePreference") or {}
        skills = [s.get("name") for s in (pref.get("skills") or []) if isinstance(s, dict) and s.get("name")]
        salary = job.get("salaryRange") or {}
        base_salary = (posting or {}).get("baseSalary") or {}
        sal_value = base_salary.get("value") or {}
        emp_types = [EMPLOYMENT_TYPES.get(t, t) for t in (job.get("employmentTypes") or [])]
        edu_codes = pref.get("lastEducations") or []
        description = "\n".join(x for x in (job.get("description"), job.get("responsibilities")) if x) or (posting or {}).get("description")
        return self.new_record(
            job_id=f"dealls-{job.get('id') or job.get('slug')}",
            job_title=job.get("role") or (posting or {}).get("title"),
            company_name=company.get("name") or ((posting or {}).get("hiringOrganization") or {}).get("name"),
            company_industry=company.get("industry") if isinstance(company.get("industry"), str) else
            ((company.get("industry") or {}).get("name") if isinstance(company.get("industry"), dict) else None),
            category_raw=(job.get("category") or {}).get("name") if isinstance(job.get("category"), dict) else job.get("category"),
            location_raw=", ".join(x for x in (city, country) if x) or None,
            city_raw=city,
            country_raw=country,
            job_type_raw=", ".join(emp_types) or None,
            work_mode_raw=WORKPLACE_TYPES.get(job.get("workplaceType"), job.get("workplaceType")),
            education_level_raw=((posting or {}).get("educationRequirements")
                                 or (f"code:{','.join(str(c) for c in edu_codes)}" if edu_codes else None)),
            experience_level_raw=None,
            years_of_experience_raw=(posting or {}).get("experienceRequirements"),
            required_skills_raw=", ".join(skills) or None,
            salary_min_raw=salary.get("start") if isinstance(salary, dict) else (sal_value.get("minValue") or None),
            salary_max_raw=salary.get("end") if isinstance(salary, dict) else (sal_value.get("maxValue") or None),
            salary_period_raw=(sal_value.get("unitText") or ("month" if salary else None)),
            currency_raw=(base_salary.get("currency") or ("IDR" if salary else None)),
            job_description_raw=description,
            qualifications_raw=job.get("requirements"),
            benefits_raw=None,
            posted_date_raw=job.get("publishedAt") or (posting or {}).get("datePosted"),
            expired_date_raw=(posting or {}).get("validThrough"),
            job_url=url,
        )

    @staticmethod
    def _jsonld_posting(soup: BeautifulSoup) -> dict[str, Any] | None:
        for script in soup.find_all("script", type="application/ld+json"):
            if not script.string or "JobPosting" not in script.string:
                continue
            try:
                data = json.loads(script.string, strict=False)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return data
        return None
