"""Halaman Database Lowongan: penelusuran dataset SQLite dengan filter lengkap, export CSV, dan scraper manual."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import get_repo, init_state, settings  # noqa: E402
from app.components.ui import (  # noqa: E402
    JOBS_EXPORT_FORMATS,
    JOBS_EXPORT_NOTES,
    SheetSpec,
    export_buttons,
    hero,
    inject_css,
    jobs_dataframe,
    jobs_export_dataframe,
    notes_frame,
    paginate,
    summary_frame,
)
from src.database.connection import relative_db_path  # noqa: E402
from src.pipeline.orchestrator import ADAPTERS  # noqa: E402
from src.scraper.base_scraper import scraping_log_fields  # noqa: E402
from src.scraper.data_cleaner import clean_records  # noqa: E402
from src.scraper.exporter import load_cleaned, load_raw, save_cleaned, save_quality_report, save_raw  # noqa: E402
from src.scraper.exporter import CLEAN_BASENAME, RAW_BASENAME  # noqa: E402
from src.config import get_path  # noqa: E402

inject_css()
init_state()
hero("Database Lowongan", f"Dataset bersih tersimpan di SQLite ({relative_db_path()}) serta data/cleaned (CSV/JSON).")
repo = get_repo()

# ------------------------------------------------------------------ scraper manual
with st.expander("Jalankan scraper (menambah dataset)", expanded=repo.count_jobs() == 0):
    st.caption("Mengambil data dari sumber yang diizinkan robots.txt dengan rate limit dan retry terbatas. "
               "Hasil mentah disimpan ke data/raw, hasil bersih ke data/cleaned dan SQLite.")
    kw = st.text_input("Kata kunci (pisahkan dengan koma)", "programmer, data analyst, admin")
    cols = st.columns(3)
    srcs = cols[0].multiselect("Sumber", sorted(ADAPTERS), default=list(settings()["scraper"]["default_sources"]), key="db_src")
    pages = cols[1].number_input("Halaman per sumber", 1, 5, 2, key="db_pages")
    if cols[2].button("Mulai scraping", type="primary"):
        keywords = [k.strip() for k in kw.split(",") if k.strip()]
        raw_all, logs = [], []
        prog = st.progress(0.0)
        total = max(1, len(srcs) * len(keywords))
        done = 0
        for s in srcs:
            adapter = ADAPTERS[s](max_pages=int(pages))
            for k in keywords:
                res = adapter.search(k, progress=lambda m: prog.progress(min(0.95, done / total), text=m))
                repo.insert_scraping_log(**scraping_log_fields(res))
                logs.append({"Sumber": s, "Kata kunci": k, "Status": res.status, "Record": len(res.records),
                             "Halaman OK": f"{res.pages_success}/{res.pages_requested}",
                             "Rata-rata respons (ms)": res.avg_response_ms, "Pesan": res.error_message})
                raw_all.extend(res.records)
                done += 1
        prog.progress(1.0, text="Membersihkan data…")
        st.dataframe(pd.DataFrame(logs), width="stretch", hide_index=True)
        if raw_all:
            save_raw(raw_all)
            cleaned, report = clean_records(raw_all)
            save_quality_report(report.to_dict())
            save_cleaned(cleaned)
            n = repo.upsert_jobs(cleaned, data_mode="live")
            from src.utils import db_sync

            db_sync.schedule_upload()
            st.success(f"{n} lowongan bersih disimpan. Raw {report.raw_count} → valid {report.valid_count}, "
                       f"duplikat {report.duplicate_count}, tidak valid {report.invalid_count}, bersih {report.cleaned_count}.")
            st.json(report.completeness_pct)
            st.rerun()
        else:
            st.error("Tidak ada data yang berhasil diambil. Periksa koneksi atau lihat log.")

# ------------------------------------------------------------------ filter
st.subheader("Filter")
c1, c2, c3, c4 = st.columns(4)
with c1:
    f_kw = st.text_input("Posisi / kata kunci")
    f_prov = st.selectbox("Provinsi", ["Semua"] + repo.distinct_values("province"))
    f_city = st.selectbox("Kota/Kabupaten", ["Semua"] + repo.distinct_values("city"))
with c2:
    f_cat = st.selectbox("Kategori pekerjaan", ["Semua"] + repo.distinct_values("category"))
    f_edu = st.selectbox("Tingkat pendidikan", ["Semua"] + repo.distinct_values("education_level"))
    f_exp = st.selectbox("Pengalaman kerja", ["Semua"] + repo.distinct_values("experience_level"))
with c3:
    f_type = st.selectbox("Jenis pekerjaan", ["Semua"] + repo.distinct_values("job_type"))
    f_mode = st.selectbox("Remote / Hybrid / On-site", ["Semua"] + repo.distinct_values("work_mode"))
    f_src = st.selectbox("Sumber lowongan", ["Semua"] + repo.distinct_values("source"))
with c4:
    f_sal = st.number_input("Gaji minimum (Rp)", min_value=0, step=500_000, value=0)
    f_date = st.date_input("Diposting setelah", value=None, format="DD/MM/YYYY")
    f_exp_flag = st.checkbox("Sembunyikan kedaluwarsa", value=False)
    sort = st.selectbox("Urutkan", ["Terbaru", "Posisi A-Z", "Gaji tertinggi", "Perusahaan A-Z"])

jobs = repo.fetch_jobs(
    keyword=f_kw or None, province=None if f_prov == "Semua" else f_prov, city=None if f_city == "Semua" else f_city,
    category=None if f_cat == "Semua" else f_cat, source=None if f_src == "Semua" else f_src,
    job_type=None if f_type == "Semua" else f_type, work_mode=None if f_mode == "Semua" else f_mode,
    education_level=None if f_edu == "Semua" else f_edu, experience_level=None if f_exp == "Semua" else f_exp,
    min_salary=f_sal or None, posted_after=f_date.isoformat() if f_date else None, include_expired=not f_exp_flag,
)
if sort == "Posisi A-Z":
    jobs.sort(key=lambda j: (j.get("job_title") or "").lower())
elif sort == "Gaji tertinggi":
    jobs.sort(key=lambda j: (j.get("salary_max") or j.get("salary_min") or -1), reverse=True)
elif sort == "Perusahaan A-Z":
    jobs.sort(key=lambda j: (j.get("company_name") or "").lower())

status = repo.count_jobs_by_status()
st.caption(f"{len(jobs)} lowongan cocok dari total {status['total']} di database "
           f"({status['active']} aktif, {status['expired']} kedaluwarsa per hari ini).")
df = jobs_dataframe(jobs)
filter_summary = summary_frame([
    ("Kata kunci", f_kw or "-"), ("Provinsi", f_prov), ("Kota/Kabupaten", f_city), ("Kategori", f_cat),
    ("Pendidikan", f_edu), ("Pengalaman", f_exp), ("Jenis pekerjaan", f_type), ("Mode kerja", f_mode),
    ("Sumber", f_src), ("Gaji minimum (Rp)", f_sal or None), ("Diposting setelah", f_date.isoformat() if f_date else "-"),
    ("Sembunyikan kedaluwarsa", "Ya" if f_exp_flag else "Tidak"), ("Urutan", sort),
    ("Jumlah lowongan hasil filter", len(jobs)), ("Total lowongan di database", status["total"]),
    ("Aktif per hari ini", status["active"]), ("Kedaluwarsa per hari ini", status["expired"]),
])
export_buttons(
    df, "database_lowongan_voicejob", key="dl_jobs", report_title="Database lowongan VoiceJob AI (hasil filter)",
    sheets=[SheetSpec("Lowongan", jobs_export_dataframe(jobs), title="Lowongan sesuai filter", formats=JOBS_EXPORT_FORMATS,
                      notes=[f"{len(jobs)} lowongan; filter dan urutan tercantum pada lembar Ringkasan."]),
            SheetSpec("Ringkasan", filter_summary, title="Filter yang diterapkan", autofilter=False)],
    notes=notes_frame(JOBS_EXPORT_NOTES, ["Sumber data: tabel jobs SQLite (dataset bersih) pada saat ekspor."]),
    csv_label="⬇️ Export CSV (hasil filter)", xlsx_label="⬇️ Export Excel (.xlsx) hasil filter")
page_items = paginate(jobs, 25, key="db_page")
st.dataframe(jobs_dataframe(page_items), width="stretch", hide_index=True,
             column_config={"URL": st.column_config.LinkColumn("URL")})

with st.expander("Ekspor dataset lengkap: raw, cleaned, dan laporan kualitas"):
    st.caption("Raw = hasil scraping apa adanya (data/raw); Cleaned = hasil pembersihan/normalisasi yang tersimpan di "
               "SQLite dan data/cleaned. File CSV/JSON asli tetap tersedia di folder data/.")
    if st.checkbox("Siapkan file ekspor dataset lengkap", key="prep_full_export"):
        raw_records = load_raw()
        all_jobs = repo.fetch_jobs(include_expired=True)
        quality_path = get_path("cleaned_dir") / "data_quality_report.json"
        quality_rows = []
        try:
            import json as _json

            history = _json.loads(quality_path.read_text(encoding="utf-8")) if quality_path.exists() else []
            for h in history:
                row = {k: v for k, v in h.items() if k not in ("completeness_pct", "invalid_reasons")}
                row.update({f"lengkap_{k} (%)": v for k, v in (h.get("completeness_pct") or {}).items()})
                row["alasan_tidak_valid"] = ", ".join(f"{k}: {v}" for k, v in (h.get("invalid_reasons") or {}).items())
                quality_rows.append(row)
        except (ValueError, OSError):
            quality_rows = []
        raw_df = pd.DataFrame(raw_records)
        export_buttons(
            raw_df, "dataset_lengkap_voicejob", key="dl_full", report_title="Dataset scraping VoiceJob AI (raw & cleaned)",
            sheets=[SheetSpec("Cleaned (SQLite)", jobs_export_dataframe(all_jobs), title="Dataset bersih (seluruh lowongan tersimpan)",
                              formats=JOBS_EXPORT_FORMATS),
                    SheetSpec("Raw (data-raw)", raw_df, title="Dataset mentah hasil scraping (belum dinormalisasi)",
                              formats={"scraped_at": "datetime"}),
                    SheetSpec("Laporan kualitas", pd.DataFrame(quality_rows), title="Riwayat laporan kualitas data (per eksekusi cleaning)",
                              formats={"generated_at": "datetime", "processing_time_ms": "ms"})],
            notes=notes_frame(JOBS_EXPORT_NOTES + [
                ("Raw: kolom *_raw", "Nilai asli dari sumber sebelum normalisasi (teks apa adanya)."),
                ("Laporan kualitas", "raw_count, valid_count, duplicate_count, invalid_count, cleaned_count per eksekusi; lengkap_* = persentase atribut terisi."),
            ]),
            csv_label="⬇️ CSV raw (seluruh record)", xlsx_label="⬇️ Excel (.xlsx) raw + cleaned + kualitas")
        c1, c2 = st.columns(2)
        for col, base, label in ((c1, RAW_BASENAME, "CSV raw asli (data/raw)"), (c2, CLEAN_BASENAME, "CSV cleaned asli (data/cleaned)")):
            p = get_path("raw_dir" if base == RAW_BASENAME else "cleaned_dir") / f"{base}.csv"
            if p.exists():
                col.download_button(f"⬇️ {label}", p.read_bytes(), file_name=p.name, mime="text/csv", key=f"dl_file_{base}")

with st.expander("Log scraping terakhir"):
    logs = repo.fetch_scraping_logs(limit=200)
    if logs:
        logs_df = pd.DataFrame(logs)
        st.dataframe(logs_df.head(50), width="stretch", hide_index=True)
        export_buttons(
            logs_df, "log_scraping_voicejob", key="dl_logs", report_title="Log scraping VoiceJob AI",
            sheets=[SheetSpec("Log scraping", logs_df, title=f"{len(logs_df)} eksekusi scraping terakhir",
                              formats={"started_at": "datetime", "finished_at": "datetime", "avg_response_ms": "ms"})],
            notes=notes_frame([
                ("pages_requested / pages_success", "Halaman daftar yang diminta dan berhasil diparsing (parsing success rate = success/requested)."),
                ("records_parsed", "Record yang berhasil diparsing dari sumber pada eksekusi tersebut."),
                ("records_valid / duplicate / invalid", "Hasil validasi cleaner pada record eksekusi tersebut."),
                ("avg_response_ms", "Rata-rata waktu respons HTTP sumber."),
                ("structure_warning", "1 bila struktur HTML/JSON sumber terdeteksi berubah."),
            ]))
    else:
        st.caption("Belum ada log scraping.")
