"""Smoke test halaman Streamlit dengan streamlit.testing (tanpa browser): setiap halaman harus berjalan tanpa exception."""
from __future__ import annotations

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
