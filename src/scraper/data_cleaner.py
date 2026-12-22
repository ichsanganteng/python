"""Data cleaning & preprocessing dataset lowongan: validasi, deduplikasi, normalisasi, laporan kualitas data."""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any, Callable, Iterable
from urllib.parse import urlparse

from src.config import load_settings
from src.nlp.dictionaries import (
    CATEGORY_KEYWORDS,
    EDUCATION_SYNONYMS,
    EXPERIENCE_SYNONYMS,
    JOB_TITLE_SYNONYMS,
    JOB_TYPE_SYNONYMS,
    KALIBRR_FUNCTION_TO_CATEGORY,
    REMOTE_GLOBAL_COUNTRY,
    SKILL_SYNONYMS,
    WORK_MODE_SYNONYMS,
)
from src.nlp.location_normalizer import LocationInfo, normalize_location_text
from src.nlp.salary_parser import parse_job_salary
from src.utils.logging_config import get_logger
from src.utils.text import clean_html, make_fingerprint, normalize_key, normalize_whitespace
from src.utils.time_utils import iso_now, parse_date

logger = get_logger("cleaner")

CLEAN_FIELDS = [
    "job_id", "job_title", "company_name", "company_industry", "category", "province", "city", "country",
    "job_type", "work_mode", "education_level", "experience_level", "years_of_experience", "required_skills",
    "salary_min", "salary_max", "salary_period", "currency", "job_description", "qualifications", "benefits",
    "posted_date", "expired_date", "is_expired", "source", "job_url", "search_keyword", "scraped_at", "fingerprint",
]
COMPLETENESS_FIELDS = ["company_name", "category", "province", "city", "job_type", "work_mode", "education_level",
                       "experience_level", "required_skills", "salary_min", "job_description", "qualifications",
                       "posted_date", "expired_date"]


