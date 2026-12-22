"""Prapemrosesan teks perintah: case folding, normalisasi, tokenisasi, stopword removal.

Istilah teknis (C++, C#, .NET, CI/CD, Node.js, UI/UX) dilindungi dengan placeholder agar tidak rusak
oleh pembersihan tanda baca.
"""
from __future__ import annotations

import re

from src.nlp.dictionaries import PROTECTED_TERMS, STOPWORDS_ID
from src.utils.text import normalize_whitespace, strip_accents

_PLACEHOLDER = "__term{idx}__"
_SLANG = {
    "gak": "tidak", "ga": "tidak", "nggak": "tidak", "engga": "tidak", "yg": "yang", "dgn": "dengan",
    "utk": "untuk", "dr": "dari", "krn": "karena", "sm": "sama", "bgt": "banget", "aja": "saja",
    "lg": "lagi", "tp": "tapi", "blm": "belum", "udh": "sudah", "jg": "juga", "min.": "minimal", "mnt": "menit",
    "pekerjaaan": "pekerjaan", "lowker": "loker", "lokers": "loker",
}


def protect_terms(text: str) -> tuple[str, dict[str, str]]:
    """Mengganti istilah terlindungi dengan placeholder; mengembalikan teks dan peta pemulihan."""
    mapping: dict[str, str] = {}
    lowered = text.lower()
    for idx, term in enumerate(sorted(PROTECTED_TERMS, key=len, reverse=True)):
        if term in lowered:
            key = _PLACEHOLDER.format(idx=idx)
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            text = pattern.sub(key, text)
            mapping[key] = term
            lowered = text.lower()
    return text, mapping


def restore_terms(text: str, mapping: dict[str, str]) -> str:
    for key, term in mapping.items():
        text = text.replace(key, term)
    return text


def case_folding(text: str) -> str:
    return text.lower()


def normalize_text(text: str) -> str:
    """Case folding + normalisasi karakter, singkatan percakapan, dan spasi. Istilah teknis dipertahankan."""
    if not text:
        return ""
    text = strip_accents(str(text))
    text = text.replace("–", "-").replace("—", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    text, mapping = protect_terms(text)
    text = case_folding(text)
    # pisahkan angka yang ditempel satuan: 5jt -> 5 jt, 8juta -> 8 juta, 10k -> 10 k
    text = re.sub(r"(\d)(jt|juta|ribu|rb|k|m)\b", r"\1 \2", text)
    text = re.sub(r"rp\s*\.?\s*(\d)", r"rp \1", text)
    # tanda baca kecuali yang bermakna (angka desimal/pemisah ribuan, tanda hubung antar kata, / dalam placeholder)
    text = re.sub(r"[^\w\s\-.,/+#%]", " ", text)
    text = re.sub(r"(?<!\d)[.,](?!\d)", " ", text)  # titik/koma yang bukan bagian angka
    tokens = [_SLANG.get(tok, tok) for tok in text.split()]
    text = " ".join(tokens)
    text = restore_terms(text, mapping)
    return normalize_whitespace(text)


def tokenize(text: str) -> list[str]:
    """Tokenisasi sederhana berbasis spasi setelah normalisasi; istilah teknis tetap satu token."""
    text = normalize_text(text)
    return [tok for tok in text.split() if tok]


def remove_stopwords(tokens: list[str]) -> list[str]:
    return [tok for tok in tokens if tok not in STOPWORDS_ID]


def content_tokens(text: str) -> list[str]:
    """Token bermakna (tanpa stopword) untuk pembentukan kata kunci pencarian."""
    return remove_stopwords(tokenize(text))
