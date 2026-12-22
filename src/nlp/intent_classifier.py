"""Klasifikasi intent berbasis aturan dan skor kata kunci.

Intent yang didukung:
- search_job   : pengguna ingin mencari lowongan (intent utama aplikasi)
- greeting     : sapaan tanpa permintaan
- help         : meminta bantuan / cara pakai
- unknown      : tidak dapat ditentukan (perintah tidak lengkap atau di luar domain)
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from src.nlp.dictionaries import JOB_TITLE_SYNONYMS

SEARCH_VERBS = [
    "cari", "carikan", "mencari", "temukan", "tunjukkan", "tampilkan", "berikan", "rekomendasikan",
    "rekomendasi", "lihat", "butuh", "ingin", "mau", "looking for", "find", "search", "show", "recommend",
    "ada", "adakah", "info", "butuh kerja", "nyari", "pengen",
]
JOB_NOUNS = ["lowongan", "loker", "pekerjaan", "kerja", "kerjaan", "posisi", "karier", "karir", "job", "jobs",
             "vacancy", "vacancies", "magang", "internship", "freelance"]
GREETINGS = ["halo", "hai", "hello", "hi", "selamat pagi", "selamat siang", "selamat sore", "selamat malam",
             "assalamualaikum", "permisi", "tes", "test"]
HELP_WORDS = ["bantuan", "help", "cara pakai", "cara menggunakan", "bagaimana cara", "gimana cara", "tolong jelaskan",
              "apa yang bisa", "fitur apa"]


@dataclass
class IntentResult:
    intent: str
    confidence: float
    matched_signals: list[str]


def classify_intent(normalized_text: str) -> IntentResult:
    """Menentukan intent dari teks yang sudah dinormalisasi (huruf kecil)."""
    t = f" {normalized_text.strip()} "
    if not normalized_text.strip():
        return IntentResult("unknown", 0.0, [])
    signals: list[str] = []
    score_search = 0.0
    for verb in SEARCH_VERBS:
        if re.search(rf"\b{re.escape(verb)}\b", t):
            score_search += 1.0
            signals.append(f"verb:{verb}")
            break
    for noun in JOB_NOUNS:
        if re.search(rf"\b{re.escape(noun)}\b", t):
            score_search += 1.0
            signals.append(f"noun:{noun}")
            break
    for title in sorted(JOB_TITLE_SYNONYMS, key=len, reverse=True):
        if re.search(rf"(?<![a-z0-9]){re.escape(title)}(?![a-z0-9])", t):
            score_search += 1.0
            signals.append(f"title:{title}")
            break
    if re.search(r"\b(gaji|salary|remote|wfh|wfo|hybrid|fresh graduate|lulusan|pengalaman|skill)\b", t):
        score_search += 0.5
        signals.append("job_context")

    greeting_hit = any(re.search(rf"\b{re.escape(g)}\b", t) for g in GREETINGS)
    help_hit = any(h in t for h in HELP_WORDS)
    word_count = len(normalized_text.split())

    if score_search >= 2.0:
        return IntentResult("search_job", min(1.0, 0.6 + 0.15 * score_search), signals)
    if help_hit and score_search < 2.0:
        return IntentResult("help", 0.8, ["help"])
    if greeting_hit and score_search == 0 and word_count <= 4:
        return IntentResult("greeting", 0.9, ["greeting"])
    if score_search >= 1.0:
        # hanya satu sinyal: perintah tidak lengkap tetapi masih mengarah ke pencarian kerja
        return IntentResult("search_job", 0.5, signals + ["incomplete"])
    return IntentResult("unknown", 0.3 if word_count else 0.0, signals)
