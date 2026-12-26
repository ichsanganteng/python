"""Halaman Dashboard: ringkasan data aktual dari SQLite."""
from __future__ import annotations

import sqlite3
import sys
from base64 import b64encode
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.job_detail import show_job_detail  # noqa: E402
from app.components.state import get_repo, init_state  # noqa: E402
from app.components.ui import (  # noqa: E402
    ASSETS_DIR,
    SheetSpec,
    export_buttons,
    inject_css,
    location_text,
    notes_frame,
    salary_text,
    summary_frame,
)
from src.config import get_path  # noqa: E402
from src.products.normalization import product_listing_url  # noqa: E402
from src.products.repository import ProductRepository  # noqa: E402
from src.products.service import recommend_offline  # noqa: E402
from src.utils.time_utils import format_wib  # noqa: E402

inject_css()
init_state()
repo = get_repo()
stats = repo.dashboard_stats()
PALETTE = ["#5c3bc2", "#30865f"]


def _page_link(file: str, label: str, icon: str, *, stretch: bool = False) -> None:
    if st.session_state.get("workspace_navigation"):
        st.page_link(Path(__file__).with_name(file), label=label, icon=icon, width="stretch" if stretch else "content")


def _section_title(title: str, subtitle: str = "") -> None:
    caption = f"<p>{escape(subtitle)}</p>" if subtitle else ""
    st.html(f'<div class="vj-dashboard-panel-title"><h2>{escape(title)}</h2>{caption}</div>')


def _job_preview(job: dict, score: float | None) -> None:
    details = " · ".join(str(job[k]) for k in ("job_type", "experience_level") if job.get(k))
    score_badge = f'<span class="vj-job-score">Skor {score:.0f}%</span>' if score is not None else ""
    st.html(f'<article class="vj-job-preview">{score_badge}'
            f'<div class="vj-company">{escape(job.get("company_name") or "Perusahaan tidak dicantumkan")}</div>'
            f'<h3>{escape(job["job_title"])}</h3>'
            f'<p class="vj-job-meta">{escape(location_text(job))}</p>'
            f'<p class="vj-job-meta">{escape(details)}</p>'
            f'<p class="vj-job-salary">{escape(salary_text(job))}</p></article>')
    st.button("Pilih perangkat", key=f"dash_job_{job['job_id']}", icon=":material/computer:", type="tertiary",
              on_click=st.session_state.update, args=({"dashboard_product_job": job["job_id"]},))


@st.dialog("Detail lowongan", width="large")
def _open_job_detail(job: dict) -> None:
    show_job_detail(job)


def _show_dashboard_products(job: dict | None, catalog: ProductRepository) -> None:
    _section_title("Rekomendasi Produk", f'Untuk posisi {job["job_title"]}' if job else "Perangkat pendukung pekerjaan")
    tier = st.segmented_control("Tingkat spesifikasi", ["Minimum", "Standard"], default="Minimum", required=True,
                                label_visibility="collapsed", key="dash_product_tier", width="stretch")
    if job is None:
        st.caption("Pilih salah satu lowongan untuk melihat perangkat yang sesuai.")
    else:
        st.caption("Katalog lokal (SQLite)")
        result = recommend_offline(job, repository=catalog)
        levels = {"Minimum", "Standard"} if tier == "Minimum" else {"Standard"}
        cards = [card for card in result.cards if card.match_level in levels]
        if not cards:
            st.caption(result.message if not result.cards else "Belum ada listing yang terverifikasi untuk tingkat ini.")
            cards = [card for card in result.cards if tier == "Minimum" and card.match_level == "Partial Match"]
        for card in cards[:3]:
            name = escape(card.name)
            if url := product_listing_url(card.product_url):
                name = f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{name} ↗</a>'
            st.html(f'<div class="vj-product-preview"><strong>{name}</strong>'
                    f'<span>{escape(card.match_level)} · {escape(card.price_text)}</span></div>')
        if st.button("Buka detail lowongan", icon=":material/open_in_full:", key="dash_job_detail"):
            _open_job_detail(job)
    _page_link("product_catalog.py", "Lihat katalog lengkap", ":material/arrow_forward:", stretch=True)


