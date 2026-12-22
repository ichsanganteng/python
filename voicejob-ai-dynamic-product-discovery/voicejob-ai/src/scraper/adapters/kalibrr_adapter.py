"""Adapter Kalibrr Indonesia.

Hasil verifikasi (13 Des 2026, lihat docs/analysis/source_feasibility.md):
- robots.txt hanya melarang /root dan /candidate/profile.
- Halaman pencarian https://www.kalibrr.com/id-ID/home/te/{keyword} dirender server-side dan memuat
  JSON pada <script id="__NEXT_DATA__"> dengan props.pageProps.jobs (maks. 15 lowongan, sudah terfilter
  kata kunci: pageProps.filters.text) serta props.pageProps.count (total hasil).
- Pagination tidak tersedia lewat URL (varian /2, ?page=2, ?offset=15, /p/2 selalu mengembalikan offset 0;
  halaman berikutnya dimuat klien melalui API yang tidak kami akses). Karena itu adapter hanya mengambil
  satu halaman per kata kunci; volume data diperoleh dengan banyak kata kunci.
- Kode pendidikan/pengalaman yang terverifikasi dari halaman detail:
  educationLevel 200 = "Lulus SMA", 450 = "Lulus program Diploma (D3)", 550 = "Lulus program Sarjana (S1)".
  workExperience 100 = "Magang / OJT", 200 = "Lulusan Baru / Junior", 300 = "Supervisor / Asisten Manager".
  Kode lain disimpan apa adanya (raw) dan dinormalisasi sebagai tidak diketahui.
"""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup

from src.scraper.base_scraper import BaseScraper, StructureChangedError

EDUCATION_CODES = {200: "SMA", 450: "D3", 550: "S1"}
EXPERIENCE_CODES = {100: "Internship", 200: "Fresh graduate", 300: "Senior"}  # 300 = Supervisor/Asisten Manager


class KalibrrAdapter(BaseScraper):
    source_code = "kalibrr"
    source_name = "Kalibrr Indonesia"
    base_url = "https://www.kalibrr.com"
    robots_paths_used = ["/id-ID/home/te/{keyword}", "/id-ID/c/{company}/jobs/{id}/{slug}"]
    supports_pagination = False

    def search_url(self, keyword: str) -> str:
        return f"{self.base_url}/id-ID/home/te/{quote(keyword.strip())}"

    def fetch_page(self, keyword: str, page: int, location: str | None = None) -> tuple[list[dict[str, Any]], int | None]:
        if page > 1:
            return [], None  # pagination server-side tidak tersedia; hentikan di halaman pertama
        text = f"{keyword} {location}" if location else keyword
        resp = self.client.get(self.search_url(text))
        records, total = self.parse_search_html(resp.text)
        if location and not records:
            # Kata kunci + lokasi terlalu sempit: ulangi tanpa lokasi (lokasi tetap dinilai saat ranking).
            resp = self.client.get(self.search_url(keyword))
            records, total = self.parse_search_html(resp.text)
        return records, total

    # -------------------------------------------------------------- parser
    def parse_search_html(self, html: str) -> tuple[list[dict[str, Any]], int | None]:
        soup = BeautifulSoup(html, "lxml")
        script = soup.find("script", id="__NEXT_DATA__")
        if script is None or not script.string:
            raise StructureChangedError("script __NEXT_DATA__ tidak ditemukan")
        try:
            data = json.loads(script.string)
            page_props = data["props"]["pageProps"]
            jobs = page_props["jobs"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise StructureChangedError(f"struktur __NEXT_DATA__ berubah: {exc}") from exc
        if not isinstance(jobs, list):
            raise StructureChangedError("pageProps.jobs bukan list")
        total = page_props.get("count") if isinstance(page_props.get("count"), int) else None
        records = [self._job_to_record(job) for job in jobs if isinstance(job, dict)]
        return [r for r in records if r], total

    def _job_to_record(self, job: dict[str, Any]) -> dict[str, Any] | None:
        job_id = job.get("id")
        name = job.get("name")
        company = job.get("company") or {}
        code = company.get("code") or (job.get("companyInfo") or {}).get("code")
        slug = job.get("slug") or ""
        if not job_id or not name or not code:
            return None
        loc = (job.get("googleLocation") or {}).get("addressComponents") or {}
        work_mode = None
        if job.get("isWorkFromHome"):
            work_mode = "Remote"
        elif job.get("isHybrid"):
            work_mode = "Hybrid"
        elif job.get("isWorkFromHome") is False and job.get("isHybrid") is False:
            work_mode = "On-site"
        skills = job.get("jobSdsSkills") or []
        skill_names = [s.get("name") if isinstance(s, dict) else str(s) for s in skills]
        edu_code = job.get("educationLevel")
        exp_code = job.get("workExperience")
        return self.new_record(
            job_id=f"kalibrr-{job_id}",
            job_title=name,
            company_name=company.get("name") or job.get("companyName"),
            company_industry=company.get("industry"),
            category_raw=job.get("function"),
            location_raw=", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x) or None,
            city_raw=loc.get("city"),
            province_raw=loc.get("region"),
            country_raw=loc.get("country"),
            job_type_raw=job.get("tenure"),
            work_mode_raw=work_mode,
            education_level_raw=EDUCATION_CODES.get(edu_code, f"code:{edu_code}" if edu_code is not None else None),
            experience_level_raw=(
                "Fresh graduate" if job.get("isOpenToFreshGrads") and exp_code in (None, 200)
                else EXPERIENCE_CODES.get(exp_code, f"code:{exp_code}" if exp_code is not None else None)
            ),
            years_of_experience_raw=None,
            required_skills_raw=", ".join(s for s in skill_names if s) or None,
            salary_min_raw=job.get("baseSalary") if job.get("salaryShown", True) else None,
            salary_max_raw=job.get("maximumSalary") if job.get("salaryShown", True) else None,
            salary_period_raw=job.get("salaryInterval"),
            currency_raw=job.get("salaryCurrency"),
            job_description_raw=job.get("description"),
            qualifications_raw=job.get("qualifications"),
            benefits_raw=", ".join((job.get("perks") or {}).get("types") or []) or None,
            posted_date_raw=job.get("activationDate") or job.get("createdAt"),
            expired_date_raw=job.get("applicationEndDate"),
            job_url=f"{self.base_url}/id-ID/c/{code}/jobs/{job_id}/{slug}",
        )
