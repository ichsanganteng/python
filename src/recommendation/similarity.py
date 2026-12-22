"""Kesamaan teks antara preferensi pengguna dan lowongan menggunakan TF-IDF + Cosine Similarity (scikit-learn)."""
from __future__ import annotations

import re
from collections import OrderedDict
from typing import Any, Sequence

import numpy as np

from src.nlp.dictionaries import STOPWORDS_ID
from src.utils.text import normalize_key

# scikit-learn (±2,5 s impor) dimuat saat pertama kali dibutuhkan, bukan saat modul diimpor, agar halaman
# Streamlit yang tidak melakukan ranking tetap cepat terbuka.

_TOKEN_PATTERN = r"(?u)\b[\w+#.]+\b"
GENERIC_TITLE_TOKENS = {"staff", "officer", "specialist", "senior", "junior", "sr", "jr", "lead", "intern",
                        "karyawan", "pegawai", "tenaga"}


def _prep(text: str | None) -> str:
    """Normalisasi ringan untuk TF-IDF: huruf kecil, tanpa aksen, istilah teknis utuh."""
    if not text:
        return ""
    t = normalize_key(text)
    return " ".join(w for w in t.split() if w not in STOPWORDS_ID)


def job_document(job: dict[str, Any], title_weight: int = 3) -> str:
    """Membentuk dokumen teks lowongan; judul diulang agar berbobot lebih tinggi."""
    title = _prep(job.get("job_title"))
    parts = [title] * title_weight
    skills = job.get("required_skills") or []
    if isinstance(skills, list):
        parts.append(_prep(" ".join(str(s) for s in skills)))
    parts.append(_prep(job.get("qualifications")))
    desc = _prep(job.get("job_description"))
    parts.append(desc[:3000])
    return " ".join(p for p in parts if p)


def title_document(job: dict[str, Any]) -> str:
    return _prep(job.get("job_title"))


class TfidfSimilarity:
    """Menghitung cosine similarity query terhadap kumpulan lowongan (dokumen penuh dan judul saja)."""

    def __init__(self, jobs: Sequence[dict[str, Any]]) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.jobs = list(jobs)
        docs = [job_document(j) for j in self.jobs]
        titles = [title_document(j) for j in self.jobs]
        self._doc_vectorizer = TfidfVectorizer(token_pattern=_TOKEN_PATTERN, ngram_range=(1, 2),
                                               sublinear_tf=True, min_df=1)
        self._title_vectorizer = TfidfVectorizer(token_pattern=_TOKEN_PATTERN, ngram_range=(1, 2), min_df=1)
        self._doc_matrix = self._fit(self._doc_vectorizer, docs)
        self._title_matrix = self._fit(self._title_vectorizer, titles)

    @staticmethod
    def _fit(vectorizer, docs: list[str]):
        if not docs or not any(d.strip() for d in docs):
            return None
        try:
            return vectorizer.fit_transform(docs)
        except ValueError:  # seluruh dokumen hanya stopword
            return None

    def _scores(self, vectorizer, matrix, query: str) -> np.ndarray:
        from sklearn.metrics.pairwise import cosine_similarity

        if matrix is None or not query.strip():
            return np.zeros(len(self.jobs))
        try:
            q = vectorizer.transform([query])
        except ValueError:
            return np.zeros(len(self.jobs))
        if q.nnz == 0:
            return np.zeros(len(self.jobs))
        return cosine_similarity(q, matrix).ravel()

    def document_scores(self, query: str) -> np.ndarray:
        return self._scores(self._doc_vectorizer, self._doc_matrix, _prep(query))

    def title_scores(self, query: str) -> np.ndarray:
        return self._scores(self._title_vectorizer, self._title_matrix, _prep(query))

    @staticmethod
    def token_overlap(query: str, text: str | None) -> float:
        """Rasio token query yang muncul pada teks (0..1); pelengkap TF-IDF untuk judul pendek.

        Kata jabatan generik (staff, officer, specialist, senior, junior) diabaikan bila query punya kata lain,
        agar "Staff Administrasi" tidak dianggap cocok dengan setiap lowongan "... Staff".
        """
        q = [w for w in _prep(query).split() if len(w) > 1]
        specific = [w for w in q if w not in GENERIC_TITLE_TOKENS]
        if specific:
            q = specific
        if not q or not text:
            return 0.0
        t = set(_prep(text).split())
        hits = sum(1 for w in q if w in t or any(tw.startswith(w) for tw in t if len(w) >= 4))
        return hits / len(q)

    @staticmethod
    def normalize(scores: np.ndarray) -> np.ndarray:
        """Min-max ke rentang 0..1 (bila semua sama, kembalikan apa adanya yang sudah 0..1)."""
        if scores.size == 0:
            return scores
        hi = float(scores.max())
        if hi <= 0:
            return np.zeros_like(scores)
        return np.clip(scores / hi, 0.0, 1.0)


# ------------------------------------------------------------------ cache
# TF-IDF untuk satu kumpulan kandidat (urutan, job_id, scraped_at) dipakai ulang antar query: fit ulang 283
# lowongan memakan ±200 ms per pencarian (audit 18 Des 2026), padahal dokumennya tidak berubah sampai scraping
# berikutnya memperbarui scraped_at. Kunci cache mencakup urutan sehingga indeks skor tetap sejajar dengan daftar.
_SIM_CACHE: "OrderedDict[tuple[int, int], TfidfSimilarity]" = OrderedDict()
_SIM_CACHE_SIZE = 4


def candidate_key(jobs: Sequence[dict[str, Any]]) -> tuple[int, int]:
    return len(jobs), hash(tuple((j.get("job_id"), j.get("scraped_at")) for j in jobs))


def get_similarity(jobs: Sequence[dict[str, Any]]) -> TfidfSimilarity:
    """Mengembalikan TfidfSimilarity dari cache bila kumpulan kandidat sama; selain itu fit baru."""
    key = candidate_key(jobs)
    sim = _SIM_CACHE.get(key)
    if sim is None:
        sim = TfidfSimilarity(jobs)
        _SIM_CACHE[key] = sim
        while len(_SIM_CACHE) > _SIM_CACHE_SIZE:
            _SIM_CACHE.popitem(last=False)
    else:
        _SIM_CACHE.move_to_end(key)
    return sim


def clear_similarity_cache() -> None:
    _SIM_CACHE.clear()


def contains_phrase(text: str | None, phrase: str | None) -> bool:
    if not text or not phrase:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(_prep(phrase))}(?![a-z0-9])", _prep(text)) is not None