facade = b64encode((ASSETS_DIR / "dashboard-facade.webp").read_bytes()).decode("ascii")
mode_label = "Mode Live" if st.session_state["data_mode"] == "live" else "Dataset offline (SQLite)"
st.html(f'<section class="vj-dashboard-hero"><img class="vj-facade" aria-hidden="true" alt="" '
        f'src="data:image/webp;base64,{facade}"><span class="vj-dashboard-mode">{mode_label}</span>'
        '<h1>Selamat datang di <span>VoiceJob AI</span></h1>'
        '<p>Temukan lowongan kerja di Indonesia lewat suara atau teks, lalu lihat perangkat yang sesuai dengan posisi pilihanmu.</p>'
        '</section>')

active_filters = st.session_state.get("dashboard_filters", {})
with st.form("dashboard_search"):
    position, location, experience, job_type, action = st.columns([1.45, 1.15, 1, 1, 1.12], vertical_alignment="bottom")
    keyword = position.text_input("Posisi pekerjaan", value=active_filters.get("keyword", ""),
                                  placeholder="Contoh: UI Designer, Data Analyst", max_chars=120)
    search_filters = {"keyword": keyword.strip()}
    for column, field, label, all_label in (
        (location, "province", "Lokasi", "Semua lokasi"),
        (experience, "experience_level", "Pengalaman", "Semua level"),
        (job_type, "job_type", "Tipe pekerjaan", "Semua tipe"),
    ):
        options = [None, *repo.distinct_values(field)]
        default = active_filters.get(field)
        search_filters[field] = column.selectbox(label, options, index=options.index(default) if default in options else 0,
                                                 format_func=lambda v, fallback=all_label: v or fallback)
    with action:
        if st.form_submit_button("Cari lowongan", icon=":material/search:", key="vj_search_submit", type="primary", width="stretch"):
            st.session_state["dashboard_filters"] = active_filters = search_filters
            st.session_state.pop("dashboard_product_job", None)

catalog = ProductRepository(get_path("products_database"))
try:
    product_count = sum(catalog.category_counts().values())
except (sqlite3.Error, OSError):
    product_count = None

with st.container(key="vj_overview"):
    voice, *metrics = st.columns([1.78, 1, 1, 1, 1], gap="small")
    with voice, st.container(key="vj_voice_card"):
        st.html('<div class="vj-dashboard-tile"><h2>Cari lowongan dengan suara</h2>'
                '<p>Sebutkan posisi, lokasi, atau keahlian yang kamu cari.</p></div>')
        _page_link("voice_search.py", "Mulai pencarian suara", ":material/mic:", stretch=True)
    for column, (key, icon, label, value) in zip(metrics, (
        ("jobs", "work_outline", "Lowongan aktif", stats["active_jobs"]),
        ("companies", "apartment", "Perusahaan", stats["total_companies"]),
        ("products", "shopping_cart", "Produk tersimpan", product_count),
        ("search", "search", "Pencarian hari ini", stats["searches_today"]),
    )):
        with column, st.container(key=f"vj_stat_{key}"):
            st.markdown(f":material/{icon}:")
            number = f"{value:,}".replace(",", ".") if value is not None else "—"
            st.html(f'<div class="vj-dashboard-stat"><strong>{number}</strong><span>{label}</span></div>')

scores = {}
result = st.session_state.get("pipeline_result")
ranking = result.ranking if result else None
if active_filters or not ranking or not ranking.ranked:
    jobs = repo.fetch_jobs(**active_filters, include_expired=False, limit=4)
    jobs_title = "Hasil pencarian lowongan" if active_filters else "Lowongan aktif terbaru"
