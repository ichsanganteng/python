"""Adapter LokerIndonesia.com.

Hasil verifikasi (13 Des 2026):
- robots.txt: "User-agent: * / Disallow:" (seluruh path diizinkan). Terms of Use tidak memuat larangan
  pengambilan data otomatis.
- Pencarian: https://www.lokerindonesia.com/cari-lowongan-kerja?q={keyword} dan
  /cari-lowongan-kerja/page/{n}?q={keyword} (WordPress, server-rendered). Kartu hasil memiliki
  h3.job-card-title > a[href$=".html"].
- Halaman detail memuat <script type="application/ld+json"> dengan @type JobPosting (datePosted,
  baseSalary, jobLocation, educationRequirements, employmentType, experienceRequirements).
- Banyak lowongan berumur lama (2023); tanggal disimpan apa adanya dan ditandai expired oleh cleaner.
"""
from __future__ import annotations

import json
import re
from typing import Any

from bs4 import BeautifulSoup

from src.scraper.base_scraper import BaseScraper, StructureChangedError
from src.utils.logging_config import get_logger

logger = get_logger("scraper.lokerindonesia")


class LokerIndonesiaAdapter(BaseScraper):
    source_code = "lokerindonesia"
    source_name = "LokerIndonesia.com"
    base_url = "https://www.lokerindonesia.com"
    robots_paths_used = ["/cari-lowongan-kerja", "/cari-lowongan-kerja/page/{n}", "/{kategori}/{sub}/lowongan-kerja-*.html"]
    # Batas detail yang diambil per halaman agar jumlah permintaan tetap sopan.
    max_details_per_page = 10

    def __init__(self, *args: Any, fetch_details: bool = True, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fetch_details = fetch_details

    def search_url(self, page: int) -> str:
        if page <= 1:
            return f"{self.base_url}/cari-lowongan-kerja"
        return f"{self.base_url}/cari-lowongan-kerja/page/{page}"

    def fetch_page(self, keyword: str, page: int, location: str | None = None) -> tuple[list[dict[str, Any]], int | None]:
        resp = self.client.get(self.search_url(page), params={"q": keyword})
        cards = self.parse_search_html(resp.text)
        records = []
        cards = [c for c in cards if not (self.fetch_details and self.should_skip(c.get("job_url")))]
        for card in cards[: self.max_details_per_page if self.fetch_details else None]:
            record = self.new_record(**card)
            if self.fetch_details:
                try:
                    detail_resp = self.client.get(card["job_url"])
                    record.update(self.parse_detail_html(detail_resp.text))
                except StructureChangedError:
                    raise
                except Exception as exc:  # detail gagal: simpan data kartu saja
                    logger.warning("Detail gagal untuk %s: %s", card["job_url"], exc.__class__.__name__)
            records.append(record)
        return records, None

    # -------------------------------------------------------------- parser
    def parse_search_html(self, html: str) -> list[dict[str, Any]]:
        soup = BeautifulSoup(html, "lxml")
        titles = soup.select("h3.job-card-title a[href]")
        if not titles:
            # Halaman valid tanpa hasil memuat teks pencarian; bedakan dengan perubahan struktur.
            if "cari-lowongan-kerja" not in html or soup.find("form") is None:
                raise StructureChangedError("elemen h3.job-card-title tidak ditemukan dan form pencarian hilang")
            return []
        cards = []
        for a in titles:
            href = a.get("href", "")
            if not href.endswith(".html"):
                continue
            row = a.find_parent("div", class_="row") or a.parent
            meta_text = row.get_text(" | ", strip=True) if row else ""
            edu = _after_label(meta_text, "Pendidikan")
            jtype = _after_label(meta_text, "Tipe")
            # Kategori dari segmen URL: /<kategori>/<sub>/lowongan-kerja-...html
            parts = [p for p in href.replace(self.base_url, "").split("/") if p]
            category = " / ".join(parts[:-1]) if len(parts) >= 2 else None
            cards.append({
                "job_id": "lokerindonesia-" + re.sub(r"\.html$", "", parts[-1]) if parts else None,
                "job_title": a.get_text(" ", strip=True),
                "job_url": href,
                "education_level_raw": edu,
                "job_type_raw": jtype,
                "category_raw": category,
            })
        return cards

    def parse_detail_html(self, html: str) -> dict[str, Any]:
        soup = BeautifulSoup(html, "lxml")
        posting = None
        for script in soup.find_all("script", type="application/ld+json"):
            if not script.string or "JobPosting" not in script.string:
                continue
            try:
                data = json.loads(script.string, strict=False)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                posting = data
                break
        if posting is None:
            raise StructureChangedError("JSON-LD JobPosting tidak ditemukan pada halaman detail")
        org = posting.get("hiringOrganization") or {}
        salary = posting.get("baseSalary") or {}
        value = salary.get("value") or {}
        address = (posting.get("jobLocation") or {}).get("address") or {}
        text = soup.get_text(" | ", strip=True)
        return {
            "company_name": org.get("name"),
            "job_description_raw": posting.get("description"),
            "qualifications_raw": posting.get("qualifications"),
            "required_skills_raw": _after_label(text, "Keahlian", stop="Pengalaman") or posting.get("skills"),
            "education_level_raw": posting.get("educationRequirements"),
            "job_type_raw": posting.get("employmentType"),
            "experience_level_raw": _after_label(text, "Level", stop="Silahkan"),
            "years_of_experience_raw": posting.get("experienceRequirements"),
            "salary_min_raw": value.get("minValue"),
            "salary_max_raw": value.get("maxValue"),
            "salary_period_raw": value.get("unitText"),
            "currency_raw": salary.get("currency"),
            "city_raw": address.get("addressLocality"),
            "province_raw": address.get("addressRegion"),
            "location_raw": ", ".join(x for x in (address.get("addressLocality"), address.get("addressRegion")) if x) or None,
            "country_raw": "Indonesia",
            "posted_date_raw": posting.get("datePosted"),
            "expired_date_raw": posting.get("validThrough"),
            "category_raw": posting.get("occupationalCategory"),
        }


def _after_label(text: str, label: str, stop: str | None = None) -> str | None:
    """Mengambil nilai setelah 'Label :' atau 'Label |' pada teks yang dipisah ' | '."""
    m = re.search(rf"{re.escape(label)}\s*[:|]\s*\|?\s*([^|]+)", text)
    if not m:
        return None
    value = m.group(1).strip()
    if stop and stop in value:
        value = value.split(stop)[0].strip()
    return value or None
