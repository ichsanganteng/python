"""Ekstraksi entitas perintah pencarian kerja: posisi, lokasi, skill, pendidikan, pengalaman, jenis kerja, gaji.

Parameter yang tidak disebutkan pengguna bernilai None (tidak menebak preferensi).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from src.nlp.dictionaries import (
    EDUCATION_SYNONYMS,
    EXPERIENCE_SYNONYMS,
    JOB_TITLE_SYNONYMS,
    JOB_TYPE_SYNONYMS,
    NUMBER_WORDS,
    SKILL_SYNONYMS,
    STOPWORDS_ID,
    WORK_MODE_SYNONYMS,
)
from src.nlp.location_normalizer import LocationInfo, extract_location_from_command
from src.nlp.preprocessing import content_tokens
from src.nlp.salary_parser import SalaryInfo, parse_salary

_TITLE_STOP = r"(?:\s+(?:di|untuk|dengan|yang|dgn|gaji|remote|wfh|wfo|hybrid|full|part|freelance|magang|kontrak|minimal|pengalaman|lulusan|fresh|skill|dan|,|$))"


@dataclass
class ExtractedEntities:
    job_title: str | None = None
    job_title_raw: str | None = None
    job_category: str | None = None
    province: str | None = None
    city: str | None = None
    location: LocationInfo = field(default_factory=LocationInfo)
    skills: list[str] = field(default_factory=list)
    education_level: str | None = None
    experience_level: str | None = None
    years_of_experience: float | None = None
    employment_type: str | None = None
    work_mode: str | None = None
    salary: SalaryInfo = field(default_factory=SalaryInfo)
    search_keywords: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["minimum_salary"] = self.salary.minimum_salary
        data["maximum_salary"] = self.salary.maximum_salary
        data["salary_period"] = self.salary.salary_period
        data["currency"] = self.salary.currency
        data["salary_basis"] = self.salary.salary_basis
        return data


_COMPILED_VOCAB: dict[int, list[tuple[str, "re.Pattern[str]"]]] = {}


def _compiled_phrases(vocab: dict[str, Any]) -> list[tuple[str, "re.Pattern[str]"]]:
    """Pola regex per frasa kamus dikompilasi sekali per kamus (cache berdasarkan identitas objek kamus).

    Sebelumnya pola dibuat ulang di setiap panggilan sehingga cache bawaan modul `re` (512 pola) meluap dan
    ~95% waktu NLP habis untuk kompilasi ulang (profil 17 Des 2026: 53 ms/perintah).
    """
    key = id(vocab)
    compiled = _COMPILED_VOCAB.get(key)
    if compiled is None or len(compiled) != len(vocab):
        compiled = [(phrase, re.compile(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])"))
                    for phrase in sorted(vocab, key=len, reverse=True)]
        _COMPILED_VOCAB[key] = compiled
    return compiled


def _find_phrases(text: str, vocab: dict[str, Any]) -> list[tuple[int, int, str]]:
    """Mencari frasa kamus pada teks; frasa terpanjang menang, tidak tumpang tindih."""
    t = f" {text} "
    hits: list[tuple[int, int, str]] = []
    for phrase, pattern in _compiled_phrases(vocab):
        for m in pattern.finditer(t):
            s, e = m.start(), m.end()
            if any(not (e <= hs or s >= he) for hs, he, _ in hits):
                continue
            hits.append((s, e, phrase))
    return sorted(hits)


_FALLBACK_BLOCKLIST = {"di", "untuk", "dengan", "yang", "gaji", "remote", "wfh", "wfo", "hybrid", "full", "part",
                       "freelance", "magang", "kontrak", "minimal", "maksimal", "pengalaman", "lulusan", "fresh",
                       "skill", "dan", "baru", "apa", "saja", "lagi", "dong", "ya", "paruh", "penuh", "waktu",
                       "tetap", "sementara", "online", "terdekat", "terbaru", "hari", "ini"}


def extract_job_title(text: str, location_phrase: str | None = None) -> tuple[str | None, str | None, str | None]:
    """Mengembalikan (judul kanonik, frasa kamus/mentah, kategori) atau (None, None, None)."""
    hits = _find_phrases(text, JOB_TITLE_SYNONYMS)
    if hits:
        # prioritas: frasa terpanjang; jika sama, yang muncul paling awal
        best = sorted(hits, key=lambda h: (-(h[1] - h[0]), h[0]))[0]
        phrase = best[2]
        title, category = JOB_TITLE_SYNONYMS[phrase]
        return title, phrase, category
    # Fallback pola: "sebagai X", "posisi X", "lowongan X di", "pekerjaan X"
    for pat in (r"\b(?:sebagai|posisi|jabatan|menjadi|jadi)\s+([a-z0-9+#./ ]{3,40}?)" + _TITLE_STOP,
                r"\b(?:lowongan|loker|pekerjaan|kerja|kerjaan)\s+(?:kerja\s+)?(?:untuk\s+)?([a-z0-9+#./ ]{3,40}?)" + _TITLE_STOP):
        m = re.search(pat, text + " ")
        if m:
            phrase = m.group(1).strip()
            words = [w for w in phrase.split() if w not in STOPWORDS_ID]
            if not words or words[0] in _FALLBACK_BLOCKLIST:
                continue
            if location_phrase and (phrase in location_phrase or location_phrase in phrase):
                continue
            if any(w in NUMBER_WORDS or w in ("juta", "jt", "ribu", "belas", "puluh") for w in words):
                continue
            if words and not all(w in SKILL_SYNONYMS for w in words) and len(" ".join(words)) >= 3:
                return " ".join(words).title(), phrase, None
    return None, None, None


def title_qualifier(text: str, phrase: str | None) -> str | None:
    """Kualifikasi yang mendahului judul (senior/junior/lead/kepala/asisten) untuk judul mentah."""
    if not phrase:
        return None
    m = re.search(rf"\b((?:senior|junior|lead|head of|kepala|asisten)\s+){re.escape(phrase)}", text)
    return m.group(0) if m else phrase


def extract_skills(text: str, exclude_phrases: list[str] | None = None) -> list[str]:
    exclude = set(exclude_phrases or [])
    found: list[str] = []
    for _, _, phrase in _find_phrases(text, SKILL_SYNONYMS):
        if phrase in exclude:
            continue
        canonical = SKILL_SYNONYMS[phrase]
        if canonical not in found:
            found.append(canonical)
    return found


def _lookup(text: str, vocab: dict[str, str]) -> str | None:
    hits = _find_phrases(text, vocab)
    if not hits:
        return None
    best = sorted(hits, key=lambda h: (-(h[1] - h[0]), h[0]))[0]
    return vocab[best[2]]


def extract_years_of_experience(text: str) -> float | None:
    m = re.search(r"(?:pengalaman|experience|berpengalaman)\D{0,25}?(\d+(?:[.,]\d+)?|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh)\s*(?:\+|plus)?\s*(tahun|thn|th|years?|yrs?)",
                  text)
    if not m:
        m = re.search(r"(\d+(?:[.,]\d+)?|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh)\s*(?:\+|plus)?\s*(tahun|thn|th|years?|yrs?)\s*(?:pengalaman|experience|di bidang|bekerja)", text)
    if not m:
        return None
    raw = m.group(1).replace(",", ".")
    if raw in NUMBER_WORDS:
        return float(NUMBER_WORDS[raw])
    try:
        return float(raw)
    except ValueError:
        return None


def build_search_keywords(entities: "ExtractedEntities", text: str) -> list[str]:
    keywords: list[str] = []
    if entities.job_title:
        keywords.append(entities.job_title)
        # Frasa asli pengguna (mis. "admin") ikut dikirim ke scraper agar pencarian sumber tidak terpaku pada nama kanonik.
        raw = (entities.job_title_raw or "").strip()
        if raw and raw.lower() != entities.job_title.lower():
            keywords.append(raw)
    for skill in entities.skills[:3]:
        if skill.lower() not in (entities.job_title or "").lower():
            keywords.append(skill)
    if not keywords:
        skip = set(NUMBER_WORDS) | {"juta", "jt", "ribu", "rb", "belas", "puluh", "ratus", "rupiah", "rp"}
        loc_words = set((entities.location.raw_text or "").split())
        tokens = [t for t in content_tokens(text)
                  if not t.isdigit() and len(t) > 2 and t not in skip and t not in loc_words]
        keywords.extend(tokens[:3])
    # unik dengan urutan tetap
    seen = set()
    return [k for k in keywords if not (k.lower() in seen or seen.add(k.lower()))]


def extract_entities(normalized_text: str) -> ExtractedEntities:
    """Pipeline ekstraksi entitas dari teks perintah yang sudah dinormalisasi."""
    ent = ExtractedEntities()
    text = normalized_text
    ent.location = extract_location_from_command(text)
    ent.city = ent.location.city if not ent.location.cities else None
    ent.province = ent.location.province
    title, phrase, category = extract_job_title(text, ent.location.raw_text)
    ent.job_title, ent.job_category = title, category
    ent.job_title_raw = title_qualifier(text, phrase)
    # Teks tanpa frasa judul: skill/level yang menjadi bagian judul ("Laravel Developer", "Project Manager")
    # tidak dihitung lagi sebagai entitas terpisah.
    text_wo_title = re.sub(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", " ", text) if phrase else text
    ent.skills = extract_skills(text_wo_title)
    if ent.job_title and ent.job_title in ent.skills:
        ent.skills.remove(ent.job_title)
    ent.education_level = _lookup(text, EDUCATION_SYNONYMS)
    if ent.education_level in ("D1", "D2"):
        ent.education_level = "D3"
    ent.experience_level = _lookup(text_wo_title, EXPERIENCE_SYNONYMS)
    ent.years_of_experience = extract_years_of_experience(text)
    ent.employment_type = _lookup(text, JOB_TYPE_SYNONYMS)
    if ent.experience_level == "Internship":
        # magang/intern menyatakan jenis pekerjaan, bukan tingkat pengalaman (tidak menebak)
        ent.employment_type = ent.employment_type or "Internship"
        ent.experience_level = None
    if ent.years_of_experience is not None and ent.experience_level is None:
        y = ent.years_of_experience
        ent.experience_level = "Fresh graduate" if y == 0 else "Junior" if y <= 2 else "Mid level" if y <= 5 else "Senior"
    ent.work_mode = _lookup(text, WORK_MODE_SYNONYMS)
    # "harian" bisa berarti gaji per hari, bukan jenis kerja temporer
    if ent.employment_type == "Temporary" and re.search(r"gaji[^.]{0,20}harian|per hari", text):
        ent.employment_type = None
    ent.salary = parse_salary(text)
    ent.search_keywords = build_search_keywords(ent, text)
    ent.missing_fields = [name for name, val in (
        ("job_title", ent.job_title), ("location", ent.location.is_specified or None), ("skills", ent.skills or None),
        ("education_level", ent.education_level), ("experience_level", ent.experience_level),
        ("employment_type", ent.employment_type), ("work_mode", ent.work_mode),
        ("salary", ent.salary.has_value or None)) if not val]
    return ent
