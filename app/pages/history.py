"""Halaman Riwayat Pencarian: daftar pencarian tersimpan beserta rekomendasi yang pernah diberikan."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import get_repo, init_state  # noqa: E402
from app.components.ui import (  # noqa: E402
    RECOMMENDATION_EXPORT_FORMATS,
    RECOMMENDATION_EXPORT_NOTES,
    SheetSpec,
    export_buttons,
    hero,
    inject_css,
    job_card,
    notes_frame,
    recommendations_export_frames,
)
from src.utils.time_utils import format_wib  # noqa: E402

inject_css()
init_state()
hero("Riwayat Pencarian", "Setiap pencarian, transkripsi, hasil NLP, dan rekomendasi tersimpan di SQLite.")
repo = get_repo()
history = repo.fetch_search_history(limit=200)
if not history:
    st.info("Belum ada riwayat pencarian.")
    st.stop()

rows = []
for h in history:
    rows.append({"ID": h["search_id"], "Waktu (WIB)": format_wib(h["created_at"]), "Mode input": h["input_mode"],
                 "Mode data": h["data_mode"], "Perintah": h["raw_text"], "Intent": h.get("intent"),
                 "Kandidat": h.get("total_candidates"), "Hasil": h.get("total_results"),
                 "Waktu proses (ms)": h.get("processing_time_ms"), "Status": h["status"],
                 "Model STT": h.get("model_name"), "Transkripsi": h.get("transcript")})
df = pd.DataFrame(rows)
hist_export = pd.DataFrame([{**r, "Waktu (WIB)": h["created_at"]} for r, h in zip(rows, history)])
st.dataframe(df, width="stretch", hide_index=True)

st.subheader("Detail pencarian")
sel = st.selectbox("Pilih ID pencarian", [h["search_id"] for h in history],
                   format_func=lambda i: f"#{i} · {next(h['raw_text'] for h in history if h['search_id'] == i)[:70]}")
item = next(h for h in history if h["search_id"] == sel)
c1, c2 = st.columns(2)
with c1:
    st.markdown("**Parameter NLP tersimpan**")
    try:
        st.json(json.loads(item.get("entities_json") or "{}"))
    except json.JSONDecodeError:
        st.caption("Parameter tidak tersedia.")
with c2:
    st.markdown("**Metadata**")
    st.write({"status": item["status"], "error": item.get("error_message"), "sumber": item.get("sources_used"),
              "waktu_proses_ms": item.get("processing_time_ms")})
recs = repo.fetch_recommendations(sel)
for r in recs:
    r["score_percent"] = round((r.get("final_score") or 0) * 100, 1)
    for k in ("matched_skills", "missing_skills", "unknown_fields"):
        if isinstance(r.get(k), str):
            try:
                r[k] = json.loads(r[k])
            except json.JSONDecodeError:
                r[k] = []
export_buttons(
    df, "riwayat_pencarian_voicejob", key="dl_hist", report_title="Riwayat pencarian VoiceJob AI",
    sheets=[SheetSpec("Riwayat", hist_export, title=f"{len(hist_export)} pencarian tersimpan",
                      formats={"Waktu (WIB)": "datetime", "Waktu proses (ms)": "ms"}),
            SheetSpec(f"Rekomendasi #{sel}", recommendations_export_frames(recs),
                      title=f"Rekomendasi tersimpan untuk pencarian #{sel}: {item['raw_text'][:60]}",
                      formats=RECOMMENDATION_EXPORT_FORMATS)],
    notes=notes_frame([("Kandidat / Hasil", "Jumlah lowongan yang dinilai dan yang lolos filter wajib pada pencarian tersebut."),
                       ("Waktu proses (ms)", "Total waktu pipeline (transkripsi bila ada, NLP, scraping/muat data, ranking).")]
                      + RECOMMENDATION_EXPORT_NOTES),
    csv_label="⬇️ Export riwayat CSV", xlsx_label="⬇️ Export Excel (.xlsx) riwayat + rekomendasi terpilih")
st.markdown(f"**Rekomendasi tersimpan ({len(recs)})**")
for r in recs[:10]:
    job_card(r)
