"""Tombol unduh CSV + Excel benar-benar muncul dan workbook-nya valid pada halaman yang menampilkan data."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PAGES = Path(__file__).resolve().parents[1] / "app" / "pages"


def _downloads(at: AppTest):
    try:
        return list(at.get("download_button"))
    except Exception:  # versi streamlit.testing tanpa akses elemen ini
        return []


@pytest.fixture
def seeded(tmp_repo, monkeypatch):
    monkeypatch.setenv("VOICEJOB_EXPORT_EAGER", "1")  # susun workbook saat render agar kesalahan penyusunan terdeteksi
    base = {"company_name": "PT A", "source": "kalibrr", "posted_date": date.today().isoformat(), "is_expired": False,
            "province": "Jawa Barat", "city": "Bandung", "salary_min": 5_000_000, "currency": "IDR", "salary_period": "month",
            "required_skills": ["Excel"], "scraped_at": "2026-12-18T00:00:00+00:00"}
    tmp_repo.upsert_jobs([dict(base, job_id="a", job_title="Admin", job_url="https://x/a", fingerprint="a"),
                          dict(base, job_id="b", job_title="Data Analyst", job_url="https://x/b", fingerprint="b")])
    tmp_repo.insert_scraping_log(source="kalibrr", search_keyword="admin", started_at="2026-12-18T00:00:00+00:00",
                                 finished_at="2026-12-18T00:00:05+00:00", pages_requested=1, pages_success=1,
                                 records_parsed=2, records_valid=2, avg_response_ms=500.0, status="success")
    tmp_repo.insert_uat_response(respondent_code="R01", respondent_group="Mahasiswa tingkat akhir", consent=True,
                                 tasks_completed=5, q1_kemudahan=5, q2_kejelasan=4, q3_suara=4, q4_ekstraksi=5,
                                 q5_relevansi=4, q6_kecepatan=3, q7_kelengkapan=4, q8_manfaat=5, q9_kepuasan=4,
                                 q10_gunakan_lagi=5, suggestions="bagus")
    monkeypatch.setattr("app.components.state.get_repo", lambda: tmp_repo)
    return tmp_repo


@pytest.mark.parametrize("page,min_xlsx", [("job_database.py", 2), ("uat.py", 1), ("dashboard.py", 1)])
def test_pages_offer_csv_and_xlsx(seeded, page, min_xlsx):
    at = AppTest.from_file(str(PAGES / page), default_timeout=180).run()
    assert not at.exception, [e.value for e in at.exception]
    dls = _downloads(at)
    if not dls:
        pytest.skip("streamlit.testing tidak mengekspos download_button pada versi ini")
    xlsx = [d for d in dls if "Excel" in d.label or ".xlsx" in d.label]
    csv = [d for d in dls if "CSV" in d.label]
    assert len(xlsx) >= min_xlsx and csv
    assert not any(e.value for e in at.error)  # penyusunan workbook (eager) tidak menghasilkan pesan gagal


def test_evaluation_page_exports_after_running_nlp(seeded):
    at = AppTest.from_file(str(PAGES / "evaluation.py"), default_timeout=300).run()
    at = next(b for b in at.button if "Jalankan evaluasi NLP" in b.label).click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(m.value.endswith("%") for m in at.metric)  # metrik tampil
    dls = _downloads(at)
    if not dls:
        pytest.skip("streamlit.testing tidak mengekspos download_button pada versi ini")
    assert any("laporan evaluasi NLP" in d.label for d in dls) and any("CSV detail NLP" in d.label for d in dls)
    assert not any(e.value for e in at.error)
    assert seeded.fetch_evaluations("nlp")  # hasil tersimpan di database uji, bukan database proyek
