"""Entry point aplikasi Streamlit VoiceJob AI.

Jalankan dari root proyek:  streamlit run app/main.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from app.components.state import init_state  # noqa: E402
from app.components.ui import inject_css  # noqa: E402

st.set_page_config(page_title="VoiceJob AI", page_icon="🎙️", layout="wide", initial_sidebar_state="expanded")
inject_css()
init_state()

PAGES_DIR = Path(__file__).parent / "pages"
pages = [
    st.Page(str(PAGES_DIR / "dashboard.py"), title="Dashboard", icon="📊", default=True),
    st.Page(str(PAGES_DIR / "voice_search.py"), title="Pencarian Suara", icon="🎙️"),
    st.Page(str(PAGES_DIR / "recommendations.py"), title="Rekomendasi Lowongan", icon="⭐"),
    st.Page(str(PAGES_DIR / "job_database.py"), title="Database Lowongan", icon="🗄️"),
    st.Page(str(PAGES_DIR / "product_catalog.py"), title="Katalog Produk", icon="🛒"),
    st.Page(str(PAGES_DIR / "admin_data.py"), title="Admin Data", icon="🗂️"),
    st.Page(str(PAGES_DIR / "history.py"), title="Riwayat Pencarian", icon="🕘"),
    st.Page(str(PAGES_DIR / "evaluation.py"), title="Evaluasi Model", icon="📈"),
    st.Page(str(PAGES_DIR / "uat.py"), title="Pengujian UAT", icon="📝"),
    st.Page(str(PAGES_DIR / "about.py"), title="Tentang Aplikasi", icon="ℹ️"),
]
with st.sidebar:
    st.markdown("### 🎙️ VoiceJob AI")
    st.caption("Intelligent Decision Support System rekomendasi lowongan kerja Indonesia")
    mode = st.radio("Mode data", ["offline", "live"], index=0 if st.session_state["data_mode"] == "offline" else 1,
                    format_func=lambda m: "Dataset offline (SQLite)" if m == "offline" else "Live scraping",
                    help="Offline memakai data yang sudah tersimpan; live mengambil data baru dari sumber yang diizinkan.")
    st.session_state["data_mode"] = mode
    if mode == "offline":
        st.caption("🟠 Offline: Dataset lokal aktif — lowongan dan produk dibaca dari SQLite, tanpa akses internet.")
    else:
        st.caption("🟢 Live: Live data aktif — lowongan dan produk diambil dari sumber online; "
                   "kegagalan sumber dilaporkan apa adanya.")
    st.divider()
nav = st.navigation(pages)
nav.run()
