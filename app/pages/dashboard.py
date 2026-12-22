"""Halaman Dashboard: ringkasan data aktual dari SQLite."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import get_repo, init_state  # noqa: E402
from app.components.ui import (  # noqa: E402
    SheetSpec,
    data_mode_badge,
    export_buttons,
    hero,
    inject_css,
    metric_card,
    notes_frame,
    summary_frame,
)
from src.utils.time_utils import format_wib  # noqa: E402

inject_css()
init_state()
hero("Dashboard VoiceJob AI", "Ringkasan dataset lowongan kerja Indonesia yang tersimpan dan aktivitas pencarian.")

repo = get_repo()
stats = repo.dashboard_stats()
PALETTE = ["#1f4e79", "#2e8b57", "#b7791f", "#b23a48", "#6b7280", "#2f6ea5", "#8c6d31", "#5b8e7d"]

data_mode_badge(st.session_state["data_mode"], stats.get("last_scraped_at"))
c1, c2, c3, c4 = st.columns(4)
with c1:
    metric_card("Total lowongan", stats["total_jobs"],
                f"{stats.get('active_jobs', '-')} aktif per hari ini · {stats['jobs_with_salary']} mencantumkan gaji")
with c2:
    metric_card("Sumber data", stats["total_sources"], ", ".join(s["label"] for s in stats["by_source"]) or "-")
with c3:
    metric_card("Total perusahaan", stats["total_companies"])
with c4:
    metric_card("Jumlah pencarian", stats["total_searches"])

st.caption(f"Pembaruan data terakhir: **{format_wib(stats['last_scraped_at'])}** · "
           f"Seluruh waktu ditampilkan dalam zona Asia/Jakarta (WIB).")

if stats["total_jobs"] == 0:
    st.info("Database masih kosong. Jalankan scraper lewat halaman **Database Lowongan** atau "
            "`python scripts/run_scraper.py --keywords-file data/test_dataset/scrape_keywords.txt`.")
    st.stop()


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
