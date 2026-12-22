"""Adapter Karirhub Kemnaker (karirhub.kemnaker.go.id), portal lowongan resmi Kementerian Ketenagakerjaan.

Hasil verifikasi (18 Des 2026, permintaan HTTP nyata):
- robots.txt: `User-agent: * / Allow: /`, melarang /admin/, /dashboard/, /private/, /internal/, /api/, /auth/,
  /login, /register. Halaman daftar dan detail lowongan berada pada jalur yang diizinkan.
- Pencarian kata kunci di situs dijalankan klien melalui /api/ (dilarang robots) dan parameter ?search=/?q=
  tidak dirender server, sehingga adapter TIDAK memakai pencarian situs. Sebagai gantinya adapter membaca
  halaman daftar terbaru /lowongan-dalam-negeri/lowongan?page=n (server-rendered, 18 lowongan/halaman,
  paginasi terbukti tanpa tumpang tindih), menyaring judul sesuai kata kunci, lalu membaca halaman detail.
- Kartu daftar: h4 > a[href^=/lowongan-dalam-negeri/lowongan/], p perusahaan, "Kisaran Gaji", "Lamar sebelum
  <tanggal>", waktu relatif ("sekitar 2 jam yang lalu"). Halaman detail: h1 judul, lokasi, "Batas waktu lamaran",
  pasangan label/nilai (Bidang pekerjaan, Jenis pekerjaan, Rentang gaji, Minimal pendidikan, Minimal pengalaman),
  blok "Deskripsi Pekerjaan", "Persyaratan Khusus", nama perusahaan + industri, serta kanal asal ("Lowongan dari").
- Tidak ditemukan halaman Syarat & Ketentuan; situs pemerintah publik tanpa login. Tidak ada CAPTCHA/anti-bot
  yang dilewati. Rate limit 2 detik per permintaan, timeout 20 detik, retry terbatas (HttpClient).
- Gaji "Dirahasiakan" dan pengalaman/pendidikan "Tidak ditentukan" disimpan sebagai tidak diketahui (None).
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from bs4 import BeautifulSoup

from src.config import load_settings
from src.scraper.base_scraper import BaseScraper, StructureChangedError
from src.utils.logging_config import get_logger
from src.utils.text import normalize_key, normalize_whitespace

logger = get_logger("scraper.karirhub")

LIST_PATH = "/lowongan-dalam-negeri/lowongan"
_UUID_RE = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$")
_DATE_RE = r"(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})"
_RELATIVE_RE = re.compile(r"(?:(\d+)\s+(menit|jam|hari|minggu|bulan|tahun)\s+yang lalu|baru saja)")
_UNKNOWN_VALUES = {"", "-", "dirahasiakan", "tidak ditentukan", "tidak ada data", "tidak ada preferensi"}
MATCH_ALL = {"", "*", "semua"}


class KarirhubAdapter(BaseScraper):
    source_code = "karirhub"
    source_name = "Karirhub Kemnaker"
    base_url = "https://karirhub.kemnaker.go.id"
    robots_paths_used = [LIST_PATH + "?page={n}", LIST_PATH + "/{slug}-{uuid}"]
    supports_pagination = True

    def __init__(self, *args: Any, fetch_details: bool = True, max_details_per_page: int | None = None,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cfg = load_settings()["scraper"]
        self.fetch_details = fetch_details
        self.max_details_per_page = int(cfg.get("karirhub_max_details_per_page", 8)
                                        if max_details_per_page is None else max_details_per_page)

    # ----------------------------------------------------------------- run
    def fetch_page(self, keyword: str, page: int, location: str | None = None) -> tuple[list[dict[str, Any]], int | None]:
        resp = self.client.get(f"{self.base_url}{LIST_PATH}", params={"page": page})
        cards = self.parse_listing_html(resp.text)
        self._last_page_item_count = len(cards)  # halaman berisi kartu walau tak ada judul yang cocok: lanjutkan paginasi
        matched = [c for c in cards if self.title_matches(c["job_title"], keyword)]
        matched = [c for c in matched if not (self.fetch_details and self.should_skip(c["job_url"]))]
        records = []
        for card in matched[: self.max_details_per_page if self.fetch_details else None]:
            record = self.new_record(**card)
            if self.fetch_details:
                try:
                    detail_resp = self.client.get(card["job_url"])
                    record.update(self.parse_detail_html(detail_resp.text, card["job_url"]))
                except StructureChangedError:
                    raise
                except Exception as exc:  # detail gagal: simpan data kartu saja
                    logger.warning("Detail gagal untuk %s: %s", card["job_url"], exc.__class__.__name__)
            records.append(record)
        return records, None

    @staticmethod
    def title_matches(title: str | None, keyword: str | None) -> bool:
        """Judul memuat seluruh token kata kunci; bila tidak, cukup satu token panjang (>=4 huruf) sebagai kata utuh."""
        kw = normalize_key(keyword or "")
        if kw in MATCH_ALL:
            return True
        tokens = [t for t in kw.split() if len(t) > 1]
        title_key = normalize_key(title or "")
        if not tokens or not title_key:
            return False
        words = set(title_key.split())
        if all(t in words or re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", title_key) for t in tokens):
            return True
        return any(len(t) >= 4 and t in words for t in tokens)

    # -------------------------------------------------------------- parser
    def parse_listing_html(self, html: str) -> list[dict[str, Any]]:
        soup = BeautifulSoup(html, "lxml")
        anchors = soup.select(f'h4 a[href^="{LIST_PATH}/"]')
        if not anchors:
            if "lowongan-dalam-negeri" not in html or soup.find("h1") is None and soup.find("h2") is None:
                raise StructureChangedError("kartu lowongan (h4 > a) tidak ditemukan pada halaman daftar")
            return []  # halaman valid tanpa kartu (melewati halaman terakhir)
        cards = []
        for a in anchors:
            href = a.get("href", "")
            uuid = _UUID_RE.search(href)
            node = a
            for _ in range(8):
                if node.parent is None:
                    break
                node = node.parent
                if "Lamar sebelum" in node.get_text():
                    break
            text = node.get_text(" | ", strip=True).replace("\xa0", " ")
            h4 = a.find_parent("h4")
            company_p = h4.find_next_sibling("p") if h4 else None
            deadline = re.search(r"Lamar sebelum\s*\|?\s*" + _DATE_RE, text)
            posted = _RELATIVE_RE.search(text)
            salary_text = _after_label(text, "Kisaran Gaji")
            lo, hi = parse_salary_text(salary_text)
            cards.append({
                "job_id": f"karirhub-{uuid.group(1) if uuid else href.rsplit('/', 1)[-1]}",
                "job_title": a.get_text(" ", strip=True),
                "job_url": f"{self.base_url}{href}",
                "company_name": company_p.get_text(" ", strip=True) if company_p and company_p.get_text(strip=True) else None,
                "salary_min_raw": lo,
                "salary_max_raw": hi,
                "salary_period_raw": "month" if (lo or hi) else None,
                "currency_raw": "IDR" if (lo or hi) else None,
                "expired_date_raw": deadline.group(1) if deadline else None,
                "posted_date_raw": relative_to_date(posted.group(0)) if posted else None,
                "country_raw": "Indonesia",
            })
        return cards

    def parse_detail_html(self, html: str, url: str | None = None) -> dict[str, Any]:
        soup = BeautifulSoup(html, "lxml")
        h1 = soup.find("h1")
        if h1 is None:
            raise StructureChangedError("judul (h1) tidak ditemukan pada halaman detail")
        text = soup.get_text(" | ", strip=True).replace("\xa0", " ")
        if "Batas waktu lamaran" not in text and "Deskripsi Pekerjaan" not in text:
            raise StructureChangedError("label 'Batas waktu lamaran'/'Deskripsi Pekerjaan' tidak ditemukan")
        loc_div = h1.find_next_sibling("div")
        location = None
        if loc_div is not None:
            first = loc_div.find("div")
            location = normalize_whitespace(first.get_text(" ", strip=True)) if first else None
        deadline = re.search(r"Batas waktu lamaran\s*\|?\s*" + _DATE_RE, text)
        posted = _RELATIVE_RE.search(text)
        fields = {label: _value_after_label(soup, label) for label in (
            "Bidang pekerjaan", "Jenis pekerjaan", "Rentang gaji", "Minimal pendidikan", "Minimal pengalaman")}
        description_html = _block_after_label(soup, "Deskripsi Pekerjaan")
        requirements_html = _block_after_label(soup, "Persyaratan Khusus")
        company_name, industry = _company_block(soup)
        lo, hi = parse_salary_text(fields.get("Rentang gaji"))
        city_raw, province_raw = split_location(location)
        detail: dict[str, Any] = {
            "job_title": h1.get_text(" ", strip=True) or None,
            # "Kota Adm. Jakarta Pusat, DKI Jakarta" -> "Jakarta Pusat, DKI Jakarta" agar kota dikenali normalizer
            "location_raw": ", ".join(x for x in (city_raw, province_raw) if x) or location,
            "city_raw": city_raw,
            "province_raw": province_raw,
            "country_raw": "Indonesia",
            "category_raw": _clean_value(fields.get("Bidang pekerjaan")),
            "job_type_raw": _clean_value(fields.get("Jenis pekerjaan")),
            "education_level_raw": _clean_value(fields.get("Minimal pendidikan")),
            "years_of_experience_raw": _clean_value(fields.get("Minimal pengalaman")),
            "salary_min_raw": lo,
            "salary_max_raw": hi,
            "salary_period_raw": "month" if (lo or hi) else None,
            "currency_raw": "IDR" if (lo or hi) else None,
            "job_description_raw": description_html,
            "qualifications_raw": None if _clean_value(_strip_tags(requirements_html)) is None else requirements_html,
            "expired_date_raw": deadline.group(1) if deadline else None,
        }
        if posted:
            detail["posted_date_raw"] = relative_to_date(posted.group(0))
        if company_name:
            detail["company_name"] = company_name
        if industry:
            detail["company_industry"] = industry
        return detail


# ------------------------------------------------------------------ helpers
def _after_label(text: str, label: str) -> str | None:
    m = re.search(rf"{re.escape(label)}\s*\|\s*([^|]+)", text)
    return m.group(1).strip() if m else None


def _value_after_label(soup: BeautifulSoup, label: str) -> str | None:
    node = soup.find(lambda tag: tag.name == "div" and tag.get_text(strip=True) == label)
    if node is None:
        return None
    sib = node.find_next_sibling("div")
    return normalize_whitespace(sib.get_text(" ", strip=True)) if sib else None


def _block_after_label(soup: BeautifulSoup, label: str) -> str | None:
    node = soup.find(lambda tag: tag.name == "div" and tag.get_text(strip=True) == label)
    if node is None:
        return None
    sib = node.find_next_sibling("div")
    return sib.decode_contents() if sib else None


def _company_block(soup: BeautifulSoup) -> tuple[str | None, str | None]:
    link = soup.find("a", href=re.compile(r"^/perusahaan/"))
    if link is None:
        return None, None
    box = link.find_parent("div")
    box = box.parent if box is not None else None
    if box is None:
        return None, None
    divs = [d for d in box.find_all("div", recursive=False)]
    name = normalize_whitespace(divs[0].get_text(" ", strip=True)) if divs else None
    span = box.find("span")
    industry = normalize_whitespace(span.get_text(" ", strip=True)) if span else None
    return (name or None), (industry or None)


def _strip_tags(html: str | None) -> str | None:
    if not html:
        return None
    return normalize_whitespace(re.sub(r"<[^>]+>", " ", html))


def _clean_value(value: str | None) -> str | None:
    if value is None:
        return None
    v = normalize_whitespace(value)
    return None if normalize_key(v) in _UNKNOWN_VALUES else v


def parse_salary_text(text: str | None) -> tuple[float | None, float | None]:
    """'Rp 12 jt-Rp 13 jt' -> (12e6, 13e6); 'Rp 4.500.000' -> (4.5e6, None); 'Dirahasiakan' -> (None, None)."""
    if not text:
        return None, None
    t = text.replace("\xa0", " ").lower()
    if normalize_key(t) in _UNKNOWN_VALUES:
        return None, None
    values = []
    for num, unit in re.findall(r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(jt|juta|rb|ribu|k)?", t):
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", num):
            value = float(re.sub(r"[.,]", "", num))
        else:
            value = float(num.replace(",", "."))
        value *= {"jt": 1e6, "juta": 1e6, "rb": 1e3, "ribu": 1e3, "k": 1e3}.get(unit, 1)
        if value >= 1000:
            values.append(value)
    if not values:
        return None, None
    if len(values) == 1:
        return values[0], None
    return min(values[:2]), max(values[:2])


def relative_to_date(text: str | None, today: date | None = None) -> str | None:
    """'sekitar 2 jam yang lalu' -> tanggal hari ini; '3 hari yang lalu' -> hari ini - 3 (presisi hari)."""
    if not text:
        return None
    today = today or date.today()
    m = _RELATIVE_RE.search(text.lower())
    if not m:
        return None
    if m.group(1) is None:
        return today.isoformat()
    n, unit = int(m.group(1)), m.group(2)
    days = {"menit": 0, "jam": 0, "hari": n, "minggu": 7 * n, "bulan": 30 * n, "tahun": 365 * n}[unit]
    return (today - timedelta(days=days)).isoformat()


def split_location(location: str | None) -> tuple[str | None, str | None]:
    """'Kota Adm. Jakarta Pusat, DKI Jakarta' -> ('Jakarta Pusat', 'DKI Jakarta'); 'Indonesia' -> (None, None)."""
    if not location:
        return None, None
    parts = [p.strip() for p in location.split(",") if p.strip()]
    if not parts or normalize_key(parts[0]) == "indonesia":
        return None, None
    city = re.sub(r"^(Kota Adm\.?|Kota Administrasi|Kota|Kab\.?|Kabupaten)\s+", "", parts[0], flags=re.I).strip() or None
    province = parts[1] if len(parts) > 1 else None
    return city, province
