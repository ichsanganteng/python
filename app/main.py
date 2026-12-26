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
from app.components.ui import ASSETS_DIR, inject_css  # noqa: E402

st.set_page_config(page_title="VoiceJob AI", page_icon="🎙️", layout="wide", initial_sidebar_state="expanded")
inject_css()
st.html(ASSETS_DIR / "workspace.css")
init_state()

PAGES_DIR = Path(__file__).parent / "pages"
pages = [
    st.Page(str(PAGES_DIR / "dashboard.py"), title="Dashboard", icon=":material/home:", default=True),
    st.Page(str(PAGES_DIR / "voice_search.py"), title="Pencarian Suara", icon=":material/mic:"),
    st.Page(str(PAGES_DIR / "recommendations.py"), title="Rekomendasi Lowongan", icon=":material/auto_awesome:"),
    st.Page(str(PAGES_DIR / "job_database.py"), title="Database Lowongan", icon=":material/database:"),
    st.Page(str(PAGES_DIR / "product_catalog.py"), title="Katalog Produk", icon=":material/shopping_cart:"),
    st.Page(str(PAGES_DIR / "admin_data.py"), title="Admin Data", icon=":material/folder_open:"),
    st.Page(str(PAGES_DIR / "history.py"), title="Riwayat Pencarian", icon=":material/history:"),
    st.Page(str(PAGES_DIR / "evaluation.py"), title="Evaluasi Model", icon=":material/monitoring:"),
    st.Page(str(PAGES_DIR / "uat.py"), title="Pengujian UAT", icon=":material/assignment:"),
    st.Page(str(PAGES_DIR / "about.py"), title="Tentang Aplikasi", icon=":material/info:"),
]
nav = st.navigation(pages, position="hidden")
st.session_state["workspace_navigation"] = True

with st.sidebar, st.container(key="vj_rail"):
    for page in pages:
        st.page_link(page, label=page.title, help=page.title, width="stretch")

with st.container(key="vj_topbar", horizontal=True, vertical_alignment="center"):
    with st.container(key="vj_brand", width="content"):
        st.page_link(pages[0], label="VoiceJob AI", icon=":material/graphic_eq:")
    with st.container(key="vj_primary_nav", horizontal=True, width="content", gap="xsmall"):
        for page, label in zip(pages[:5], ("Dashboard", "Pencarian Suara", "Rekomendasi", "Database", "Katalog Produk")):
            st.page_link(page, label=label)
    with st.popover("Lainnya", icon=":material/menu:"):
        with st.container(key="vj_menu_primary"):
            for page in pages[:5]:
                st.page_link(page, label=page.title, width="stretch")
        for page in pages[5:]:
            st.page_link(page, label=page.title, width="stretch")
    with st.container(key="vj_mode_control", width="content"):
        with st.popover("Mode data", icon=":material/database:"):
            st.radio("Mode data", ["offline", "live"], key="data_mode",
                     format_func=lambda m: "Dataset offline (SQLite)" if m == "offline" else "Live scraping",
                     label_visibility="collapsed")
            st.caption("Katalog SQLite tersedia di kedua mode. Mode Live juga mencari data dari provider online.")
nav.run()
