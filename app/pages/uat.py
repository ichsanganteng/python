"""Halaman Pengujian UAT: instrumen kuesioner Likert 1-5, rekapitulasi, persentase kelayakan, grafik, export."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import get_repo, init_state  # noqa: E402
from app.components.ui import SheetSpec, export_buttons, hero, inject_css, notes_frame, summary_frame  # noqa: E402

inject_css()
init_state()
hero("Pengujian UAT (User Acceptance Testing)", "Target 5–10 responden di luar kelompok. Identitas responden anonim "
                                                "(kode R01, R02, …). Jawaban disimpan apa adanya ke SQLite.")
repo = get_repo()

QUESTIONS = [
    ("q1_kemudahan", "Aplikasi mudah digunakan."),
    ("q2_kejelasan", "Antarmuka dan informasi yang ditampilkan jelas."),
    ("q3_suara", "Pengenalan suara mengubah ucapan saya menjadi teks dengan tepat."),
    ("q4_ekstraksi", "Aplikasi memahami maksud perintah saya (posisi, lokasi, skill, gaji) dengan tepat."),
    ("q5_relevansi", "Rekomendasi lowongan yang diberikan relevan dengan kebutuhan saya."),
    ("q6_kecepatan", "Kecepatan pemrosesan dapat diterima."),
    ("q7_kelengkapan", "Informasi lowongan (perusahaan, lokasi, gaji, skill, alasan) cukup lengkap."),
    ("q8_manfaat", "Aplikasi bermanfaat untuk membantu mencari pekerjaan."),
    ("q9_kepuasan", "Secara keseluruhan saya puas dengan aplikasi ini."),
    ("q10_gunakan_lagi", "Saya ingin menggunakan aplikasi ini kembali."),
]
LIKERT = {1: "1 - Sangat tidak setuju", 2: "2 - Tidak setuju", 3: "3 - Netral", 4: "4 - Setuju", 5: "5 - Sangat setuju"}
TASKS = [
    "T1. Ucapkan perintah pencarian lowongan dengan posisi dan lokasi (contoh: “Carikan lowongan admin di Bandung”).",
    "T2. Periksa hasil transkripsi dan hasil ekstraksi NLP; koreksi jika perlu.",
    "T3. Jalankan pencarian, buka halaman Rekomendasi, dan periksa alasan rekomendasi pada 3 lowongan teratas.",
    "T4. Gunakan filter (provinsi/mode kerja) dan export CSV.",
    "T5. Buka tautan lowongan asli dari salah satu rekomendasi.",
]

tab_form, tab_recap = st.tabs(["Form kuesioner", "Rekapitulasi & hasil"])
with tab_form:
    st.markdown("**Skenario tugas responden**")
    for t in TASKS:
        st.markdown(f"- {t}")
    with st.form("uat_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        code = c1.text_input("Kode responden (anonim)", value=f"R{len(repo.fetch_uat_responses()) + 1:02d}")
        group = c2.selectbox("Kelompok responden", ["Mahasiswa tingkat akhir", "Fresh graduate", "Pencari kerja",
                                                    "Profesional", "Lainnya"])
        tasks_done = c3.slider("Jumlah tugas selesai (dari 5)", 0, 5, 5)
        consent = st.checkbox("Responden menyetujui jawabannya dipakai untuk laporan UAT (tanpa identitas pribadi).")
        answers = {}
        for key, q in QUESTIONS:
            answers[key] = st.radio(q, list(LIKERT), index=None, format_func=lambda v: LIKERT[v], horizontal=True, key=f"uat_{key}")
        suggestions = st.text_area("Saran / masukan pengguna")
        submitted = st.form_submit_button("Simpan jawaban", type="primary")
    if submitted:
        if not consent:
            st.error("Persetujuan responden wajib dicentang.")
        elif any(v is None for v in answers.values()):
            st.error("Seluruh pernyataan harus dijawab.")
        elif not code.strip():
            st.error("Kode responden wajib diisi.")
        else:
            try:
                repo.insert_uat_response(respondent_code=code.strip(), respondent_group=group, consent=True,
                                         tasks_completed=tasks_done, suggestions=suggestions.strip() or None, **answers)
                st.success(f"Jawaban responden {code} tersimpan.")
                from src.utils import db_sync

                db_sync.schedule_upload()  # no-op kecuali cadangan ke Hugging Face Dataset diaktifkan (hosting)
            except sqlite3.IntegrityError:
                st.error("Kode responden sudah dipakai. Gunakan kode lain.")

with tab_recap:
    rows = repo.fetch_uat_responses()
    if not rows:
        st.info("Belum ada responden. Status UAT: **Belum diuji**.")
        st.stop()
    df = pd.DataFrame(rows)
    qcols = [k for k, _ in QUESTIONS]
    total_actual = int(df[qcols].sum().sum())
    total_max = 5 * len(qcols) * len(df)
    pct = 100.0 * total_actual / total_max if total_max else 0.0
    label = ("Sangat Layak" if pct >= 85 else "Layak" if pct >= 70 else "Cukup Layak" if pct >= 55 else "Kurang Layak")
    c = st.columns(4)
    c[0].metric("Responden", len(df))
    c[1].metric("Total skor aktual", total_actual)
    c[2].metric("Total skor maksimal", total_max)
    c[3].metric("Persentase kelayakan", f"{pct:.1f}%", help="Total Skor Aktual / Total Skor Maksimal × 100%")
    st.caption(f"Interpretasi awal (rancangan, mengikuti kategori skor aplikasi): **{label}**. "
               f"Rumus: Persentase Kelayakan = {total_actual} / {total_max} × 100%.")
    if len(df) < 5:
        st.warning(f"Jumlah responden ({len(df)}) belum memenuhi target minimal 5 responden di luar kelompok.")
    per_q = pd.DataFrame({"Aspek": [q for _, q in QUESTIONS], "Rata-rata": [round(df[k].mean(), 2) for k in qcols],
                          "Persentase (%)": [round(df[k].mean() / 5 * 100, 1) for k in qcols]})
    st.dataframe(per_q, width="stretch", hide_index=True)
    fig = px.bar(per_q, x="Persentase (%)", y="Aspek", orientation="h", text="Rata-rata", title="Skor rata-rata per aspek",
                 color_discrete_sequence=["#1f4e79"])
    fig.update_layout(yaxis=dict(autorange="reversed"), height=420, xaxis_range=[0, 100])
    st.plotly_chart(fig, width="stretch")
    dist = df[qcols].melt(var_name="Pertanyaan", value_name="Skor").groupby(["Pertanyaan", "Skor"]).size().reset_index(name="n")
    st.plotly_chart(px.bar(dist, x="Pertanyaan", y="n", color="Skor", barmode="stack", title="Distribusi jawaban Likert",
                           color_discrete_sequence=px.colors.sequential.Blues), width="stretch")
    st.markdown("**Saran pengguna dan rencana tindak lanjut**")
    sug = df[["respondent_code", "respondent_group", "suggestions"]].rename(
        columns={"respondent_code": "Kode", "respondent_group": "Kelompok", "suggestions": "Saran"})
    sug["Tindak lanjut (diisi tim)"] = ""
    st.dataframe(sug, width="stretch", hide_index=True)
    export = df.drop(columns=["response_id"]).rename(columns={"respondent_code": "kode_responden"})
    uat_summary = summary_frame([
        ("Jumlah responden", len(df)), ("Jumlah pernyataan", len(qcols)), ("Skala", "Likert 1–5 (1 Sangat tidak setuju … 5 Sangat setuju)"),
        ("Total skor aktual", total_actual), ("Total skor maksimal", total_max), ("Persentase kelayakan", pct / 100.0),
        ("Interpretasi awal", label), ("Rumus", "Persentase Kelayakan = Total Skor Aktual / Total Skor Maksimal × 100%"),
        ("Target minimal responden", "5–10 responden di luar kelompok"),
    ] + [(f"Responden kelompok: {g}", int(n)) for g, n in df["respondent_group"].value_counts().items()])
    per_q_export = per_q.copy()
    per_q_export["Kode"] = qcols
    per_q_export = per_q_export[["Kode", "Aspek", "Rata-rata", "Persentase (%)"]]
    answers_export = export.rename(columns={**{k: f"{k} ({q[:40]}…)" if len(q) > 40 else f"{k} ({q})" for k, q in QUESTIONS},
                                            "respondent_group": "kelompok_responden", "consent": "persetujuan",
                                            "tasks_completed": "tugas_selesai", "suggestions": "saran", "created_at": "waktu_isi (WIB)"})
    export_buttons(
        export, "rekap_uat_voicejob", key="dl_uat", report_title="Rekapitulasi UAT VoiceJob AI",
        sheets=[SheetSpec("Ringkasan", uat_summary, title="Ringkasan hasil UAT", autofilter=False,
                          formats={}),
                SheetSpec("Per Aspek", per_q_export, title="Skor rata-rata per pernyataan", formats={"Rata-rata": "float2", "Persentase (%)": "percent100"}),
                SheetSpec("Jawaban Responden", answers_export, title="Jawaban mentah per responden (anonim)",
                          formats={"waktu_isi (WIB)": "datetime"}),
                SheetSpec("Saran", sug, title="Saran pengguna dan rencana tindak lanjut (kolom tindak lanjut diisi tim)")],
        notes=notes_frame([(k, q) for k, q in QUESTIONS] + [
            ("persetujuan", "1 = responden menyetujui jawabannya dipakai untuk laporan tanpa identitas pribadi."),
            ("tugas_selesai", "Jumlah skenario tugas (T1–T5) yang berhasil diselesaikan responden."),
        ], ["Persentase kelayakan = total skor aktual / (5 × jumlah pernyataan × jumlah responden) × 100%.",
            "Interpretasi: ≥85% Sangat Layak; 70–84% Layak; 55–69% Cukup Layak; <55% Kurang Layak (rancangan awal)."]),
        csv_label="⬇️ Export rekap UAT (CSV)", xlsx_label="⬇️ Export laporan UAT (Excel .xlsx)")
    with st.expander("Hapus jawaban (koreksi input)"):
        target = st.selectbox("Kode responden", df["respondent_code"].tolist())
        if st.button("Hapus", type="secondary"):
            repo.delete_uat_response(target)
            st.rerun()
