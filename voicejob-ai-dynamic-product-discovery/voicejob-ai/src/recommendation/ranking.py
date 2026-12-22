"""Pemeringkatan lowongan (Intelligent Decision Support): urutkan skor, beri kategori, susun penjelasan."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.config import load_weights
from src.nlp.dictionaries import ALLOWED_JOB_COUNTRIES
from src.nlp.entity_extractor import ExtractedEntities
from src.recommendation.scoring import CRITERIA, ScoredJob, score_jobs


@dataclass
class RankedJob:
    rank: int
    final_score: float            # 0..1
    score_percent: float          # 0..100
    category_label: str
    scored: ScoredJob
    baseline_rank: int | None = None

    def to_record(self) -> dict[str, Any]:
        """Representasi datar untuk tabel UI dan penyimpanan job_recommendations."""
        s = self.scored
        c = s.criteria_scores
        job = s.job
        return {
            "rank": self.rank, "job_id": job.get("job_id"), "job_title": job.get("job_title"),
            "company_name": job.get("company_name"), "city": job.get("city"), "province": job.get("province"),
            "work_mode": job.get("work_mode"), "job_type": job.get("job_type"), "source": job.get("source"),
            "job_url": job.get("job_url"), "salary_min": job.get("salary_min"), "salary_max": job.get("salary_max"),
            "salary_period": job.get("salary_period"), "currency": job.get("currency"),
            "required_skills": job.get("required_skills") or [], "education_level": job.get("education_level"),
            "experience_level": job.get("experience_level"), "posted_date": job.get("posted_date"),
            "is_expired": job.get("is_expired"), "category": job.get("category"),
            "final_score": self.final_score, "score_percent": self.score_percent, "category_label": self.category_label,
            "job_score": c.get("job_title"), "skill_score": c.get("skills"), "location_score": c.get("location"),
            "experience_score": c.get("experience"), "education_score": c.get("education"),
            "salary_score": c.get("salary"), "matched_skills": s.matched_skills, "missing_skills": s.missing_skills,
            "unknown_fields": s.unknown_fields, "reason": " ".join(s.reasons), "reasons": s.reasons,
            "baseline_rank": self.baseline_rank, "baseline_score": s.baseline_score,
            "data_completeness": s.data_completeness, "active_weights": s.active_weights,
            "passed_filters": s.passed_filters, "filter_notes": s.filter_notes,
        }


@dataclass
class RankingResult:
    ranked: list[RankedJob]
    excluded_by_filter: list[ScoredJob]
    active_weights: dict[str, float]
    total_candidates: int
    baseline_order: list[str] = field(default_factory=list)  # job_id urut baseline TF-IDF

    def top(self, k: int) -> list[RankedJob]:
        return self.ranked[:k]

    @property
    def excluded_unknown_count(self) -> int:
        """Jumlah lowongan yang dikecualikan filter wajib karena datanya tidak diketahui (bukan karena tidak cocok)."""
        return sum(1 for s in self.excluded_by_filter if s.excluded_unknown)

    @property
    def excluded_mismatch_count(self) -> int:
        return sum(1 for s in self.excluded_by_filter if not s.excluded_unknown)


def categorize(score_percent: float, categories: list[dict[str, Any]] | None = None) -> str:
    categories = categories or load_weights()["categories"]
    for cat in sorted(categories, key=lambda c: -c["min"]):
        if score_percent >= cat["min"]:
            return cat["label"]
    return categories[-1]["label"]


def rank_jobs(entities: ExtractedEntities, jobs: list[dict[str, Any]], hard_filters: dict[str, bool] | None = None,
              exclude_expired: bool = True, weights_cfg: dict[str, Any] | None = None) -> RankingResult:
    """Pipeline IDSS: filter kelayakan -> scoring -> ranking -> kategori."""
    weights_cfg = weights_cfg or load_weights()
    candidates = [j for j in jobs if (j.get("country") or "Indonesia") in ALLOWED_JOB_COUNTRIES]
    if exclude_expired:
        candidates = [j for j in candidates if not j.get("is_expired")]
    scored = score_jobs(entities, candidates, hard_filters=hard_filters, weights_cfg=weights_cfg)
    passed = [s for s in scored if s.passed_filters]
    excluded = [s for s in scored if not s.passed_filters]
    passed.sort(key=lambda s: (-s.final_score, -s.data_completeness, -s.baseline_score))
    baseline_sorted = sorted(scored, key=lambda s: -s.baseline_score)
    baseline_rank = {s.job.get("job_id"): i + 1 for i, s in enumerate(baseline_sorted)}
    ranked = []
    for i, s in enumerate(passed, start=1):
        pct = round(s.final_score * 100, 1)
        ranked.append(RankedJob(rank=i, final_score=s.final_score, score_percent=pct,
                                category_label=categorize(pct, weights_cfg["categories"]), scored=s,
                                baseline_rank=baseline_rank.get(s.job.get("job_id"))))
    weights = passed[0].active_weights if passed else (scored[0].active_weights if scored else {})
    return RankingResult(ranked=ranked, excluded_by_filter=excluded, active_weights=weights,
                         total_candidates=len(candidates), baseline_order=[s.job.get("job_id") for s in baseline_sorted])


def criteria_breakdown(ranked: RankedJob) -> list[dict[str, Any]]:
    """Rincian skor per kriteria untuk tampilan UI."""
    from src.recommendation.scoring import CRITERIA_LABELS

    rows = []
    for c in CRITERIA:
        score = ranked.scored.criteria_scores.get(c)
        weight = ranked.scored.active_weights.get(c)
        if weight is None:
            status = "Tidak disebutkan"
        elif c in _unknown_map(ranked.scored.unknown_fields):
            status = "Data lowongan tidak diketahui"
        else:
            status = "Dinilai"
        rows.append({"Kriteria": CRITERIA_LABELS[c], "Bobot aktif": f"{weight * 100:.0f}%" if weight else "-",
                     "Skor (0-1)": "-" if score is None else f"{score:.2f}",
                     "Kontribusi": "-" if (score is None or weight is None) else f"{score * weight * 100:.1f}%",
                     "Status": status})
    return rows


def _unknown_map(unknown_fields: list[str]) -> set[str]:
    mapping = {"skill": "skills", "lokasi": "location", "pengalaman": "experience", "pendidikan": "education",
               "gaji": "salary"}
    return {mapping.get(u, u) for u in unknown_fields}
