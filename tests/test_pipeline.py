"""Pengujian integrasi pipeline end-to-end pada mode offline (tanpa jaringan dan tanpa model Whisper)."""
from __future__ import annotations

from src.pipeline.orchestrator import VoiceJobPipeline


def _job(i, title, city, province, skills, salary=(5_000_000, 8_000_000)):
    return {
        "job_id": f"kalibrr-{i}", "job_title": title, "company_name": f"PT {i}", "category": "Software Development",
        "province": province, "city": city, "country": "Indonesia", "job_type": "Full-time", "work_mode": "On-site",
        "education_level": "S1", "experience_level": "Junior", "years_of_experience": 1, "required_skills": skills,
        "salary_min": salary[0], "salary_max": salary[1], "salary_period": "month", "currency": "IDR",
        "job_description": " ".join(skills), "qualifications": "S1", "posted_date": "2026-12-01", "expired_date": None,
        "is_expired": False, "source": "kalibrr", "job_url": f"https://www.kalibrr.com/id-ID/c/x/jobs/{i}/s",
        "search_keyword": "x", "scraped_at": "2026-12-13T00:00:00+00:00", "fingerprint": f"fp{i}",
    }


def test_offline_pipeline_text_input(tmp_repo):
    tmp_repo.upsert_jobs([
        _job(1, "Backend Developer", "Jakarta Selatan", "DKI Jakarta", ["Laravel", "Docker"]),
        _job(2, "Data Analyst", "Bandung", "Jawa Barat", ["SQL", "Power BI"]),
        _job(3, "Staff Admin", "Surabaya", "Jawa Timur", ["Microsoft Excel"], (3_000_000, 4_000_000)),
    ], data_mode="offline")
    pipeline = VoiceJobPipeline(repository=tmp_repo)
    progress_msgs = []
    result = pipeline.run(text="Carikan lowongan backend developer di Jakarta dengan Laravel", input_mode="text",
                          data_mode="offline", progress=lambda m, f: progress_msgs.append((m, f)))
    assert result.status == "success"
    assert result.nlp.intent == "search_job"
    assert result.ranking.ranked[0].scored.job["job_id"] == "kalibrr-1"
    assert result.search_id is not None
    assert progress_msgs and progress_msgs[-1][1] == 1.0
    stage_names = [s.stage for s in result.stages]
    assert "nlp" in stage_names and "load_offline" in stage_names and "recommendation" in stage_names
    history = tmp_repo.fetch_search_history()
    assert history[0]["search_id"] == result.search_id and history[0]["total_results"] == 3
    recs = tmp_repo.fetch_recommendations(result.search_id)
    assert recs[0]["job_id"] == "kalibrr-1"


def test_pipeline_handles_non_search_intent(tmp_repo):
    pipeline = VoiceJobPipeline(repository=tmp_repo)
    result = pipeline.run(text="Halo selamat pagi", input_mode="text", data_mode="offline")
    assert result.status == "no_search_intent" and result.ranking is None
    assert tmp_repo.fetch_search_history()[0]["status"] == "no_search_intent"


def test_pipeline_empty_offline_dataset(tmp_repo):
    pipeline = VoiceJobPipeline(repository=tmp_repo)
    result = pipeline.run(text="Cari programmer di Jakarta", input_mode="text", data_mode="offline")
    assert result.status == "no_offline_data" and result.error_message


def test_pipeline_empty_text(tmp_repo):
    pipeline = VoiceJobPipeline(repository=tmp_repo)
    result = pipeline.run(text="   ", input_mode="text", data_mode="offline")
    assert result.status == "error"


def test_pipeline_live_mode_network_failure_falls_back_to_db(tmp_repo, monkeypatch):
    """Jika seluruh sumber gagal (jaringan terputus), pipeline tetap merekomendasikan dari database bila ada."""
    from src.scraper.base_scraper import ScrapeResult

    tmp_repo.upsert_jobs([_job(1, "Programmer", "Jakarta", "DKI Jakarta", ["PHP"])])

    def fake_scrape(self, keywords, location, sources, max_pages, progress=None):
        return [], [ScrapeResult(source="kalibrr", search_keyword=keywords[0], status="failed",
                                 error_message="Gangguan jaringan: putus", started_at="t", finished_at="t")]

    monkeypatch.setattr(VoiceJobPipeline, "scrape", fake_scrape)
    result = VoiceJobPipeline(repository=tmp_repo).run(text="Cari programmer di Jakarta", data_mode="live")
    assert result.status == "success" and result.ranking.ranked[0].scored.job["job_id"] == "kalibrr-1"
    assert result.scrape_results[0].status == "failed"