@dataclass
class QualityReport:
    raw_count: int = 0
    valid_count: int = 0
    duplicate_count: int = 0
    invalid_count: int = 0
    cleaned_count: int = 0
    non_indonesia_count: int = 0
    expired_count: int = 0
    completeness_pct: dict[str, float] = field(default_factory=dict)
    invalid_reasons: dict[str, int] = field(default_factory=dict)
    processing_time_ms: int = 0
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ------------------------------------------------------------------ normalizers
def is_valid_url(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def normalize_job_type(raw: str | None) -> str | None:
    if not raw:
        return None
    key = normalize_key(raw).replace("_", " ")
    key = {"full time": "full time", "fulltime": "full time", "contractual": "contract"}.get(key, key)
    if key in JOB_TYPE_SYNONYMS:
        return JOB_TYPE_SYNONYMS[key]
    for phrase, canon in sorted(JOB_TYPE_SYNONYMS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(phrase)}\b", key):
            return canon
    return None


def normalize_work_mode(raw: str | None, text_hint: str | None = None) -> str | None:
    if raw:
        key = normalize_key(raw)
        if key in WORK_MODE_SYNONYMS:
            return WORK_MODE_SYNONYMS[key]
        for phrase, canon in WORK_MODE_SYNONYMS.items():
            if re.search(rf"\b{re.escape(phrase)}\b", key):
                return canon
    if text_hint:
        t = text_hint.lower()
        if re.search(r"\b(remote|work from home|wfh|fully remote)\b", t):
            return "Remote"
        if re.search(r"\bhybrid\b", t):
            return "Hybrid"
    return None


def normalize_education(raw: str | None) -> str | None:
    if not raw:
        return None
    key = normalize_key(raw).replace("/", " ")
    if key.startswith("code:"):
        return None
    # ambil jenjang terendah yang disebut, mis. "SMA/SMK/STM" -> SMA, "D3/S1" -> D3
    found = []
    for phrase, canon in EDUCATION_SYNONYMS.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", key):
            found.append(canon)
    if not found:
        return None
    order = {"SMA": 0, "SMK": 0, "D1": 1, "D2": 1, "D3": 1, "D4": 2, "S1": 2, "S2": 3, "S3": 4}
    lowest = sorted(found, key=lambda c: order.get(c, 9))[0]
    return "D3" if lowest in ("D1", "D2") else lowest


def normalize_experience(raw: str | None, title: str | None = None, years: float | None = None) -> str | None:
    if raw:
        key = normalize_key(raw)
        if key.startswith("code:"):
            return None
        if key in ("staff non management non supervisor", "staff"):
            return "Entry level"
        for phrase, canon in sorted(EXPERIENCE_SYNONYMS.items(), key=lambda kv: -len(kv[0])):
            if re.search(rf"\b{re.escape(phrase)}\b", key):
                return "Fresh graduate" if canon == "Internship" else canon
    if title:
        tk = normalize_key(title)
        if re.search(r"\b(senior|sr|lead|supervisor|spv)\b", tk):
            return "Senior"
        if re.search(r"\b(manager|manajer|head|kepala|director|direktur)\b", tk):
            return "Manager"
        if re.search(r"\b(junior|jr)\b", tk):
            return "Junior"
        if re.search(r"\b(intern|internship|magang|trainee|apprentice)\b", tk):
            return "Fresh graduate"
    if years is not None:
        return "Fresh graduate" if years == 0 else "Junior" if years <= 2 else "Mid level" if years <= 5 else "Senior"
    return None


def parse_years(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:\+|plus)?\s*(?:tahun|thn|years?|yrs?)", str(raw).lower())
    if m:
        return float(m.group(1).replace(",", "."))
    if re.search(r"fresh|lulusan baru|tanpa pengalaman", str(raw).lower()):
        return 0.0
    return None


def infer_category(title: str | None, category_raw: str | None, description: str | None = None) -> str | None:
    if category_raw and category_raw in KALIBRR_FUNCTION_TO_CATEGORY:
        mapped = KALIBRR_FUNCTION_TO_CATEGORY[category_raw]
        if mapped != "Other":
            return mapped
    tk = normalize_key(title or "")
    for phrase in sorted(JOB_TITLE_SYNONYMS, key=len, reverse=True):
        if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", tk):
            return JOB_TITLE_SYNONYMS[phrase][1]
    text = f"{tk} {normalize_key(category_raw or '')}"
    scores: dict[str, int] = {}
    for cat, kws in CATEGORY_KEYWORDS.items():
        for kw in kws:
            if kw in text:
                scores[cat] = scores.get(cat, 0) + (2 if kw in tk else 1)
    if scores:
        return max(scores.items(), key=lambda kv: kv[1])[0]
    if category_raw in KALIBRR_FUNCTION_TO_CATEGORY:
        return KALIBRR_FUNCTION_TO_CATEGORY[category_raw]
    return "Other" if title else None


_SKILL_PATTERNS: list[tuple[str, str, "re.Pattern[str]"]] = []


def _skill_patterns() -> list[tuple[str, str, "re.Pattern[str]"]]:
    """Pola skill dikompilasi sekali (sebelumnya ±300 regex dikompilasi ulang per record saat cleaning)."""
    if not _SKILL_PATTERNS:
        for phrase, canon in SKILL_SYNONYMS.items():
            if len(phrase) < 3 and phrase not in ("c#", "go", "r", "js"):
                continue
            _SKILL_PATTERNS.append((phrase, canon, re.compile(rf"(?<![a-z0-9+#.]){re.escape(phrase)}(?![a-z0-9+#])")))
    return _SKILL_PATTERNS


_SKILL_INDEX: dict[str, list[tuple[int, str, "re.Pattern[str]"]]] = {}


def _skill_index() -> dict[str, list[tuple[int, str, "re.Pattern[str]"]]]:
    """Indeks pola skill berdasarkan token pertama frasa.

    Setiap pola berawalan lookbehind `(?<![a-z0-9+#.])`, sehingga kecocokan selalu dimulai pada awal token
    corpus; pola hanya perlu diuji bila token pertamanya ada di corpus. Audit 18 Des 2026: 280.320 `re.search`
    (63% waktu cleaning 650 record) turun menjadi beberapa ratus tanpa mengubah hasil (urutan asli dipertahankan).
    """
    if not _SKILL_INDEX:
        for order, (phrase, canon, pattern) in enumerate(_skill_patterns()):
            first = phrase.split()[0].rstrip(".") or phrase
            _SKILL_INDEX.setdefault(first, []).append((order, canon, pattern))
    return _SKILL_INDEX


def _token_keys(token: str) -> set[str]:
    """Kunci indeks untuk satu token corpus: token utuh, tanpa titik akhir, dan tiap awalan sebelum titik
    ("nuxt.js" -> {"nuxt.js", "nuxt"}) karena lookahead pola mengizinkan titik setelah frasa."""
    keys = {token, token.rstrip(".")}
    parts = token.split(".")
    for i in range(1, len(parts)):
        keys.add(".".join(parts[:i]))
    keys.discard("")
    return keys


def _match_skill_patterns(corpus: str) -> list[str]:
    index = _skill_index()
    tokens: set[str] = set()
    for tok in re.findall(r"[a-z0-9+#.]+", corpus):  # karakter lain adalah batas token (sama dengan lookbehind pola)
        tokens |= _token_keys(tok)
    found: list[tuple[int, str]] = []
    seen: set[int] = set()
    for tok in tokens:
        for order, canon, pattern in index.get(tok, ()):
            if order in seen:
                continue
            if pattern.search(corpus):
                seen.add(order)
                found.append((order, canon))
    return [canon for _, canon in sorted(found)]


def extract_job_skills(skills_raw: Any, *texts: str | None) -> list[str]:
    skills: list[str] = []
    if isinstance(skills_raw, list):
        skills.extend(str(s).strip() for s in skills_raw if s)
    elif isinstance(skills_raw, str) and skills_raw.strip():
        skills.extend(s.strip() for s in re.split(r"[,;/|\n]", skills_raw) if s.strip() and len(s.strip()) < 40)
    corpus = " ".join(normalize_key(t) for t in texts if t)
    skills.extend(_match_skill_patterns(corpus))
    seen: set[str] = set()
    out = []
    for s in skills:
        key = s.lower()
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out[:30]


_REMOTE_GLOBAL_RE = re.compile(r"\b(worldwide|anywhere|global|asia|apac|asia pacific|southeast asia|south east asia)\b")
_REMOTE_MODES = {"remote", "wfh", "work from home", "fully remote", "wfa", "work from anywhere"}


def is_remote_global(work_mode_raw: Any, country_raw: Any, location_raw: Any) -> bool:
    """True bila lowongan remote yang wilayah pelamarnya mencakup Indonesia (Worldwide/Anywhere/Asia/APAC)."""
    if normalize_key(work_mode_raw or "") not in _REMOTE_MODES:
        return False
    scope = normalize_key(country_raw or "") or normalize_key(location_raw or "")
    return bool(scope) and bool(_REMOTE_GLOBAL_RE.search(scope))


# ------------------------------------------------------------------ cleaning
def clean_record(raw: dict[str, Any], today: date | None = None, max_age_days: int = 180) -> tuple[dict[str, Any] | None, str | None]:
    """Membersihkan satu record mentah. Mengembalikan (record_bersih, alasan_invalid)."""
    today = today or date.today()
    title = normalize_whitespace(clean_html(raw.get("job_title")) or "")
    url = (raw.get("job_url") or "").strip()
    if not title or len(title) < 2:
        return None, "judul kosong"
    if not is_valid_url(url):
        return None, "url tidak valid"
    if not raw.get("source"):
        return None, "sumber kosong"
    country_raw = normalize_key(raw.get("country_raw") or "")
    remote_global = is_remote_global(raw.get("work_mode_raw"), raw.get("country_raw"), raw.get("location_raw"))
    if remote_global:
        # Remote internasional (mis. Remotive "Worldwide"): tidak ada kota/provinsi; negara ditandai khusus.
        location = LocationInfo(raw_text=raw.get("location_raw"), country=REMOTE_GLOBAL_COUNTRY)
        city = province = None
    else:
        location = normalize_location_text(raw.get("location_raw") or raw.get("city_raw") or raw.get("province_raw"))
        city = location.city
        province = location.province
        if raw.get("city_raw") and not city:
            city = normalize_whitespace(raw["city_raw"]).title()
        if raw.get("province_raw") and not province:
            from src.nlp.indonesia_regions import canonical_province
            province = canonical_province(raw["province_raw"])
        if country_raw and country_raw not in ("indonesia", "id", "idn"):
            return None, "lokasi di luar indonesia"
        if location.country and location.country != "Indonesia":
            return None, "lokasi di luar indonesia"
    description = clean_html(raw.get("job_description_raw"))
    qualifications = clean_html(raw.get("qualifications_raw"))
    salary = parse_job_salary(raw.get("salary_min_raw"), raw.get("salary_max_raw"),
                              raw.get("salary_period_raw"), raw.get("currency_raw"))
    years = parse_years(raw.get("years_of_experience_raw"))
    if years is None:
        years = parse_years(qualifications) if qualifications else None
    posted = parse_date(raw.get("posted_date_raw"))
    expired = parse_date(raw.get("expired_date_raw"))
    is_expired = False
    if expired and expired < today:
        is_expired = True
    elif posted and (today - posted) > timedelta(days=max_age_days) and not expired:
        is_expired = True
    text_hint = " ".join(x for x in (title, description or "", qualifications or "") if x)
    record = {
        "job_id": raw.get("job_id") or f"{raw['source']}-{abs(hash(url))}",
        "job_title": title,
        "company_name": normalize_whitespace(clean_html(raw.get("company_name")) or "") or None,
        "company_industry": normalize_whitespace(raw.get("company_industry") or "") or None,
        "category": infer_category(title, raw.get("category_raw"), description),
        "province": province,
        "city": city,
        "country": REMOTE_GLOBAL_COUNTRY if remote_global else "Indonesia",
        "job_type": normalize_job_type(raw.get("job_type_raw")) or normalize_job_type(title),
        "work_mode": normalize_work_mode(raw.get("work_mode_raw"), text_hint),
        "education_level": normalize_education(raw.get("education_level_raw")) or normalize_education(qualifications),
        "experience_level": normalize_experience(raw.get("experience_level_raw"), title, years),
        "years_of_experience": years,
        "required_skills": extract_job_skills(raw.get("required_skills_raw"), title, description, qualifications),
        "salary_min": salary.minimum_salary,
        "salary_max": salary.maximum_salary,
        "salary_period": salary.salary_period,
        "currency": salary.currency,
        "job_description": description,
        "qualifications": qualifications,
        "benefits": normalize_whitespace(clean_html(raw.get("benefits_raw")) or "") or None,
        "posted_date": posted.isoformat() if posted else None,
        "expired_date": expired.isoformat() if expired else None,
        "is_expired": is_expired,
        "source": raw["source"],
        "job_url": url,
        "search_keyword": raw.get("search_keyword"),
        "scraped_at": raw.get("scraped_at") or iso_now(),
    }
    record["fingerprint"] = make_fingerprint(record["job_title"], record["company_name"], record["city"])
    return record, None


def clean_records(raw_records: Iterable[dict[str, Any]], max_age_days: int | None = None,
                  *, on_skip: Callable[[int, str], None] | None = None) -> tuple[list[dict[str, Any]], QualityReport]:
    """Membersihkan kumpulan record mentah dan menyusun laporan kualitas data."""
    t0 = time.perf_counter()
    cfg = load_settings()["scraper"]
    max_age = int(cfg.get("max_posting_age_days", 180) if max_age_days is None else max_age_days)
    report = QualityReport(generated_at=iso_now())
    cleaned: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_fp: set[str] = set()
    for raw in raw_records:
        report.raw_count += 1
        try:
            record, reason = clean_record(raw, max_age_days=max_age)
        except Exception as exc:  # satu record rusak tidak menghentikan proses
            record, reason = None, f"error: {exc.__class__.__name__}"
            logger.warning("Gagal membersihkan record: %s", exc)
        if record is None:
            report.invalid_count += 1
            if on_skip:
                on_skip(report.raw_count - 1, reason or "tidak diketahui")
            report.invalid_reasons[reason or "tidak diketahui"] = report.invalid_reasons.get(reason or "tidak diketahui", 0) + 1
            if reason == "lokasi di luar indonesia":
                report.non_indonesia_count += 1
            continue
        report.valid_count += 1
        if record["job_url"] in seen_urls or record["fingerprint"] in seen_fp:
            report.duplicate_count += 1
            if on_skip:
                on_skip(report.raw_count - 1, "Duplikat URL atau fingerprint dalam file.")
            continue
        seen_urls.add(record["job_url"])
        seen_fp.add(record["fingerprint"])
        if record["is_expired"]:
            report.expired_count += 1
        cleaned.append(record)
    report.cleaned_count = len(cleaned)
    if cleaned:
        for f in COMPLETENESS_FIELDS:
            filled = sum(1 for r in cleaned if r.get(f) not in (None, "", [], 0.0) or (f == "salary_min" and r.get("salary_max")))
            report.completeness_pct[f] = round(100.0 * filled / len(cleaned), 1)
    report.processing_time_ms = int((time.perf_counter() - t0) * 1000)
    logger.info("Cleaning: raw=%d valid=%d dup=%d invalid=%d cleaned=%d (%d ms)", report.raw_count,
                report.valid_count, report.duplicate_count, report.invalid_count, report.cleaned_count,
                report.processing_time_ms)
    return cleaned, report
