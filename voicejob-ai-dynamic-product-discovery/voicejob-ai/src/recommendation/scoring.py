"""Weighted Scoring: menggabungkan skor kriteria (posisi, skill, lokasi, pengalaman, pendidikan, gaji).

Aturan utama:
- setiap skor kriteria berada pada rentang 0..1 sebelum dibobot;
- kriteria yang tidak disebutkan pengguna dikeluarkan dan bobot aktif dinormalisasi ulang;
- kriteria yang disebut pengguna tetapi datanya tidak ada pada lowongan mendapat skor
  `unknown_criterion_score` (default 0.5) dan dicatat pada unknown_fields (bukan skor penuh).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from src.config import load_weights
from src.nlp.dictionaries import EDUCATION_RANK, EXPERIENCE_RANK
from src.nlp.entity_extractor import ExtractedEntities
from src.nlp.location_normalizer import location_match_level
from src.nlp.salary_parser import to_monthly_idr
from src.recommendation.similarity import TfidfSimilarity, contains_phrase, get_similarity
from src.utils.text import normalize_key

CRITERIA = ["job_title", "skills", "location", "experience", "education", "salary"]
CRITERIA_LABELS = {
    "job_title": "Kesesuaian posisi", "skills": "Kesesuaian skill", "location": "Kesesuaian lokasi",
    "experience": "Kesesuaian pengalaman", "education": "Kesesuaian pendidikan", "salary": "Kesesuaian gaji",
}


@dataclass
class ScoredJob:
    job: dict[str, Any]
    final_score: float                      # 0..1
    criteria_scores: dict[str, float | None]  # None = kriteria tidak aktif
    active_weights: dict[str, float]
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    unknown_fields: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    baseline_score: float = 0.0             # TF-IDF cosine murni (tanpa pembobotan)
    data_completeness: float = 0.0          # proporsi kriteria aktif yang datanya tersedia
    passed_filters: bool = True
    filter_notes: list[str] = field(default_factory=list)
    excluded_unknown: bool = False          # True bila dikecualikan filter wajib karena data lowongan tidak diketahui

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


def active_criteria(entities: ExtractedEntities) -> list[str]:
    """Kriteria yang benar-benar disebutkan pengguna."""
    active = []
    if entities.job_title or entities.search_keywords:
        active.append("job_title")
    if entities.skills:
        active.append("skills")
    if entities.location.is_specified or entities.work_mode == "Remote":
        active.append("location")
    if entities.experience_level or entities.years_of_experience is not None:
        active.append("experience")
    if entities.education_level:
        active.append("education")
    if entities.salary.minimum_salary is not None or entities.salary.maximum_salary is not None:
        active.append("salary")
    return active


def normalized_weights(active: list[str], weights_cfg: dict[str, float] | None = None) -> dict[str, float]:
    weights_cfg = weights_cfg or load_weights()["weights"]
    total = sum(weights_cfg[c] for c in active) or 1.0
    return {c: weights_cfg[c] / total for c in active}


# ------------------------------------------------------------ kriteria tunggal
def score_skills(user_skills: list[str], job: dict[str, Any]) -> tuple[float | None, list[str], list[str]]:
    if not user_skills:
        return None, [], []
    text = " ".join(str(x) for x in (
        job.get("job_title"), job.get("job_description"), job.get("qualifications"),
        " ".join(job.get("required_skills") or []) if isinstance(job.get("required_skills"), list) else job.get("required_skills"),
    ) if x)
    if not text.strip():
        return None, [], list(user_skills)
    job_skills = {normalize_key(s) for s in (job.get("required_skills") or []) if s}
    matched, missing = [], []
    for skill in user_skills:
        key = normalize_key(skill)
        if key in job_skills or contains_phrase(text, skill):
            matched.append(skill)
        else:
            missing.append(skill)
    return len(matched) / len(user_skills), matched, missing


def score_location(entities: ExtractedEntities, job: dict[str, Any], loc_cfg: dict[str, float]) -> tuple[float | None, str]:
    level = location_match_level(entities.location, job.get("city"), job.get("province"), job.get("work_mode"),
                                 entities.work_mode, job.get("country"))
    if level == "unknown":
        return None, level
    return float(loc_cfg.get(level, 0.0)), level


def score_experience(entities: ExtractedEntities, job: dict[str, Any]) -> float | None:
    user_level = entities.experience_level
    job_level = job.get("experience_level")
    job_years = job.get("years_of_experience")
    if user_level is None and entities.years_of_experience is None:
        return None
    if job_level is None and job_years is None:
        return None
    if entities.years_of_experience is not None and job_years is not None:
        if entities.years_of_experience >= job_years:
            return 1.0
        gap = job_years - entities.years_of_experience
        return max(0.0, 1.0 - gap / 5.0)
    if user_level and job_level:
        u = EXPERIENCE_RANK.get(user_level, 2)
        j = EXPERIENCE_RANK.get(job_level, 2)
        if u >= j:
            return 1.0 if (u - j) <= 1.5 else 0.7  # over-qualified sedikit dipenalti
        return max(0.0, 1.0 - (j - u) / 3.0)
    if user_level and job_years is not None:
        u = EXPERIENCE_RANK.get(user_level, 2)
        approx_years = {0: 0, 1: 0, 1.5: 1, 2.5: 3, 3.5: 5, 4.5: 8}.get(u, 2)
        return 1.0 if approx_years >= job_years else max(0.0, 1.0 - (job_years - approx_years) / 5.0)
    return 0.5


def score_education(entities: ExtractedEntities, job: dict[str, Any]) -> float | None:
    if not entities.education_level:
        return None
    job_edu = job.get("education_level")
    if not job_edu:
        return None
    u = EDUCATION_RANK.get(entities.education_level, 3)
    j = EDUCATION_RANK.get(job_edu, 3)
    if u >= j:
        return 1.0
    return 0.5 if (j - u) == 1 else 0.0


def score_salary(entities: ExtractedEntities, job: dict[str, Any]) -> float | None:
    user_min = entities.salary.minimum_salary
    user_max = entities.salary.maximum_salary
    if user_min is None and user_max is None:
        return None
    if entities.salary.currency and entities.salary.currency != "IDR":
        return None  # tidak dikonversi
    job_min = to_monthly_idr(job.get("salary_min"), job.get("salary_period"), job.get("currency"))
    job_max = to_monthly_idr(job.get("salary_max"), job.get("salary_period"), job.get("currency"))
    if job_min is None and job_max is None:
        return None
    user_min_m = to_monthly_idr(user_min, entities.salary.salary_period, "IDR") if user_min else None
    user_max_m = to_monthly_idr(user_max, entities.salary.salary_period, "IDR") if user_max else None
    best = job_max or job_min
    if user_min_m:
        if best >= user_min_m:
            score = 1.0
        else:
            score = max(0.0, best / user_min_m)
        if user_max_m and (job_min or best) > user_max_m * 1.5:
            score = min(score, 0.7)
        return round(score, 3)
    # hanya maksimum disebut
    low = job_min or best
    return 1.0 if low <= user_max_m else max(0.0, user_max_m / low)


# ----------------------------------------------------------------- utama
def score_jobs(entities: ExtractedEntities, jobs: list[dict[str, Any]], hard_filters: dict[str, bool] | None = None,
               weights_cfg: dict[str, Any] | None = None) -> list[ScoredJob]:
    """Menghitung skor seluruh lowongan terhadap preferensi pengguna."""
    if not jobs:
        return []
    weights_cfg = weights_cfg or load_weights()
    hard_filters = hard_filters or {}
    unknown_score = float(weights_cfg.get("unknown_criterion_score", 0.5))
    loc_cfg = weights_cfg.get("location_scores", {})
    active = active_criteria(entities)
    weights = normalized_weights(active, weights_cfg["weights"])

    sim = get_similarity(jobs)
    # Query judul memakai judul kanonik DAN frasa asli pengguna (mis. "Staff Administrasi" + "admin"),
    # agar lowongan berjudul "Admin ..." tetap tertangkap meski kamus menormalkannya.
    title_terms = [t for t in (entities.job_title, entities.job_title_raw) if t]
    title_terms = list(dict.fromkeys(title_terms))
    title_query = " ".join(title_terms) if title_terms else " ".join(entities.search_keywords)
    full_query = " ".join([*title_terms, *entities.skills, *entities.search_keywords]).strip()
    title_scores = sim.title_scores(title_query)
    doc_scores = sim.document_scores(full_query or title_query)
    baseline = sim.document_scores(" ".join(filter(None, [entities.job_title, *entities.skills,
                                                            entities.city or entities.province or ""])) or title_query)
    baseline_norm = TfidfSimilarity.normalize(baseline)

    results: list[ScoredJob] = []
    for idx, job in enumerate(jobs):
        crit: dict[str, float | None] = {c: None for c in CRITERIA}
        unknown: list[str] = []
        reasons: list[str] = []
        filter_notes: list[str] = []
        passed = True

        if "job_title" in active:
            overlap = max(TfidfSimilarity.token_overlap(t, job.get("job_title")) for t in (title_terms or [title_query]))
            exact = 1.0 if any(contains_phrase(job.get("job_title"), t) for t in title_terms) else 0.0
            tfidf_part = 0.6 * float(title_scores[idx]) + 0.4 * float(doc_scores[idx])
            crit["job_title"] = round(max(exact, overlap * 0.9, tfidf_part), 3)
            if exact:
                reasons.append(f"Judul lowongan memuat posisi '{entities.job_title}'.")
            elif overlap >= 0.5:
                reasons.append("Judul lowongan sebagian cocok dengan posisi yang dicari.")
        matched, missing = [], []
        if "skills" in active:
            s, matched, missing = score_skills(entities.skills, job)
            if s is None:
                crit["skills"] = unknown_score
                unknown.append("skill")
            else:
                crit["skills"] = round(s, 3)
                if matched:
                    reasons.append(f"Skill cocok: {', '.join(matched)}.")
        excluded_unknown = False
        if "location" in active:
            s, level = score_location(entities, job, loc_cfg)
            if s is None:
                crit["location"] = unknown_score
                unknown.append("lokasi")
                if hard_filters.get("location"):
                    # Filter wajib: data lokasi yang tidak diketahui TIDAK dianggap memenuhi syarat.
                    passed = False
                    excluded_unknown = True
                    filter_notes.append("Lokasi lowongan tidak diketahui; dikecualikan oleh filter wajib lokasi.")
            else:
                crit["location"] = s
                if level == "same_city":
                    reasons.append(f"Lokasi sama: {job.get('city')}.")
                elif level == "same_province":
                    reasons.append(f"Masih satu provinsi: {job.get('province')}.")
                elif level == "remote_match":
                    reasons.append("Lowongan remote sesuai preferensi.")
                elif level == "jabodetabek_match":
                    reasons.append(f"Berada di wilayah {entities.location.region_group or 'yang diminta'}.")
                elif level == "remote_global":
                    reasons.append("Lowongan remote internasional; dapat dikerjakan dari lokasi yang Anda sebutkan.")
                if hard_filters.get("location") and s == 0.0:
                    passed = False
                    filter_notes.append("Tidak lolos filter wajib lokasi.")
        if "experience" in active:
            s = score_experience(entities, job)
            if s is None:
                crit["experience"] = unknown_score
                unknown.append("pengalaman")
            else:
                crit["experience"] = round(s, 3)
                if s >= 1.0 and job.get("experience_level"):
                    reasons.append(f"Tingkat pengalaman sesuai ({job.get('experience_level')}).")
        if "education" in active:
            s = score_education(entities, job)
            if s is None:
                crit["education"] = unknown_score
                unknown.append("pendidikan")
            else:
                crit["education"] = s
                if s >= 1.0:
                    reasons.append(f"Pendidikan memenuhi syarat ({job.get('education_level')}).")
        if "salary" in active:
            s = score_salary(entities, job)
            if s is None:
                crit["salary"] = unknown_score
                unknown.append("gaji")
                if hard_filters.get("salary"):
                    passed = False
                    excluded_unknown = True
                    filter_notes.append("Gaji lowongan tidak dicantumkan; dikecualikan oleh filter wajib gaji minimum.")
            else:
                crit["salary"] = s
                if s >= 1.0:
                    reasons.append("Kisaran gaji memenuhi preferensi.")
                if hard_filters.get("salary") and s < 1.0:
                    passed = False
                    filter_notes.append("Tidak lolos filter wajib gaji minimum.")
        if hard_filters.get("job_type") and entities.employment_type:
            if not job.get("job_type"):
                passed = False
                excluded_unknown = True
                filter_notes.append("Jenis pekerjaan tidak diketahui; dikecualikan oleh filter wajib jenis pekerjaan.")
            elif job.get("job_type") != entities.employment_type:
                passed = False
                filter_notes.append("Tidak lolos filter wajib jenis pekerjaan.")
        if hard_filters.get("work_mode") and entities.work_mode:
            if not job.get("work_mode"):
                passed = False
                excluded_unknown = True
                filter_notes.append("Mode kerja tidak diketahui; dikecualikan oleh filter wajib mode kerja.")
            elif job.get("work_mode") != entities.work_mode:
                passed = False
                filter_notes.append("Tidak lolos filter wajib mode kerja.")

        final = sum(weights[c] * float(crit[c]) for c in active if crit[c] is not None)
        available = sum(1 for c in active if crit[c] is not None and c not in {
            {"skill": "skills", "lokasi": "location", "pengalaman": "experience", "pendidikan": "education",
             "gaji": "salary"}.get(u, u) for u in unknown})
        completeness = available / len(active) if active else 0.0
        if unknown:
            reasons.append("Informasi belum diketahui: " + ", ".join(unknown) + ".")
        results.append(ScoredJob(job=job, final_score=round(float(final), 4), criteria_scores=crit,
                                 active_weights=weights, matched_skills=matched, missing_skills=missing,
                                 unknown_fields=unknown, reasons=reasons, baseline_score=round(float(baseline_norm[idx]), 4),
                                 data_completeness=round(completeness, 2), passed_filters=passed,
                                 filter_notes=filter_notes, excluded_unknown=excluded_unknown))
    return results
