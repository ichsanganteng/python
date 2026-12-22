"""Pengujian recommendation engine: TF-IDF similarity, weighted scoring, ranking, filter wajib."""
from __future__ import annotations

from src.nlp.processor import process_command
from src.recommendation.ranking import categorize, rank_jobs
from src.recommendation.scoring import active_criteria, normalized_weights, score_jobs
from src.recommendation.similarity import TfidfSimilarity


def _job(**over):
    base = {
        "job_id": "j1", "job_title": "Backend Developer", "company_name": "PT A", "city": "Jakarta Selatan",
        "province": "DKI Jakarta", "country": "Indonesia", "job_type": "Full-time", "work_mode": "On-site",
        "education_level": "S1", "experience_level": "Junior", "years_of_experience": 1.0,
        "required_skills": ["Laravel", "Docker", "MySQL"], "salary_min": 6_000_000, "salary_max": 9_000_000,
        "salary_period": "month", "currency": "IDR", "job_description": "Membangun REST API dengan Laravel dan Docker",
        "qualifications": "S1 Informatika, pengalaman 1 tahun", "is_expired": 0, "job_url": "https://a/1",
    }
    base.update(over)
    return base


JOBS = [
    _job(),
    _job(job_id="j2", job_title="Senior Data Analyst", city="Bandung", province="Jawa Barat",
         required_skills=["SQL", "Power BI"], job_description="Analisis data penjualan dengan SQL dan Power BI",
         experience_level="Senior", years_of_experience=5.0, salary_min=None, salary_max=None, salary_period=None,
         currency=None, job_url="https://a/2"),
    _job(job_id="j3", job_title="Backend Developer Remote", city=None, province=None, work_mode="Remote",
         required_skills=["Go", "Docker"], job_description="Golang microservices Docker Kubernetes",
         job_url="https://a/3"),
    _job(job_id="j4", job_title="Staff Admin", city="Surabaya", province="Jawa Timur", required_skills=["Microsoft Excel"],
         job_description="Administrasi dokumen", education_level="SMA", experience_level="Fresh graduate",
         salary_min=3_000_000, salary_max=4_000_000, job_url="https://a/4"),
    _job(job_id="j5", job_title="Backend Developer", city="Jakarta Pusat", province="DKI Jakarta", is_expired=1,
         job_url="https://a/5"),
]


def test_tfidf_similarity_prefers_matching_title():
    sim = TfidfSimilarity(JOBS)
    scores = sim.title_scores("backend developer")
    assert scores[0] > scores[1] and scores[0] > scores[3]


def test_active_criteria_and_weight_renormalization():
    ent = process_command("Cari backend developer di Jakarta dengan Docker").entities
    active = active_criteria(ent)
    assert set(active) == {"job_title", "skills", "location"}
    w = normalized_weights(active)
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert abs(w["job_title"] - 0.30 / 0.70) < 1e-9


def test_ranking_order_and_explanations():
    ent = process_command("Carikan lowongan backend developer di Jakarta Selatan dengan Laravel dan Docker gaji minimal 5 juta").entities
    result = rank_jobs(ent, JOBS)
    assert result.total_candidates == 4  # j5 expired dikeluarkan
    top = result.ranked[0]
    assert top.scored.job["job_id"] == "j1"
    assert top.scored.matched_skills == ["Laravel", "Docker"] and top.scored.missing_skills == []
    assert top.category_label in {"Sangat Relevan", "Relevan"}
    assert any("Lokasi sama" in r for r in top.scored.reasons)
    # j2 tanpa gaji -> kriteria gaji ditandai tidak diketahui, bukan skor penuh
    j2 = next(r for r in result.ranked if r.scored.job["job_id"] == "j2")
    assert "gaji" in j2.scored.unknown_fields and j2.scored.criteria_scores["salary"] == 0.5
    assert j2.scored.data_completeness < 1.0


def test_unspecified_criteria_are_not_scored():
    ent = process_command("Cari lowongan staff admin").entities
    result = rank_jobs(ent, JOBS)
    s = result.ranked[0].scored
    assert s.criteria_scores["salary"] is None and s.criteria_scores["location"] is None
    assert s.job["job_id"] == "j4"


def test_remote_preference_matches_remote_job():
    ent = process_command("Cari pekerjaan remote backend developer Golang").entities
    result = rank_jobs(ent, JOBS)
    assert result.ranked[0].scored.job["job_id"] == "j3"


def test_hard_filters_exclude_jobs():
    ent = process_command("Cari backend developer di Jakarta gaji minimal 10 juta").entities
    result = rank_jobs(ent, JOBS, hard_filters={"salary": True, "location": True})
    ids = {r.scored.job["job_id"] for r in result.ranked}
    assert "j1" not in ids  # gaji maks 9 juta < 10 juta
    assert any("gaji" in n.lower() for s in result.excluded_by_filter for n in s.filter_notes)


def test_categorize_thresholds():
    assert categorize(90) == "Sangat Relevan"
    assert categorize(72) == "Relevan"
    assert categorize(55) == "Cukup Relevan"
    assert categorize(20) == "Kurang Relevan"


def test_score_jobs_empty_input():
    ent = process_command("cari programmer").entities
    assert score_jobs(ent, []) == []