else:
    records = [item.to_record() for item in ranking.ranked[:4]]
    jobs = [item.scored.job for item in ranking.ranked[:4]]
    scores = {record["job_id"]: record["score_percent"] for record in records}
    jobs_title = "Rekomendasi lowongan untukmu"

ai, listings, products = st.columns([1, 2.2, 1.22], gap="medium")
with ai, st.container(key="vj_ai_card"):
    st.markdown(":material/auto_awesome:")
    _section_title("Analisis AI & Rekomendasi", "Ceritakan keahlian dan posisi yang kamu inginkan. VoiceJob AI memberi peringkat lowongan dari hasil pencarianmu.")
    _page_link("voice_search.py", "Mulai analisis", ":material/auto_awesome:", stretch=True)
with listings, st.container(key="vj_dashboard_jobs"):
    with st.container(horizontal=True, vertical_alignment="center"):
        _section_title(jobs_title)
        _page_link("recommendations.py" if scores else "job_database.py", "Lihat semua", ":material/arrow_forward:")
    if jobs:
        for first in range(0, len(jobs), 2):
            for offset, (column, job) in enumerate(zip(st.columns(2), jobs[first:first + 2])):
                with column.container(key=f"vj_job_card_{first + offset}"):
                    _job_preview(job, scores.get(job["job_id"]))
    elif stats["total_jobs"] == 0:
        st.info("Database lowongan masih kosong. Impor dataset di Admin Data atau ambil data dari halaman Database Lowongan.")
        _page_link("admin_data.py", "Buka Admin Data", ":material/folder_open:")
    else:
        st.info("Belum ada lowongan aktif yang cocok. Coba ubah filter atau buka Database Lowongan.")
with products, st.container(key="vj_products_panel"):
    selected_id = st.session_state.get("dashboard_product_job")
    selected_job = next((job for job in jobs if job["job_id"] == selected_id), jobs[0] if jobs else None)
    _show_dashboard_products(selected_job, catalog)

if not stats["total_jobs"]:
    st.stop()

st.subheader("Statistik dataset lowongan")
st.caption(f"{stats['total_jobs']:,} lowongan dari {stats['total_sources']} sumber · "
           f"{stats['jobs_with_salary']:,} mencantumkan gaji · Pembaruan terakhir {format_wib(stats['last_scraped_at'])}.")


def _bar(rows: list[dict], title: str, key: str, horizontal: bool = True, top: int = 15) -> None:
    df = pd.DataFrame(rows).head(top)
    if df.empty:
        st.caption(f"{title}: belum ada data.")
        return
    fig = px.bar(df, x="total" if horizontal else "label", y="label" if horizontal else "total",
                 orientation="h" if horizontal else "v", title=title, text="total",
                 color_discrete_sequence=[PALETTE[0]])
    fig.update_layout(height=max(280, 24 * len(df) + 90), margin=dict(l=10, r=10, t=40, b=10),
                      yaxis_title=None, xaxis_title=None, showlegend=False)
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch", key=key)


left, right = st.columns(2)
with left:
    _bar(stats["by_category"], "Distribusi kategori pekerjaan", "cat")
    _bar(stats["by_job_type"], "Distribusi jenis pekerjaan", "jt", horizontal=False)
with right:
    _bar(stats["by_province"], "Distribusi provinsi", "prov")
    _bar(stats["by_city"], "15 kota/kabupaten terbanyak", "city")

st.subheader("Kisaran gaji yang tersedia (IDR per bulan)")
sal = pd.DataFrame(stats["salary_rows"])
if sal.empty:
    st.caption("Belum ada lowongan dengan informasi gaji dalam Rupiah per bulan.")
