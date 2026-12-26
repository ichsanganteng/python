"""Smoke test halaman Streamlit dengan streamlit.testing (tanpa browser): setiap halaman harus berjalan tanpa exception."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PAGES_DIR = Path(__file__).resolve().parents[1] / "app" / "pages"
PAGES = ["dashboard.py", "voice_search.py", "recommendations.py", "job_database.py", "history.py",
         "evaluation.py", "uat.py", "about.py"]


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_without_exception(page):
    at = AppTest.from_file(str(PAGES_DIR / page), default_timeout=120)
    at.run()
    assert not at.exception, f"{page} melempar exception: {[e.value for e in at.exception]}"


def test_main_entry_renders():
    at = AppTest.from_file(str(PAGES_DIR.parent / "main.py"), default_timeout=120)
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_dashboard_filters_local_jobs_and_selects_product_context(tmp_repo, monkeypatch):
    from app.components import state

    monkeypatch.setattr(state, "get_repo", lambda: tmp_repo)
    fields = {"source": "kalibrr", "posted_date": date.today().isoformat(), "is_expired": False}
    tmp_repo.upsert_jobs([
        dict(fields, job_id="software", job_title="Software Engineer", job_url="https://job.test/software",
             fingerprint="software", province="DKI Jakarta", experience_level="Mid Level", job_type="Full-time"),
        dict(fields, job_id="graphic", job_title="Graphic Designer", job_url="https://job.test/design",
             fingerprint="graphic", province="Jawa Barat", experience_level="Entry Level", job_type="Part-time"),
    ])
    page = AppTest.from_file(PAGES_DIR / "dashboard.py", default_timeout=60).run()
    assert not page.exception
    assert {"dash_job_software", "dash_job_graphic"} <= {widget.key for widget in page.button}
    fields = {widget.label: widget for widget in page.selectbox}
    fields["Lokasi"].select("DKI Jakarta")
    fields["Pengalaman"].select("Mid Level")
    fields["Tipe pekerjaan"].select("Full-time")
    page.button(key="vj_search_submit").click().run()
    assert not page.exception
    assert "dash_job_graphic" not in {widget.key for widget in page.button}
    page.button(key="dash_job_software").click().run()
    assert page.session_state["dashboard_product_job"] == "software"
