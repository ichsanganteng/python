"""Sumber daya bersama antar halaman (cache) dan konvensi session state.

Session state yang dipakai:
- pipeline_result : PipelineResult pencarian terakhir (agar scraping/AI tidak berjalan ulang saat berpindah halaman)
- transcription   : TranscriptionResult terakhir (teks saja; audio tidak disimpan permanen)
- corrected_text  : hasil koreksi transkripsi oleh pengguna
- data_mode       : "live" / "offline"
- consent         : persetujuan pengguna atas pemrosesan data suara
"""
from __future__ import annotations

import streamlit as st

from src.config import load_settings
from src.database.repository import Repository
from src.perception.speech_recognition import SpeechRecognizer


@st.cache_resource(show_spinner=False)
def get_repo() -> Repository:
    return Repository()


@st.cache_resource(show_spinner="Memuat model Speech Recognition…")
def get_recognizer(model_size: str) -> SpeechRecognizer:
    return SpeechRecognizer(model_size=model_size).load()


@st.cache_resource(show_spinner=False)
def get_live_service():
    """Layanan provider produk online (hanya dipakai mode live; dibuat saat pertama dibutuhkan)."""
    from src.products.live.service import LiveProductService

    return LiveProductService()


def settings() -> dict:
    return load_settings()


def init_state() -> None:
    defaults = {
        "pipeline_result": None, "transcription": None, "corrected_text": "", "data_mode": "offline",
        "consent": False, "sources": list(settings()["scraper"]["default_sources"]),
        "model_size": settings()["speech"]["default_model"], "max_pages": settings()["scraper"]["max_pages_per_source"],
        "hard_filters": {"location": False, "salary": False, "job_type": False, "work_mode": False},
        "exclude_expired": True, "text_input": "",
    }
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)
