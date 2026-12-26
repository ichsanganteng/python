"""Pencarian SQLite dan link produk dari halaman Pencarian Suara."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.perception.speech_recognition import TranscriptionResult
from src.products.repository import ProductRepository
from tests.test_data_mode_separation import catalog  # noqa: F401 (fixture)

PAGE = Path(__file__).resolve().parents[1] / "app" / "pages" / "voice_search.py"
LISTING = "https://katalog.test/laptop"


@pytest.fixture
def voice_page(tmp_repo, catalog, monkeypatch):  # noqa: F811
    from app.components import state

    monkeypatch.setattr(state, "get_repo", lambda: tmp_repo)
    return AppTest.from_file(PAGE, default_timeout=45)


def test_typed_product_search_offers_imported_listing(voice_page):
    voice_page.session_state["voice_input_tab"] = "⌨️ Input teks"
    voice_page.session_state["voice_search_target"] = "Produk"
    voice_page.run()
    voice_page.text_area(key="voice_command_text").set_value("Tolong carikan produk Laptop Lokal")
    voice_page.button(key="voice_submit").click().run()
    assert not voice_page.exception
    assert any("Laptop Katalog Lokal" in str(table.value) for table in voice_page.dataframe)
    assert [button.proto.url for button in voice_page.get("link_button")] == [LISTING]
    assert voice_page.session_state["pipeline_result"] is None


def test_product_search_also_works_with_repository_loaded_before_update(voice_page, monkeypatch):
    current_search = ProductRepository.search

    def legacy_search(self, category=None, query="", *, limit=100, include_uncategorized=False):
        return current_search(self, category, query, limit=limit, include_uncategorized=include_uncategorized)

    monkeypatch.setattr(ProductRepository, "search", legacy_search)
    voice_page.session_state["voice_input_tab"] = "⌨️ Input teks"
    voice_page.session_state["voice_search_target"] = "Produk"
    voice_page.run()
    voice_page.text_area(key="voice_command_text").set_value("Cari laptop katalog")
    voice_page.button(key="voice_submit").click().run()
    assert not voice_page.exception
    assert any(button.proto.url == LISTING for button in voice_page.get("link_button"))


def test_audio_product_search_transcribes_on_submit(voice_page, monkeypatch):
    from app.components import state

    calls = []

    class Recognizer:
        def transcribe_bytes(self, payload, name):
            calls.append((payload, name))
            return TranscriptionResult("Cari Laptop Lokal", "id", 1.0, 2.0, 10, "small", "success")

    monkeypatch.setattr(state, "get_recognizer", lambda model: Recognizer())
    voice_page.session_state["voice_search_target"] = "Produk"
    voice_page.run()
    voice_page.audio_input(key="mic_input").set_value(("recording.wav", b"test audio", "audio/wav")).run()
    voice_page.button(key="voice_submit").click().run()
    assert not calls and any("persetujuan" in error.value for error in voice_page.error)
    voice_page.checkbox(key="voice_audio_consent").check().run()
    voice_page.button(key="voice_submit").click().run()
    assert not voice_page.exception
    assert calls == [(b"test audio", "rekaman_mikrofon.wav")]
    assert "Cari Laptop Lokal" == voice_page.text_area(key="voice_correction").value
    assert [button.proto.url for button in voice_page.get("link_button")] == [LISTING]


def test_typed_job_search_shows_matching_products_inline(voice_page, tmp_repo):
    tmp_repo.upsert_jobs([{
        "job_id": "engineer", "job_title": "Software Engineer", "source": "kalibrr",
        "company_name": "PT Uji", "job_url": "https://loker.test/jobs/engineer", "fingerprint": "engineer",
        "job_description": "Membangun API dengan Docker", "posted_date": date.today().isoformat(),
    }])
    voice_page.session_state["voice_input_tab"] = "⌨️ Input teks"
    voice_page.run()
    voice_page.text_area(key="voice_command_text").set_value("Cari lowongan Software Engineer")
    voice_page.button(key="voice_submit").click().run()
    assert not voice_page.exception
    assert "Laptop Katalog Lokal" in [text.value for text in voice_page.text]
    assert LISTING in [button.proto.url for button in voice_page.get("link_button")]