else:
    sal["nilai"] = sal["salary_max"].fillna(sal["salary_min"])
    bins = [0, 3e6, 5e6, 8e6, 12e6, 20e6, float("inf")]
    labels = ["< Rp3 jt", "Rp3–5 jt", "Rp5–8 jt", "Rp8–12 jt", "Rp12–20 jt", "> Rp20 jt"]
    sal["kisaran"] = pd.cut(sal["nilai"], bins=bins, labels=labels, right=False)
    dist = sal["kisaran"].value_counts().reindex(labels, fill_value=0).reset_index()
    dist.columns = ["label", "total"]
    fig = px.bar(dist, x="label", y="total", text="total", title=f"Berdasarkan {len(sal)} lowongan yang mencantumkan gaji",
                 color_discrete_sequence=[PALETTE[1]])
    fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), xaxis_title=None, yaxis_title="Jumlah lowongan")
    st.plotly_chart(fig, width="stretch", key="sal")
    st.caption("Lowongan tanpa informasi gaji tidak dimasukkan dalam grafik ini (tidak diperkirakan).")

with st.expander("Rincian per sumber data dan ekspor ringkasan"):
    df_src = pd.DataFrame(stats["by_source"])
    src_export = df_src.copy()
    if not df_src.empty:
        df_src["last_scraped"] = df_src["last_scraped"].apply(format_wib)
        df_src.columns = ["Sumber", "Jumlah lowongan", "Terakhir diambil (WIB)"]
        src_export.columns = ["Sumber", "Jumlah lowongan", "Terakhir diambil (WIB)"]
        st.dataframe(df_src, width="stretch", hide_index=True)
    wm = pd.DataFrame(stats["by_work_mode"])
    if not wm.empty:
        wm.columns = ["Mode kerja", "Jumlah"]
        st.dataframe(wm, width="stretch", hide_index=True)

    def _dist(rows: list[dict], label: str) -> pd.DataFrame:
        d = pd.DataFrame(rows)
        if d.empty:
            return d
        d.columns = [label, "Jumlah lowongan"]
        d["Persentase"] = d["Jumlah lowongan"] / max(1, stats["total_jobs"])
        return d

    export_buttons(
        src_export if not src_export.empty else pd.DataFrame(), "ringkasan_dataset_voicejob", key="dl_dash",
        report_title="Ringkasan dataset lowongan VoiceJob AI",
        sheets=[SheetSpec("Ringkasan", summary_frame([
                    ("Total lowongan", stats["total_jobs"]), ("Aktif per hari ini", stats.get("active_jobs")),
                    ("Kedaluwarsa per hari ini", stats.get("expired_jobs")), ("Mencantumkan gaji", stats["jobs_with_salary"]),
                    ("Sumber data", stats["total_sources"]), ("Perusahaan unik", stats["total_companies"]),
                    ("Jumlah pencarian tersimpan", stats["total_searches"]),
                    ("Pembaruan data terakhir (WIB)", format_wib(stats["last_scraped_at"]))]), title="Ringkasan dataset", autofilter=False),
                SheetSpec("Per Sumber", src_export, title="Jumlah lowongan per sumber", formats={"Terakhir diambil (WIB)": "datetime"}),
                SheetSpec("Per Kategori", _dist(stats["by_category"], "Kategori"), formats={"Persentase": "percent"}),
                SheetSpec("Per Provinsi", _dist(stats["by_province"], "Provinsi"), formats={"Persentase": "percent"}),
                SheetSpec("Per Kota", _dist(stats["by_city"], "Kota/Kabupaten"), title="15 kota/kabupaten terbanyak", formats={"Persentase": "percent"}),
                SheetSpec("Per Jenis", _dist(stats["by_job_type"], "Jenis pekerjaan"), formats={"Persentase": "percent"}),
                SheetSpec("Per Mode Kerja", _dist(stats["by_work_mode"], "Mode kerja"), formats={"Persentase": "percent"})],
        notes=notes_frame([("Persentase", "Proporsi terhadap total lowongan tersimpan (termasuk kedaluwarsa)."),
                           ("Aktif / Kedaluwarsa", "Dihitung per hari ekspor dari batas lamaran dan usia posting (180 hari).")]),
        csv_label="⬇️ CSV per sumber", xlsx_label="⬇️ Excel (.xlsx) ringkasan dataset")
