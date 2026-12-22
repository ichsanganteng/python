"""Utilitas pemrosesan teks umum: pembersihan HTML, normalisasi spasi, fingerprint deduplikasi."""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata

from bs4 import BeautifulSoup

_WS_RE = re.compile(r"\s+")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def clean_html(text: str | None) -> str | None:
    """Menghapus tag HTML dan komentar, mengubah list menjadi baris, lalu merapikan spasi."""
    if text is None:
        return None
    if not isinstance(text, str):
        text = str(text)
    text = _HTML_COMMENT_RE.sub(" ", text)
    if "<" in text and ">" in text:
        soup = BeautifulSoup(text, "lxml")
        for li in soup.find_all("li"):
            li.insert_before("\n- ")
        for br in soup.find_all(["br", "p", "div", "h1", "h2", "h3", "h4", "ul", "ol"]):
            br.insert_after("\n")
        text = soup.get_text(" ")
    text = html.unescape(text)
    lines = [normalize_whitespace(line) for line in text.split("\n")]
    text = "\n".join(line for line in lines if line)
    return text or None


def normalize_whitespace(text: str | None) -> str:
    if not text:
        return ""
    return _WS_RE.sub(" ", str(text)).strip()


def strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )


def normalize_key(text: str | None) -> str:
    """Bentuk kunci perbandingan: huruf kecil, tanpa aksen, hanya alfanumerik dan spasi."""
    if not text:
        return ""
    text = strip_accents(str(text)).lower()
    text = re.sub(r"[^a-z0-9+#.\s]", " ", text)
    return normalize_whitespace(text)


def slugify(text: str) -> str:
    key = normalize_key(text)
    return re.sub(r"[^a-z0-9]+", "-", key).strip("-")


def make_fingerprint(title: str | None, company: str | None, city: str | None) -> str:
    """Hash stabil untuk deduplikasi lowongan lintas sumber (judul + perusahaan + kota)."""
    base = "|".join(normalize_key(part) for part in (title, company, city))
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def truncate(text: str | None, limit: int = 200) -> str:
    if not text:
        return ""
    text = normalize_whitespace(text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
