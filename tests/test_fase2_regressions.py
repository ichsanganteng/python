"""Regresi perbaikan FASE 2 (18 Des 2026): evaluator WER, kedaluwarsa per hari ini, cache TF-IDF, prefilter skill,
lewati URL tersimpan, lowongan remote internasional, dan halaman pencarian memakai input terbaru."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.nlp.dictionaries import REMOTE_GLOBAL_COUNTRY
from src.nlp.processor import process_command
from src.perception.speech_recognition import TranscriptionResult
from src.recommendation import similarity
from src.recommendation.ranking import rank_jobs

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "pages" / "voice_search.py")


# ------------------------------------------------------------ evaluator WER
def test_evaluate_speech_runs_with_installed_jiwer(tmp_path, monkeypatch):
    from src.evaluation import speech_eval

    refs = tmp_path / "refs.csv"
    refs.write_text("id,file_name,reference_text,condition,speaker_code,note\n"
                    "S1,a.wav,Cari kerja admin di Bandung gaji lima juta,normal,A1,\n"
                    "S2,b.wav,Lowongan guru di Solo,noise,A1,\n", encoding="utf-8")
    for name in ("a.wav", "b.wav"):
        (tmp_path / name).write_bytes(b"x")

    class FakeRecognizer:
        def __init__(self, model_size=None):
            self.model_size = model_size or "palsu"

        def load(self):
            return self

        def transcribe_file(self, path):
            text = {"a.wav": "Cari kerja admin di Bandung gaji 5 juta.", "b.wav": "lowongan guru di Depok"}[Path(path).name]
            return TranscriptionResult(text, "id", 1.0, 2.0, 100, self.model_size, "success")

    monkeypatch.setattr(speech_eval, "SpeechRecognizer", FakeRecognizer)
    monkeypatch.setattr(speech_eval, "get_path", lambda key: tmp_path)
    res = speech_eval.evaluate_speech(path=refs)
    assert res["status"] == "Diuji" and res["sample_size"] == 2
    assert res["wer"] == pytest.approx(1 / 12, abs=1e-4)  # "5 juta" == "lima juta"; 1 substitusi dari 12 kata
    assert res["per_condition"]["normal"]["wer"] == 0.0 and res["per_condition"]["noise"]["wer"] == 0.25
    assert speech_eval.normalize_for_wer("gaji 12 juta 2026") == "gaji dua belas juta 2026"


# ------------------------------------------------------------ kedaluwarsa per hari ini
def test_jobs_past_deadline_are_expired_even_if_flag_is_stale(tmp_repo):
    today = date.today()

    def job(i, posted, expired):
        return {"job_id": f"k{i}", "job_title": "Admin", "source": "kalibrr", "job_url": f"https://x/{i}",
                "is_expired": False, "posted_date": posted.isoformat(), "expired_date": expired and expired.isoformat()}

    tmp_repo.upsert_jobs([
        job(1, today - timedelta(days=5), today),                      # tenggat hari ini: masih aktif
        job(2, today - timedelta(days=5), today - timedelta(days=1)),  # tenggat lewat sejak disimpan
        job(3, today - timedelta(days=400), None),                     # tanpa tenggat dan sangat lama
    ])
    assert [j["job_id"] for j in tmp_repo.fetch_jobs(include_expired=False)] == ["k1"]
    flags = {j["job_id"]: j["is_expired"] for j in tmp_repo.fetch_jobs()}
    assert flags == {"k1": 0, "k2": 1, "k3": 1}
    assert tmp_repo.count_jobs_by_status() == {"total": 3, "expired": 2, "active": 1}
    assert tmp_repo.dashboard_stats()["active_jobs"] == 1
    assert tmp_repo.recent_job_urls(7) == {"https://x/1", "https://x/2", "https://x/3"}


# ------------------------------------------------------------ cache TF-IDF
def test_similarity_cache_reused_for_same_candidates():
    similarity.clear_similarity_cache()
    jobs = [{"job_id": "a", "scraped_at": "t1", "job_title": "Data Analyst", "job_description": "sql"},
            {"job_id": "b", "scraped_at": "t1", "job_title": "Admin", "job_description": "excel"}]
    s1 = similarity.get_similarity(jobs)
    s2 = similarity.get_similarity(list(jobs))
    assert s1 is s2
    changed = [dict(jobs[0], scraped_at="t2"), jobs[1]]
    assert similarity.get_similarity(changed) is not s1
    assert similarity.get_similarity(jobs[::-1]) is not s1  # urutan berbeda = kunci berbeda (indeks skor sejajar)
    ent = process_command("cari data analyst").entities
    assert rank_jobs(ent, jobs).ranked[0].scored.job["job_id"] == "a"


# ------------------------------------------------------------ prefilter skill
def test_skill_prefilter_matches_bruteforce():
    from src.scraper.data_cleaner import _match_skill_patterns, _skill_patterns

    corpora = ["menguasai sql, python dan power bi. pengalaman node.js + nuxt.js",
               "c++ dan c# untuk embedded; ci cd dengan docker.", "kemampuan komunikasi microsoft excel", ""]
    for corpus in corpora:
        brute = [canon for _, canon, pat in _skill_patterns() if pat.search(corpus)]
        assert _match_skill_patterns(corpus) == brute


# ------------------------------------------------------------ remote internasional
def test_remote_worldwide_jobs_are_stored_searchable_and_scored(tmp_repo):
    from src.scraper.data_cleaner import clean_record

    rec, reason = clean_record({"job_id": "remotive-1", "job_title": "Data Analyst", "company_name": "Acme",
                                "location_raw": "Worldwide", "country_raw": "Worldwide", "work_mode_raw": "Remote",
                                "job_type_raw": "Full-time", "salary_min_raw": 50000, "salary_max_raw": 60000,
                                "salary_period_raw": "year", "currency_raw": "USD", "job_description_raw": "SQL dashboards",
                                "posted_date_raw": date.today().isoformat(), "source": "remotive",
                                "job_url": "https://remotive.com/remote-jobs/data/data-analyst-1", "scraped_at": "2026-12-18T00:00:00+00:00"})
    assert reason is None and rec["country"] == REMOTE_GLOBAL_COUNTRY and rec["city"] is None
    rec2, reason2 = clean_record(dict(rec, job_id="remotive-2", location_raw="USA only", country_raw="USA",
                                      job_url="https://remotive.com/x2", source="remotive", work_mode_raw="Remote",
                                      salary_min_raw=None, salary_max_raw=None, salary_period_raw=None, currency_raw=None))
    assert rec2 is None and reason2 == "lokasi di luar indonesia"
    tmp_repo.upsert_jobs([rec, {"job_id": "k1", "job_title": "Data Analyst", "source": "kalibrr", "city": "Jakarta",
                                "province": "DKI Jakarta", "country": "Indonesia", "job_url": "https://x/k1",
                                "posted_date": date.today().isoformat(), "is_expired": False, "work_mode": "On-site"}])
    jobs = tmp_repo.fetch_jobs(include_expired=False)
    assert {j["job_id"] for j in jobs} == {"remotive-1", "k1"}
    ent = process_command("cari data analyst remote").entities
    ranking = rank_jobs(ent, jobs)
    top = ranking.ranked[0]
    assert top.scored.job["job_id"] == "remotive-1" and top.scored.criteria_scores["location"] == 1.0
    ent2 = process_command("cari data analyst di Jakarta").entities
    scores = {r.scored.job["job_id"]: r.scored.criteria_scores["location"] for r in rank_jobs(ent2, jobs).ranked}
    assert scores["k1"] == 1.0 and scores["remotive-1"] == 0.7  # remote_global dari scoring_weights.yaml


# ------------------------------------------------------------ halaman pencarian
@pytest.fixture
def page(tmp_repo, monkeypatch):
    base = {"company_name": "PT A", "source": "kalibrr", "posted_date": date.today().isoformat(), "is_expired": False,
            "province": "Jawa Barat", "city": "Bandung"}
    tmp_repo.upsert_jobs([dict(base, job_id="a", job_title="Admin", job_url="https://x/a", fingerprint="a"),
                          dict(base, job_id="b", job_title="Data Analyst", job_url="https://x/b", fingerprint="b")])
    monkeypatch.setattr("app.components.state.get_repo", lambda: tmp_repo)
    page = AppTest.from_file(PAGE, default_timeout=120)
    page.session_state["voice_input_tab"] = "⌨️ Input teks"
    return page.run()


def _type(at, text):
    return next(t for t in at.text_area if "Ketik perintah" in t.label).set_value(text).run()


def _click(at, label):
    return next(b for b in at.button if label in b.label).click().run()


def test_search_button_uses_newest_typed_text(page):
    at = _click(_type(page, "Cari lowongan admin di Bandung"), "Cari lowongan")  # tanpa langkah 1
    assert at.session_state["pipeline_result"].raw_text == "Cari lowongan admin di Bandung"
    at = _click(_type(at, "Cari data analyst di Bandung"), "Cari lowongan")
    result = at.session_state["pipeline_result"]
    assert result.raw_text == "Cari data analyst di Bandung"
    assert result.ranking.ranked[0].scored.job["job_id"] == "b"


def test_no_relevant_job_is_reported_honestly(page):
    at = _click(_type(page, "Cari lowongan pilot di Medan"), "Cari lowongan")
    assert any("Tidak ada lowongan yang cukup relevan" in w.value for w in at.warning)
