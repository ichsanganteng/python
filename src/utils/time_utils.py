"""Utilitas waktu: penyimpanan dalam UTC ISO-8601, tampilan dalam zona Asia/Jakarta (WIB)."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    JAKARTA_TZ = ZoneInfo("Asia/Jakarta")
except Exception:  # tzdata tidak tersedia: gunakan offset tetap UTC+7
    JAKARTA_TZ = timezone(timedelta(hours=7), name="WIB")

_ID_MONTHS = {
    "januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "agu": 8, "agt": 8,
    "sep": 9, "okt": 10, "nov": 11, "des": 12,
    "january": 1, "february": 2, "march": 3, "may": 5, "june": 6, "july": 7,
    "august": 8, "october": 10, "december": 12, "aug": 8, "oct": 10, "dec": 12,
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    """Timestamp UTC ISO-8601 untuk penyimpanan yang konsisten."""
    return utc_now().replace(microsecond=0).isoformat()


def to_jakarta(value: str | datetime | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(JAKARTA_TZ)


def format_wib(value: str | datetime | None, with_time: bool = True) -> str:
    """Format tampilan DD/MM/YYYY HH:MM WIB."""
    dt = to_jakarta(value)
    if dt is None:
        return "-"
    return dt.strftime("%d/%m/%Y %H:%M WIB") if with_time else dt.strftime("%d/%m/%Y")


def format_date_id(value: str | date | None) -> str:
    """Format tanggal DD/MM/YYYY dari ISO date; '-' jika tidak ada."""
    if not value:
        return "-"
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    parsed = parse_date(value)
    return parsed.strftime("%d/%m/%Y") if parsed else "-"


def parse_date(text: str | None) -> date | None:
    """Mengubah berbagai format tanggal (ISO, DD/MM/YYYY, '21 September 2023') ke objek date."""
    if not text:
        return None
    text = str(text).strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", text)
    if m:
        d, mth, y = map(int, m.groups())
        try:
            return date(y, mth, d)
        except ValueError:
            return None
    m = re.match(r"^(\d{4})[/-](\d{1,2})[/-](\d{1,2})", text)
    if m:
        y, mth, d = map(int, m.groups())
        try:
            return date(y, mth, d)
        except ValueError:
            return None
    m = re.match(r"^(?:\w+,\s*)?(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", text)
    if m:
        d, mon, y = m.groups()
        mth = _ID_MONTHS.get(mon.lower())
        if mth:
            try:
                return date(int(y), mth, int(d))
            except ValueError:
                return None
    m = re.match(r"^([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})$", text)  # September 21, 2023
    if m:
        mon, d, y = m.groups()
        mth = _ID_MONTHS.get(mon.lower())
        if mth:
            try:
                return date(int(y), mth, int(d))
            except ValueError:
                return None
    return None
