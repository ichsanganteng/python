"""Pengujian lapisan database: inisialisasi skema, upsert, filter, riwayat, rekomendasi, UAT."""
from __future__ import annotations

import sqlite3


def _job(i: int, **over):
    base = {
        "job_id": f"kalibrr-{i}", "job_title": f"Job {i}", "company_name": "PT X", "category": "Software Development",
        "province": "DKI Jakarta", "city": "Jakarta", "country": "Indonesia", "job_type": "Full-time",
        "work_mode": "On-site", "education_level": "S1", "experience_level": "Junior", "years_of_experience": 1,
        "required_skills": ["Python"], "salary_min": 5_000_000, "salary_max": 7_000_000, "salary_period": "month",
        "currency": "IDR", "job_description": "desc", "qualifications": "q", "benefits": None,
        "posted_date": "2026-12-01", "expired_date": None, "is_expired": False, "source": "kalibrr",
        "job_url": f"https://www.kalibrr.com/id-ID/c/x/jobs/{i}/s", "search_keyword": "python",
        "scraped_at": "2026-12-13T00:00:00+00:00", "fingerprint": f"fp{i}",
    }
    base.update(over)
    return base


def test_schema_created_with_all_tables(tmp_repo):
    conn = sqlite3.connect(tmp_repo.db_path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    for t in ("jobs", "job_sources", "search_history", "speech_transcriptions", "nlp_results",
              "job_recommendations", "scraping_logs", "evaluation_results", "uat_responses"):
        assert t in tables


def test_upsert_and_fetch_filters(tmp_repo):
    n = tmp_repo.upsert_jobs([_job(1), _job(2, city="Bandung", province="Jawa Barat", salary_max=None, salary_min=None)])
    assert n == 2 and tmp_repo.count_jobs() == 2
    # upsert ulang dengan judul berubah tidak menambah baris
    tmp_repo.upsert_jobs([_job(1, job_title="Job 1 updated")])
    assert tmp_repo.count_jobs() == 2
    assert tmp_repo.fetch_jobs_by_ids(["kalibrr-1"])[0]["job_title"] == "Job 1 updated"
    assert len(tmp_repo.fetch_jobs(province="Jawa Barat")) == 1
    assert len(tmp_repo.fetch_jobs(min_salary=6_000_000)) == 1
    assert tmp_repo.fetch_jobs(keyword="updated")[0]["required_skills"] == ["Python"]
    assert tmp_repo.distinct_values("city") == ["Bandung", "Jakarta"]


def test_invalid_job_skipped(tmp_repo):
    assert tmp_repo.upsert_jobs([_job(9, job_title="")]) == 0


def test_history_and_recommendations_roundtrip(tmp_repo):
    tmp_repo.upsert_jobs([_job(1), _job(2)])
    tid = tmp_repo.insert_transcription(input_type="upload", file_name="a.wav", duration_sec=3.2, model_name="small",
                                        language="id", transcript="cari programmer", processing_time_ms=1200,
                                        status="success")
    nid = tmp_repo.insert_nlp_result(transcription_id=tid, input_text="cari programmer", intent="search_job",
                                     intent_confidence=0.9, entities_json={"job_title": "Programmer"},
                                     processing_time_ms=5)
    sid = tmp_repo.insert_search(input_mode="upload", raw_text="cari programmer", transcription_id=tid, nlp_id=nid,
                                 data_mode="offline", sources_used=["kalibrr"], total_candidates=2, total_results=2,
                                 processing_time_ms=1500, status="success")
    tmp_repo.insert_recommendations(sid, [
        {"job_id": "kalibrr-1", "rank": 1, "final_score": 0.9, "category_label": "Sangat Relevan",
         "matched_skills": ["Python"], "missing_skills": [], "unknown_fields": [], "reason": "cocok"},
        {"job_id": "kalibrr-2", "rank": 2, "final_score": 0.4, "category_label": "Kurang Relevan"},
    ])
    hist = tmp_repo.fetch_search_history()
    assert hist[0]["search_id"] == sid and hist[0]["intent"] == "search_job" and hist[0]["transcript"] == "cari programmer"
    recs = tmp_repo.fetch_recommendations(sid)
    assert [r["rank"] for r in recs] == [1, 2] and recs[0]["job_title"] == "Job 1"
    tmp_repo.update_transcription_correction(tid, "cari programmer di jakarta")
    stats = tmp_repo.dashboard_stats()
    assert stats["total_jobs"] == 2 and stats["total_searches"] == 1 and stats["total_companies"] == 1


def test_scraping_log_evaluation_uat(tmp_repo):
    tmp_repo.insert_scraping_log(source="kalibrr", search_keyword="x", started_at="t0", finished_at="t1",
                                 pages_requested=2, pages_success=2, records_parsed=30, avg_response_ms=800.0,
                                 status="success", structure_warning=False)
    assert tmp_repo.fetch_scraping_logs()[0]["pages_success"] == 2
    tmp_repo.insert_evaluation("nlp", "intent_accuracy", 0.95, "ds", 75, {"k": 1})
    assert tmp_repo.fetch_evaluations("nlp")[0]["metric_value"] == 0.95
    tmp_repo.insert_uat_response(respondent_code="R01", respondent_group="mahasiswa", consent=True, tasks_completed=3,
                                 q1_kemudahan=5, q2_kejelasan=4, q3_suara=4, q4_ekstraksi=5, q5_relevansi=4,
                                 q6_kecepatan=3, q7_kelengkapan=4, q8_manfaat=5, q9_kepuasan=4, q10_gunakan_lagi=5,
                                 suggestions="bagus")
    assert tmp_repo.fetch_uat_responses()[0]["q1_kemudahan"] == 5
    tmp_repo.delete_uat_response("R01")
    assert tmp_repo.fetch_uat_responses() == []


def test_uat_likert_constraint(tmp_repo):
    import pytest

    with pytest.raises(sqlite3.IntegrityError):
        tmp_repo.insert_uat_response(respondent_code="R02", consent=True, q1_kemudahan=7)
