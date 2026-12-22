"""Normalisasi nominal gaji Rupiah dari ucapan maupun teks lowongan.

Contoh yang didukung:
    "lima juta" -> 5_000_000            "5 jt" / "5jt" / "5 juta" -> 5_000_000
    "Rp5.000.000" -> 5_000_000          "5-8 juta" / "5 sampai 8 juta" -> (5_000_000, 8_000_000)
    "dua belas juta" -> 12_000_000      "satu setengah juta" -> 1_500_000
    "10K USD" -> currency USD (tidak dikonversi ke Rupiah)
    "gaji UMR/UMK" -> salary_basis = "umr" tanpa nominal tetap
Periode gaji (bulan/tahun/hari/jam) dibedakan; bila tidak disebut, diasumsikan bulanan dan ditandai.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from src.nlp.dictionaries import NUMBER_MULTIPLIERS, NUMBER_WORDS, SALARY_PERIOD_SYNONYMS

_WORD_TOKEN = set(NUMBER_WORDS) | set(NUMBER_MULTIPLIERS) | {"se"}
_RANGE_SEP = r"(?:-|–|sampai|hingga|s/d|sd|dan|to)"
_CURRENCY_WORDS = {"usd": "USD", "dollar": "USD", "dolar": "USD", "us\\$": "USD", "\\$": "USD", "sgd": "SGD",
                   "eur": "EUR", "euro": "EUR", "myr": "MYR", "ringgit": "MYR", "rp": "IDR", "rupiah": "IDR", "idr": "IDR"}


@dataclass
class SalaryInfo:
    minimum_salary: float | None = None
    maximum_salary: float | None = None
    salary_period: str | None = None       # month / year / day / hour
    currency: str | None = None
    salary_basis: str | None = None        # "umr" bila pengguna menyebut UMR/UMK/UMP
    period_assumed: bool = False           # True bila periode tidak disebut dan diasumsikan bulanan
    raw_text: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def has_value(self) -> bool:
        return self.minimum_salary is not None or self.maximum_salary is not None or self.salary_basis is not None


def words_to_number(words: list[str]) -> float | None:
    """Mengubah deret kata bilangan Indonesia menjadi angka. Contoh: ['dua','belas','juta'] -> 12e6."""
    total = 0.0
    current = 0.0
    has_value = False
    i = 0
    while i < len(words):
        w = words[i]
        if w in NUMBER_WORDS:
            val = NUMBER_WORDS[w]
            if w == "setengah":
                # "satu setengah juta" -> 1.5 juta ; "setengah juta" -> 0.5 juta
                current += 0.5
            elif w == "sejuta":          # se + juta = 1 juta (ditambah nilai sebelumnya, mis. "dua ratus ribu sejuta" jarang)
                total += (current if current else 1) * 1_000_000
                current = 0
            elif w == "seribu":
                total += (current if current else 1) * 1_000
                current = 0
            elif w == "seratus":
                current += 100
            else:
                current += val
            has_value = True
        elif w in NUMBER_MULTIPLIERS:
            mult = NUMBER_MULTIPLIERS[w]
            if w == "belas":
                current += 10
            elif mult >= 1000:
                total += (current if current else 1) * mult
                current = 0
            else:
                current = (current if current else 1) * mult
            has_value = True
        elif re.fullmatch(r"\d+(?:[.,]\d+)?", w):
            current += _to_float(w)
            has_value = True
        else:
            break
        i += 1
    if not has_value:
        return None
    return total + current


def _to_float(token: str) -> float:
    token = token.strip()
    # 5.000.000 atau 5,000,000 -> pemisah ribuan ; 5,5 atau 5.5 -> desimal
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", token):
        return float(re.sub(r"[.,]", "", token))
    return float(token.replace(",", "."))


def _amount_pattern() -> str:
    # angka (dengan pemisah) opsional diikuti satuan, atau kata bilangan
    return r"(?:\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(?:jt|juta|ribu|rb|k|m)?|(?:(?:se|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh|sebelas|belas|puluh|ratus|setengah|ribu|juta|sejuta)\s*)+"


def _parse_amount(text: str) -> float | None:
    text = text.strip().lower()
    if not text:
        return None
    m = re.fullmatch(r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(jt|juta|ribu|rb|k|m)?", text)
    if m:
        value = _to_float(m.group(1))
        unit = m.group(2)
        if unit:
            value *= NUMBER_MULTIPLIERS[unit]
        return value
    words = text.split()
    return words_to_number(words)


def _detect_period(text: str) -> str | None:
    for phrase, period in sorted(SALARY_PERIOD_SYNONYMS.items(), key=lambda kv: -len(kv[0])):
        if phrase in text:
            return period
    return None


def _detect_currency(text: str) -> str | None:
    for pattern, cur in _CURRENCY_WORDS.items():
        if re.search(rf"(?<![a-z]){pattern}(?![a-z])", text):
            return cur
    return None


def parse_salary(text: str) -> SalaryInfo:
    """Mengekstrak preferensi gaji dari perintah pengguna (teks sudah dinormalisasi huruf kecil)."""
    info = SalaryInfo()
    if not text:
        return info
    t = text.lower()
    if re.search(r"\b(umr|umk|ump|upah minimum)\b", t):
        info.salary_basis = "umr"
        info.currency = "IDR"
        info.raw_text = re.search(r"\b(umr|umk|ump|upah minimum)\b", t).group(0)
    currency = _detect_currency(t)
    period = _detect_period(t)
    amount = _amount_pattern()
    # rentang: "5-8 juta", "5 sampai 8 juta", "antara 5 juta dan 8 juta"
    range_re = re.compile(rf"(?:gaji|salary|rp|idr|antara|kisaran|range|sekitar)?\s*({amount})\s*{_RANGE_SEP}\s*({amount})")
    m = range_re.search(t)
    if m and _is_salary_context(t, m):
        lo_txt, hi_txt = m.group(1), m.group(2)
        hi = _parse_amount(hi_txt)
        lo = _parse_amount(lo_txt)
        # "5-8 juta": satuan hanya pada angka terakhir -> terapkan ke angka pertama
        if lo is not None and hi is not None and lo < 1000 <= hi:
            unit_match = re.search(r"(jt|juta|ribu|rb|k|m)\b", hi_txt)
            if unit_match:
                lo *= NUMBER_MULTIPLIERS[unit_match.group(1)]
        if lo is not None and hi is not None and lo >= 1000 and hi >= 1000:
            info.minimum_salary, info.maximum_salary = min(lo, hi), max(lo, hi)
            info.raw_text = m.group(0).strip()
    if info.minimum_salary is None and info.maximum_salary is None:
        # gaji minimal / maksimal / sekitar
        single_re = re.compile(
            rf"(?P<kind>(?:(?:minimal|minimum|min|paling sedikit|setidaknya|di atas|diatas|lebih dari|>|maksimal|maksimum|max|paling banyak|di bawah|dibawah|kurang dari|<|sekitar|kisaran|sebesar|gaji|salary|penghasilan|upah|rp|idr|usd|\$)\s*)+)(?P<amt>{amount})"
        )
        for m in single_re.finditer(t):
            value = _parse_amount(m.group("amt"))
            if value is None or value < 1000:
                # "gaji 5" tanpa satuan tidak dianggap nominal
                continue
            kind = m.group("kind") or ""
            info.raw_text = m.group(0).strip()
            if re.search(r"maks|max|paling banyak|di bawah|dibawah|kurang dari|<", kind):
                info.maximum_salary = value
            elif re.search(r"minimal|minimum|min|paling sedikit|setidaknya|di atas|diatas|lebih dari|>", kind):
                info.minimum_salary = value
            else:
                info.minimum_salary = value  # "gaji 5 juta" dibaca sebagai target minimum
            break
    if info.has_value and info.salary_basis is None or (info.minimum_salary is not None or info.maximum_salary is not None):
        info.currency = currency or info.currency or "IDR"
        if info.minimum_salary is not None or info.maximum_salary is not None:
            if period:
                info.salary_period = period
            else:
                info.salary_period = "month"
                info.period_assumed = True
    return info


def _is_salary_context(text: str, match: re.Match) -> bool:
    """Rentang angka hanya dianggap gaji bila ada konteks gaji atau satuan juta/ribu di sekitarnya."""
    window = text[max(0, match.start() - 25): match.end() + 12]
    return bool(re.search(r"gaji|salary|rp|idr|juta|jt|ribu|rb|penghasilan|upah|bayaran|usd|\$", window))


def parse_job_salary(min_raw, max_raw, period_raw, currency_raw) -> SalaryInfo:
    """Normalisasi gaji dari data lowongan (angka atau teks seperti '2 Juta - 5 Juta')."""
    info = SalaryInfo()
    lo = hi = None
    if isinstance(min_raw, str) and not re.fullmatch(r"[\d.,]+", min_raw.strip()):
        # Teks seperti "2 Juta - 5 Juta" atau "Negotiable": gunakan parser perintah
        parsed = parse_salary("gaji " + min_raw.lower())
        lo, hi = parsed.minimum_salary, parsed.maximum_salary
    if lo is None and hi is None:
        lo = _coerce_amount(min_raw)
        hi = _coerce_amount(max_raw)
    if lo is not None and hi is not None and lo > hi:
        lo, hi = hi, lo
    info.minimum_salary, info.maximum_salary = lo, hi
    if lo is None and hi is None:
        return info
    period = None
    if period_raw:
        p = str(period_raw).strip().lower()
        period = {"month": "month", "monthly": "month", "bulan": "month", "year": "year", "yearly": "year",
                  "annual": "year", "tahun": "year", "day": "day", "daily": "day", "hari": "day", "hour": "hour",
                  "hourly": "hour", "jam": "hour"}.get(p) or _detect_period(p)
    info.salary_period = period or "month"
    info.period_assumed = period is None
    cur = (str(currency_raw).strip().upper() if currency_raw else None)
    info.currency = cur if cur in {"IDR", "USD", "SGD", "EUR", "MYR", "AUD", "JPY"} else (cur or "IDR")
    return info


def _coerce_amount(value) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    try:
        return _to_float(str(value)) if re.fullmatch(r"[\d.,]+", str(value).strip()) else _parse_amount(str(value))
    except (ValueError, KeyError):
        return None


def to_monthly_idr(amount: float | None, period: str | None, currency: str | None) -> float | None:
    """Konversi ke nominal bulanan Rupiah untuk perbandingan. Mata uang non-IDR tidak dikonversi (None)."""
    if amount is None:
        return None
    if currency and currency != "IDR":
        return None
    if period == "year":
        return amount / 12
    if period == "day":
        return amount * 22  # asumsi 22 hari kerja; ditandai asumsi pada dokumentasi
    if period == "hour":
        return amount * 8 * 22
    return amount


def format_rupiah(amount: float | None) -> str:
    if amount is None:
        return "-"
    return "Rp" + f"{int(round(amount)):,}".replace(",", ".")
