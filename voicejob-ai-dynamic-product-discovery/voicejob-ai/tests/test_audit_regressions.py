"""Pengujian regresi untuk temuan audit 17 Des 2026 (P0-1, P0-2, P1-2, P2-1)."""
from __future__ import annotations

import time

from src.nlp.processor import process_command
from src.recommendation.ranking import rank_jobs
from src.scraper.base_scraper import ScrapeResult, scraping_log_fields

BASE = {"company_name": "PT X", "country": "Indonesia", "is_expired": 0, "required_skills": ["Excel"],
        "job_description": "administrasi dokumen", "qualifications": "SMA", "education_level": "SMA",
        "experience_level": "Entry level", "years_of_experience": 0, "posted_date": "2026-12-01",
        "salary_period": "month", "currency": "IDR"}


def _jobs():
    return [
        dict(BASE, job_id="A", job_title="Staff Admin", city="Bandung", province="Jawa Barat", job_type="Full-time",
             work_mode="On-site", salary_min=4_000_000, salary_max=5_000_000, job_url="https://x/a"),
        dict(BASE, job_id="B", job_title="Staff Admin", city=None, province=None, job_type=None, work_mode=None,
             salary_min=None, salary_max=None, job_url="https://x/b"),  # semua data tidak diketahui
        dict(BASE, job_id="C", job_title="Staff Admin", city="Surabaya", province="Jawa Timur", job_type="Part-time",
             work_mode="Remote", salary_min=2_000_000, salary_max=2_500_000, job_url="https://x/c"),
    ]


# ------------------------------------------------------------ P0-1 hard filter
def test_hard_filter_excludes_unknown_data_for_all_four_criteria():
    ent = process_command("Cari kerja admin full time on-site di Bandung gaji minimal 4 juta").entities
    hf = {"location": True, "salary": True, "job_type": True, "work_mode": True}
    result = rank_jobs(ent, _jobs(), hard_filters=hf)
    assert [r.scored.job["job_id"] for r in result.ranked] == ["A"]
    excluded = {s.job["job_id"]: s for s in result.excluded_by_filter}
    assert set(excluded) == {"B", "C"}
    assert excluded["B"].excluded_unknown is True
    assert any("tidak diketahui" in n for n in excluded["B"].filter_notes)
    assert excluded["C"].excluded_unknown is False
    assert result.excluded_unknown_count == 1 and result.excluded_mismatch_count == 1


def test_hard_filter_each_criterion_alone_rejects_unknown():
    ent = process_command("Cari kerja admin full time on-site di Bandung gaji minimal 4 juta").entities
    for key in ("location", "salary", "job_type", "work_mode"):
        result = rank_jobs(ent, _jobs(), hard_filters={key: True})
        ids = [r.scored.job["job_id"] for r in result.ranked]
        assert "B" not in ids, f"data tidak diketahui lolos filter wajib {key}"
        assert "A" in ids


def test_without_hard_filter_unknown_still_ranked_with_neutral_score():
    ent = process_command("Cari kerja admin full time on-site di Bandung gaji minimal 4 juta").entities
    result = rank_jobs(ent, _jobs())
    ids = [r.scored.job["job_id"] for r in result.ranked]
    assert set(ids) == {"A", "B", "C"}
    b = next(r for r in result.ranked if r.scored.job["job_id"] == "B")
    assert set(b.scored.unknown_fields) >= {"lokasi", "gaji"}
    assert b.scored.criteria_scores["salary"] == 0.5 and b.scored.criteria_scores["location"] == 0.5


# ------------------------------------------------------------ P0-2 tautan transkripsi
def test_pipeline_keeps_precomputed_transcription_link(tmp_repo):
    from src.perception.speech_recognition import TranscriptionResult
    from src.pipeline.orchestrator import VoiceJobPipeline

    tmp_repo.upsert_jobs([dict(BASE, job_id="k1", job_title="Programmer", city="Jakarta", province="DKI Jakarta",
                               job_type="Full-time", work_mode="On-site", salary_min=None, salary_max=None,
                               source="kalibrr", job_url="https://www.kalibrr.com/id-ID/c/x/jobs/1/s",
                               search_keyword="x", scraped_at="2026-12-13T00:00:00+00:00", fingerprint="f1")])
    tid = tmp_repo.insert_transcription(input_type="voice", file_name="rekaman.wav", duration_sec=3.0,
                                        model_name="small", language="id", transcript="cari programmer di jakarta",
                                        processing_time_ms=900, status="success")
    tr = TranscriptionResult("cari programmer di jakarta", "id", 1.0, 3.0, 900, "small", "success")
    result = VoiceJobPipeline(repository=tmp_repo).run(text="cari programmer di jakarta", input_mode="voice",
                                                       data_mode="offline", transcription_id=tid, transcription=tr)
    assert result.status == "success"
    hist = tmp_repo.fetch_search_history()[0]
    assert hist["transcription_id"] == tid and hist["transcript"] == "cari programmer di jakarta"


# ------------------------------------------------------------ P1-2 statistik log scraping
def test_scraping_log_fields_include_validation_stats():
    rec = {"job_id": "kalibrr-1", "job_title": "Backend Developer", "company_name": "PT A", "location_raw": "Jakarta",
           "source": "kalibrr", "job_url": "https://www.kalibrr.com/id-ID/c/a/jobs/1/s", "country_raw": "Indonesia",
           "scraped_at": "2026-12-17T00:00:00+00:00"}
    dup = dict(rec, job_id="kalibrr-2")  # URL sama -> duplikat
    bad = dict(rec, job_id="kalibrr-3", job_url="bukan-url")
    res = ScrapeResult(source="kalibrr", search_keyword="backend", records=[rec, dup, bad], records_parsed=3,
                       pages_requested=1, pages_success=1, started_at="t0", finished_at="t1")
    fields = scraping_log_fields(res)
    assert (fields["records_valid"], fields["records_duplicate"], fields["records_invalid"]) == (2, 1, 1)
    empty = scraping_log_fields(ScrapeResult(source="kalibrr", search_keyword="x", status="failed"))
    assert empty["records_valid"] is None


# ------------------------------------------------------------ P2-1 performa NLP
def test_nlp_latency_after_regex_precompilation():
    process_command("pemanasan")
    cmds = ["Carikan lowongan DevOps Engineer di Jakarta Selatan dengan Docker gaji minimal 8 juta",
            "Cari kerja admin di Tangsel lulusan SMA", "Lowongan perawat di Semarang untuk lulusan D3"] * 10
    t0 = time.perf_counter()
    for c in cmds:
        process_command(c)
    avg_ms = (time.perf_counter() - t0) * 1000 / len(cmds)
    assert avg_ms < 25, f"NLP terlalu lambat: {avg_ms:.1f} ms/perintah (baseline sebelum perbaikan 53 ms)"
