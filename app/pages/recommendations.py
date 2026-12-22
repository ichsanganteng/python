"""Halaman Rekomendasi Lowongan: hasil ranking IDSS dengan filter, sorting, pagination, dan export CSV."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import init_state, settings  # noqa: E402
from app.components.job_detail import show_job_detail  # noqa: E402
from app.components.ui import (  # noqa: E402
    RECOMMENDATION_EXPORT_FORMATS,
    RECOMMENDATION_EXPORT_NOTES,
    SheetSpec,
    data_mode_badge,
    export_buttons,
    hero,
    inject_css,
    job_card,
    notes_frame,
    paginate,
    recommendations_dataframe,
    recommendations_export_frames,
    summary_frame,
)
from src.recommendation.ranking import criteria_breakdown  # noqa: E402
from src.recommendation.scoring import CRITERIA_LABELS  # noqa: E402
from src.utils.time_utils import format_wib  # noqa: E402

inject_css()
init_state()
hero("Rekomendasi Lowongan", "Peringkat lowongan berdasarkan TF-IDF, Cosine Similarity, dan Weighted Scoring.")

result = st.session_state.get("pipeline_result")
if result is None or result.ranking is None or not result.ranking.ranked:
    st.info("Belum ada hasil. Lakukan pencarian pada halaman **Pencarian Suara** terlebih dahulu.")
    st.stop()

data_mode_badge(result.data_mode, result.offline_last_scraped)
if result.data_mode == "live":
    if result.live_fallback:
        st.warning("Pencarian live tidak menghasilkan lowongan baru; daftar ini berasal dari dataset tersimpan. "
                   "Rekomendasi produk pada detail lowongan tetap diambil dari sumber online sesuai mode live.")
    else:
        st.caption(f"Live: {result.live_fetched_count} lowongan baru diambil online pada pencarian ini.")
ranking = result.ranking
records = [r.to_record() for r in ranking.ranked]
weights = ranking.active_weights
st.caption("Bobot aktif (dinormalisasi dari kriteria yang Anda sebutkan): " +
           ", ".join(f"{CRITERIA_LABELS[c]} {w * 100:.0f}%" for c, w in weights.items()))
st.caption("Skor relevansi adalah dukungan keputusan, bukan probabilitas diterima bekerja. Bobot dan kategori "
           "merupakan parameter rancangan awal yang dievaluasi, bukan standar baku.")

# ------------------------------------------------------------------ filter & sort
with st.expander("Filter dan urutan", expanded=True):
    f1, f2, f3, f4 = st.columns(4)
    with f1:
        cats = ["Semua"] + sorted({r["category_label"] for r in records})
        f_cat = st.selectbox("Kategori relevansi", cats)
        f_prov = st.selectbox("Provinsi", ["Semua"] + sorted({r["province"] for r in records if r["province"]}))
    with f2:
        f_city = st.selectbox("Kota/Kabupaten", ["Semua"] + sorted({r["city"] for r in records if r["city"]}))
        f_mode = st.selectbox("Mode kerja", ["Semua"] + sorted({r["work_mode"] for r in records if r["work_mode"]}))
    with f3:
        f_type = st.selectbox("Jenis pekerjaan", ["Semua"] + sorted({r["job_type"] for r in records if r["job_type"]}))
        f_src = st.selectbox("Sumber lowongan", ["Semua"] + sorted({r["source"] for r in records if r["source"]}))
    with f4:
        f_salary = st.checkbox("Hanya yang mencantumkan gaji")
        f_min_score = st.slider("Skor minimum (%)", 0, 100, 0, 5)
        sort_by = st.selectbox("Urutkan", ["Skor tertinggi", "Gaji tertinggi", "Terbaru diposting", "Nama perusahaan"])

filtered = records
if f_cat != "Semua":
    filtered = [r for r in filtered if r["category_label"] == f_cat]
if f_prov != "Semua":
    filtered = [r for r in filtered if r["province"] == f_prov]
if f_city != "Semua":
    filtered = [r for r in filtered if r["city"] == f_city]
if f_mode != "Semua":
    filtered = [r for r in filtered if r["work_mode"] == f_mode]
if f_type != "Semua":
    filtered = [r for r in filtered if r["job_type"] == f_type]
if f_src != "Semua":
    filtered = [r for r in filtered if r["source"] == f_src]
if f_salary:
    filtered = [r for r in filtered if r["salary_min"] or r["salary_max"]]
filtered = [r for r in filtered if (r["score_percent"] or 0) >= f_min_score]
if sort_by == "Gaji tertinggi":
    filtered.sort(key=lambda r: (r["salary_max"] or r["salary_min"] or -1), reverse=True)
elif sort_by == "Terbaru diposting":
    filtered.sort(key=lambda r: r["posted_date"] or "", reverse=True)
elif sort_by == "Nama perusahaan":
    filtered.sort(key=lambda r: (r["company_name"] or "").lower())

c1, c2, c3 = st.columns(3)
c1.metric("Kandidat dinilai", ranking.total_candidates)
c2.metric("Lolos filter wajib", len(ranking.ranked))
c3.metric("Ditampilkan setelah filter", len(filtered))
if ranking.excluded_by_filter:
    st.caption(f"{len(ranking.excluded_by_filter)} lowongan dikeluarkan oleh batasan wajib: "
               f"{ranking.excluded_mismatch_count} tidak cocok, {ranking.excluded_unknown_count} datanya tidak diketahui "
               f"(data tidak diketahui tidak dianggap memenuhi syarat wajib).")

df = recommendations_dataframe(filtered)
top_k = int(settings()["recommendation"]["top_k"])
params = result.nlp.to_parameters() if result.nlp else {}
summary = summary_frame([
    ("Perintah pengguna", result.raw_text), ("Mode input", result.input_mode), ("Mode data", result.data_mode),
    ("Data terakhir diambil (offline)", format_wib(result.offline_last_scraped) if result.offline_last_scraped else "-"),
    ("Posisi (NLP)", params.get("job_title")), ("Kota / Provinsi (NLP)", ", ".join(x for x in (params.get("city"), params.get("province")) if x) or None),
    ("Skill (NLP)", ", ".join(params.get("skills") or []) or None), ("Gaji minimum (NLP)", params.get("minimum_salary")),
    ("Jenis / mode kerja (NLP)", ", ".join(x for x in (params.get("employment_type"), params.get("work_mode")) if x) or None),
    ("Kandidat dinilai", ranking.total_candidates), ("Lolos filter wajib", len(ranking.ranked)),
    ("Dikeluarkan filter wajib (tidak cocok / data tidak diketahui)", f"{ranking.excluded_mismatch_count} / {ranking.excluded_unknown_count}"),
    ("Ditampilkan setelah filter halaman", len(filtered)), ("Total waktu pipeline (ms)", result.total_time_ms),
] + [(f"Bobot aktif: {CRITERIA_LABELS[c]}", round(w, 4)) for c, w in weights.items()])
breakdown_rows = []
for r in filtered[:top_k]:
    ranked_obj = next((x for x in ranking.ranked if x.scored.job["job_id"] == r["job_id"]), None)
    if ranked_obj is None:
        continue
    for row in criteria_breakdown(ranked_obj):
        breakdown_rows.append({"Peringkat": r["rank"], "Posisi": r["job_title"], **row})
export_buttons(
    df, "rekomendasi_voicejob", key="dl_rec", report_title="Hasil rekomendasi lowongan VoiceJob AI",
    sheets=[SheetSpec("Ringkasan", summary, title="Ringkasan pencarian dan bobot aktif", autofilter=False),
            SheetSpec("Rekomendasi", recommendations_export_frames(filtered), title="Peringkat lowongan (setelah filter halaman)",
                      formats=RECOMMENDATION_EXPORT_FORMATS),
            SheetSpec(f"Rincian Top-{top_k}", pd.DataFrame(breakdown_rows), title=f"Rincian skor per kriteria Top-{top_k}")],
    notes=notes_frame(RECOMMENDATION_EXPORT_NOTES, [
        "Final Score = Σ (bobot aktif ternormalisasi × skor kriteria 0–1); kriteria yang tidak disebut pengguna dikeluarkan.",
        "Data kriteria yang tidak tersedia pada lowongan memakai skor netral 0,5 dan dicatat pada kolom Belum Diketahui.",
        "Baseline = peringkat TF-IDF + cosine similarity murni untuk query yang sama.",
    ]),
    csv_label="⬇️ Export CSV hasil rekomendasi", xlsx_label="⬇️ Export Excel (.xlsx) laporan rekomendasi")

# ------------------------------------------------------------------ grafik skor top-K
if filtered:
    top = filtered[:top_k]
    comp = []
    for r in top:
        for crit, label in CRITERIA_LABELS.items():
            w = r["active_weights"].get(crit)
            key = {"job_title": "job_score", "skills": "skill_score", "location": "location_score",
                   "experience": "experience_score", "education": "education_score", "salary": "salary_score"}[crit]
            if w and r.get(key) is not None:
                comp.append({"Lowongan": f"#{r['rank']} {r['job_title'][:28]}", "Kriteria": label,
                             "Kontribusi (%)": round(r[key] * w * 100, 1)})
    if comp:
        fig = px.bar(pd.DataFrame(comp), x="Kontribusi (%)", y="Lowongan", color="Kriteria", orientation="h",
                     title=f"Rincian kontribusi skor Top-{len(top)}",
                     color_discrete_sequence=["#1f4e79", "#2e8b57", "#b7791f", "#b23a48", "#6b7280", "#2f6ea5"])
        fig.update_layout(height=max(300, 32 * len(top) + 100), yaxis=dict(autorange="reversed"), margin=dict(t=40))
        st.plotly_chart(fig, width="stretch")

# ------------------------------------------------------------------ daftar kartu
st.subheader("Daftar rekomendasi")
if filtered:
    ranked_jobs = {item.scored.job["job_id"]: item.scored.job for item in ranking.ranked}
    labels = {
        row["job_id"]: f"#{row['rank']} {row['job_title']} · {row['company_name'] or 'Perusahaan tidak dicantumkan'}"
        for row in filtered
    }
    selected = st.selectbox("Pilih lowongan untuk melihat detail", list(labels), index=None,
                            format_func=labels.__getitem__, key=f"job_detail_{result.search_id}")
    if selected is not None:
        show_job_detail(ranked_jobs[selected])
page_items = paginate(filtered, int(settings()["ui"]["page_size"]), key="rec_page")
for rec in page_items:
    job_card(rec)
    ranked_obj = next((r for r in ranking.ranked if r.scored.job["job_id"] == rec["job_id"]), None)
    if ranked_obj is not None:
        with st.expander("Rincian skor per kriteria"):
            st.dataframe(pd.DataFrame(criteria_breakdown(ranked_obj)), width="stretch", hide_index=True)
            st.caption(f"Kelengkapan data kriteria: {ranked_obj.scored.data_completeness:.0%} · "
                       f"Peringkat baseline TF-IDF murni: #{ranked_obj.baseline_rank}")

with st.expander("Tabel lengkap"):
    st.dataframe(df, width="stretch", hide_index=True)
