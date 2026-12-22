"""Normalisasi lokasi Indonesia: kota/kabupaten, provinsi, singkatan (Jaksel, Tangsel, Jogja), dan wilayah agregat."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from src.nlp.indonesia_regions import (
    CITY_ALIASES,
    CITY_TO_PROVINCE,
    JAKARTA_CITIES,
    PROVINCE_ALIASES,
    PROVINCES,
    REGION_GROUPS,
    canonical_city,
    canonical_province,
    is_nationwide,
    province_of_city,
)
from src.utils.text import normalize_key

_NON_INDONESIA_HINTS = {
    "singapore", "singapura", "malaysia", "kuala lumpur", "australia", "sydney", "melbourne", "japan", "jepang",
    "tokyo", "korea", "seoul", "united states", "usa", "amerika", "new york", "california", "london", "uk",
    "united kingdom", "germany", "jerman", "netherlands", "belanda", "dubai", "uae", "qatar", "saudi", "india",
    "bangalore", "philippines", "filipina", "manila", "vietnam", "hanoi", "ho chi minh", "thailand", "bangkok",
    "hong kong", "china", "tiongkok", "taiwan", "canada", "france", "paris", "europe", "eropa", "worldwide",
}


def _alternation(keys) -> "re.Pattern[str]":
    """Satu regex alternasi (frasa terpanjang lebih dulu) agar pencocokan kamus tidak mengompilasi pola per kunci."""
    ordered = sorted(set(keys), key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(k) for k in ordered) + r")\b")


_ALIAS_RE = _alternation(k for k in CITY_ALIASES if k != "bali")
_CITY_RE = _alternation(CITY_TO_PROVINCE)
_PROVINCE_RE = _alternation(
    k for k in list(PROVINCE_ALIASES) + [normalize_key(p) for p in PROVINCES]
    if k not in ("jakarta", "yogyakarta", "jkt", "jogja")
)


@dataclass
class LocationInfo:
    city: str | None = None
    province: str | None = None
    cities: list[str] = field(default_factory=list)   # untuk wilayah agregat (Jabodetabek)
    region_group: str | None = None
    nationwide: bool = False
    raw_text: str | None = None
    country: str | None = None                        # "Indonesia" / nama negara lain / None

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def is_specified(self) -> bool:
        return bool(self.city or self.province or self.cities or self.nationwide)


def normalize_location_text(text: str | None) -> LocationInfo:
    """Mengubah teks lokasi apa pun (dari ucapan atau data lowongan) menjadi LocationInfo baku."""
    info = LocationInfo(raw_text=text)
    if not text:
        return info
    raw_parts = [p.strip() for p in re.split(r"[,/|]", str(text)) if p.strip()]
    parts = []
    for part in raw_parts:
        key = normalize_key(part)
        key = re.sub(r"\b(di|daerah|wilayah|area|sekitar|sekitaran|kota|kab|kabupaten|provinsi|kota administrasi)\b",
                     " ", key)
        key = re.sub(r"[.]", " ", key)
        key = re.sub(r"\s+", " ", key).strip()
        if key:
            parts.append((part, key))
    if not parts:
        return info
    whole_key = " ".join(k for _, k in parts)
    if is_nationwide(whole_key):
        info.nationwide = True
        info.country = "Indonesia"
        return info
    if whole_key in REGION_GROUPS:
        info.region_group = whole_key
        info.cities = list(REGION_GROUPS[whole_key])
        # Wilayah agregat (Jabodetabek) melintasi beberapa provinsi: provinsi dibiarkan None,
        # kecuali seluruh kotanya berada di satu provinsi yang sama.
        provinces = {province_of_city(c) for c in info.cities}
        info.province = provinces.pop() if len(provinces) == 1 else None
        info.country = "Indonesia"
        return info
    for _, key in parts:
        if key in _NON_INDONESIA_HINTS:
            info.country = key.title()
            return info
    # "South Jakarta, DKI Jakarta, Indonesia" / "Cirebon Regency, West Java (Jawa Barat)" -> coba setiap bagian
    for raw, key in parts:
        city = canonical_city(key) or canonical_city(raw)
        if city:
            info.city = city
            info.province = province_of_city(city) or CITY_TO_PROVINCE.get(normalize_key(city))
            break
    for raw, key in parts:
        prov = canonical_province(raw) or canonical_province(key)
        if prov:
            info.province = info.province or prov
            if info.city is None and prov == "DKI Jakarta":
                info.city = "Jakarta"
            break
    if info.city is None and info.province is None:
        # Bagian pertama dianggap kota tak dikenal; tetap disimpan agar tidak membatasi pada kota besar.
        candidate = parts[0][1]
        if candidate not in ("indonesia",) and len(candidate) > 2:
            info.city = candidate.title()
    if info.city or info.province or any(k == "indonesia" for _, k in parts):
        info.country = "Indonesia"
    return info


def extract_location_from_command(text: str) -> LocationInfo:
    """Mengekstrak lokasi dari perintah pengguna (teks huruf kecil hasil normalisasi)."""
    t = f" {text.lower()} "
    # 1) wilayah agregat & singkatan khusus
    for group in sorted(REGION_GROUPS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(group)}\b", t):
            return normalize_location_text(group)
    if re.search(r"\b(seluruh indonesia|di mana saja|dimana saja|mana saja|semua kota|seluruh wilayah|nasional)\b", t):
        return LocationInfo(nationwide=True, raw_text="seluruh indonesia", country="Indonesia")
    # 2) alias kota (jaksel, tangsel, jogja...), kota/kabupaten, provinsi: pola dikompilasi sekali (modul)
    candidates: list[tuple[int, str]] = []
    for pattern in (_ALIAS_RE, _CITY_RE, _PROVINCE_RE):
        for m in pattern.finditer(t):
            candidates.append((m.start(), m.group(1)))
    if not candidates:
        # 3) pola "di <kata>" untuk kota di luar kamus
        m = re.search(r"\b(?:di|daerah|wilayah|area|sekitar|kota|kabupaten)\s+([a-z]+(?:\s+[a-z]+)?)", t)
        if m:
            phrase = m.group(1).strip()
            stop = {"rumah", "kantor", "mana", "sini", "sana", "perusahaan", "bidang", "luar", "dalam", "tempat"}
            words = [w for w in phrase.split() if w not in stop]
            if words and words[0] not in ("remote", "hybrid", "onsite"):
                return normalize_location_text(" ".join(words[:2]))
        return LocationInfo()
    # Pilih kecocokan terpanjang yang muncul paling awal; gabungkan kota + provinsi jika keduanya ada.
    candidates.sort(key=lambda c: (c[0], -len(c[1])))
    best = candidates[0][1]
    # buang kandidat yang merupakan substring dari yang terpilih
    info = normalize_location_text(best)
    for _, other in candidates[1:]:
        if other in best:
            continue
        other_info = normalize_location_text(other)
        if info.province is None and other_info.province:
            info.province = other_info.province
    info.raw_text = best
    return info


def location_match_level(user: LocationInfo, job_city: str | None, job_province: str | None,
                         job_work_mode: str | None, user_work_mode: str | None,
                         job_country: str | None = None) -> str:
    """Tingkat kecocokan lokasi: same_city / jabodetabek_match / same_province / remote_match / remote_global /
    different / unknown. remote_global = lowongan remote internasional (dapat dikerjakan dari kota mana pun)."""
    if user_work_mode == "Remote" and job_work_mode == "Remote":
        return "remote_match"
    if job_country == "Remote Worldwide":
        return "remote_global"
    if user.nationwide:
        return "same_province" if (job_city or job_province) else "unknown"
    if not (job_city or job_province):
        return "unknown"
    jc = normalize_key(job_city) if job_city else ""
    jp = job_province
    if user.cities:  # wilayah agregat
        for c in user.cities:
            ck = normalize_key(c)
            if jc == ck or (ck == "jakarta" and job_city in JAKARTA_CITIES) or jc.startswith(ck):
                return "jabodetabek_match"
        if jp in {"DKI Jakarta", "Jawa Barat", "Banten"} and user.region_group and user.region_group.startswith("jabodetabek"):
            return "same_province"
        return "different"
    if user.city:
        uc = normalize_key(user.city)
        if jc == uc:
            return "same_city"
        if uc == "jakarta" and job_city in JAKARTA_CITIES:
            return "same_city"
        if jc == "jakarta" and user.city in JAKARTA_CITIES:
            return "same_province"
        if user.province and jp == user.province:
            return "same_province"
        return "different"
    if user.province:
        return "same_province" if jp == user.province else "different"
    return "unknown"
