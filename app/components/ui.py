"""Komponen UI bersama untuk halaman Streamlit VoiceJob AI (format Rupiah, WIB, kartu lowongan, badge)."""
from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from src.nlp.dictionaries import REMOTE_GLOBAL_COUNTRY
from src.nlp.salary_parser import format_rupiah
from src.utils.excel_export import SheetSpec, build_workbook, export_file_name, notes_frame, summary_frame  # noqa: F401
from src.utils.time_utils import JAKARTA_TZ, format_date_id, format_wib, to_jakarta

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"

CATEGORY_CLASS = {"Sangat Relevan": "very-relevant", "Relevan": "relevant", "Cukup Relevan": "fair",
                  "Kurang Relevan": "low"}


def inject_css() -> None:
    css_path = ASSETS_DIR / "style.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def hero(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="vj-hero"><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></div>',
                unsafe_allow_html=True)


def metric_card(label: str, value: Any, help_text: str | None = None) -> None:
    note = f'<div class="vj-note">{html.escape(help_text)}</div>' if help_text else ""
    st.markdown(f'<div class="vj-metric"><div class="label">{html.escape(label)}</div>'
                f'<div class="value">{html.escape(str(value))}</div>{note}</div>', unsafe_allow_html=True)


def badge(text: str, kind: str = "neutral") -> str:
    return f'<span class="vj-badge {kind}">{html.escape(str(text))}</span>'


def data_mode_badge(data_mode: str, last_scraped: str | None = None) -> None:
    if data_mode == "offline":
        when = format_wib(last_scraped) if last_scraped else "tidak diketahui"
        st.markdown(badge(f"MODE OFFLINE · data terakhir diambil {when}", "offline"), unsafe_allow_html=True)
    else:
        st.markdown(badge("MODE LIVE SCRAPING", "live"), unsafe_allow_html=True)


def salary_text(job: dict[str, Any]) -> str:
    lo, hi = job.get("salary_min"), job.get("salary_max")
    cur = job.get("currency") or "IDR"
    period = {"month": "/bulan", "year": "/tahun", "day": "/hari", "hour": "/jam"}.get(job.get("salary_period") or "", "")
    if lo is None and hi is None:
        return "Gaji tidak dicantumkan"
    if cur != "IDR":
        fmt = lambda v: f"{cur} {v:,.0f}"  # noqa: E731
    else:
        fmt = format_rupiah
    if lo is not None and hi is not None and lo != hi:
        return f"{fmt(lo)} – {fmt(hi)}{period}"
    return f"{fmt(lo if lo is not None else hi)}{period}"


def location_text(job: dict[str, Any]) -> str:
    if job.get("country") == REMOTE_GLOBAL_COUNTRY:
        return "Remote (internasional)"
    city, prov = job.get("city"), job.get("province")
    if city and prov and city != prov:
        return f"{city}, {prov}"
    return city or prov or "Lokasi tidak dicantumkan"


def job_card(rec: dict[str, Any], show_scores: bool = True) -> None:
    """Kartu rekomendasi: judul, perusahaan, lokasi, gaji, mode kerja, skill, skor, alasan, tautan."""
    title = html.escape(rec.get("job_title") or "-")
    company = html.escape(rec.get("company_name") or "Perusahaan tidak dicantumkan")
    meta = " · ".join(filter(None, [
        html.escape(location_text(rec)), html.escape(rec.get("work_mode") or "Mode kerja tidak diketahui"),
        html.escape(rec.get("job_type") or "Jenis tidak diketahui"), html.escape(salary_text(rec)),
    ]))
    skills_html = ""
    matched = set(rec.get("matched_skills") or [])
    missing = set(rec.get("missing_skills") or [])
    req = rec.get("required_skills") or []
    if isinstance(req, str):
        try:
            req = json.loads(req)
        except json.JSONDecodeError:
            req = [s.strip() for s in req.split(",") if s.strip()]
    for s in list(matched)[:8]:
        skills_html += badge(f"✓ {s}", "skill-ok")
    for s in list(missing)[:8]:
        skills_html += badge(f"✗ {s}", "skill-missing")
    for s in [x for x in req if x not in matched][:8]:
        skills_html += badge(s, "neutral")
    header_right = ""
    if show_scores and rec.get("score_percent") is not None:
        label = rec.get("category_label") or ""
        header_right = (f'<div style="text-align:right"><div class="vj-score">{rec["score_percent"]:.1f}%</div>'
                        f'{badge(label, CATEGORY_CLASS.get(label, "neutral"))}</div>')
    rank_txt = f"#{rec['rank']} " if rec.get("rank") else ""
    reasons = rec.get("reasons") or ([rec["reason"]] if rec.get("reason") else [])
    reason_html = "".join(f"<li>{html.escape(r)}</li>" for r in reasons[:5])
    unknown = rec.get("unknown_fields") or []
    unknown_html = (f'<div class="vj-note">Informasi belum diketahui pada lowongan: {html.escape(", ".join(unknown))}. '
                    f'Skor pada kriteria tersebut memakai nilai netral (bukan skor penuh).</div>' if unknown else "")
    expired_html = badge("Kedaluwarsa / lama", "low") if rec.get("is_expired") else ""
    posted = format_date_id(rec.get("posted_date")) if rec.get("posted_date") else "-"
    st.markdown(
        f'<div class="vj-card"><div style="display:flex;justify-content:space-between;gap:1rem">'
        f'<div><h4>{rank_txt}{title}</h4><div class="meta">{company} · {meta}</div>'
        f'<div class="vj-note">Sumber: {html.escape(rec.get("source") or "-")} · Diposting: {posted} {expired_html}</div>'
        f'<div style="margin-top:.4rem">{skills_html}</div>'
        f'{"<ul class=reason>" + reason_html + "</ul>" if reason_html else ""}{unknown_html}</div>'
        f'{header_right}</div></div>', unsafe_allow_html=True)
    if rec.get("job_url"):
        st.link_button("Buka lowongan di sumber asli ↗", rec["job_url"])


def recommendations_dataframe(records: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for r in records:
        rows.append({
            "Peringkat": r.get("rank"), "Posisi": r.get("job_title"), "Perusahaan": r.get("company_name"),
            "Kota": r.get("city"), "Provinsi": r.get("province"), "Mode Kerja": r.get("work_mode"),
            "Jenis": r.get("job_type"), "Gaji": salary_text(r), "Skor (%)": r.get("score_percent"),
            "Kategori": r.get("category_label"), "Skor Posisi": r.get("job_score"), "Skor Skill": r.get("skill_score"),
            "Skor Lokasi": r.get("location_score"), "Skor Pengalaman": r.get("experience_score"),
            "Skor Pendidikan": r.get("education_score"), "Skor Gaji": r.get("salary_score"),
            "Skill Cocok": ", ".join(r.get("matched_skills") or []), "Skill Belum": ", ".join(r.get("missing_skills") or []),
            "Belum Diketahui": ", ".join(r.get("unknown_fields") or []), "Peringkat Baseline TF-IDF": r.get("baseline_rank"),
            "Alasan": r.get("reason"), "Sumber": r.get("source"), "URL": r.get("job_url"),
        })
    return pd.DataFrame(rows)


def jobs_dataframe(jobs: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for j in jobs:
        rows.append({
            "ID": j.get("job_id"), "Posisi": j.get("job_title"), "Perusahaan": j.get("company_name"),
            "Kategori": j.get("category"), "Provinsi": j.get("province"), "Kota/Kabupaten": j.get("city"),
            "Jenis": j.get("job_type"), "Mode Kerja": j.get("work_mode"), "Pendidikan": j.get("education_level"),
            "Pengalaman": j.get("experience_level"), "Gaji": salary_text(j),
            "Skill": ", ".join(j.get("required_skills") or []) if isinstance(j.get("required_skills"), list) else j.get("required_skills"),
            "Diposting": format_date_id(j.get("posted_date")), "Kedaluwarsa": "Ya" if j.get("is_expired") else "Tidak",
            "Sumber": j.get("source"), "Diambil (WIB)": format_wib(j.get("scraped_at")), "URL": j.get("job_url"),
        })
    return pd.DataFrame(rows)


def csv_download(df: pd.DataFrame, label: str, file_name: str, key: str) -> None:
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name=file_name, mime="text/csv", key=key)


def xlsx_download(data: bytes, label: str, file_name: str, key: str) -> None:
    st.download_button(label, data, file_name=file_name, mime=XLSX_MIME, key=key)


def export_buttons(csv_df: pd.DataFrame, base_name: str, key: str, report_title: str, sheets: list[SheetSpec],
                   notes: pd.DataFrame | None = None, csv_label: str = "⬇️ Download CSV",
                   xlsx_label: str = "⬇️ Download Excel (.xlsx)") -> None:
    """Dua tombol berdampingan: CSV (data mentah/pertukaran) dan Excel (laporan terformat, beberapa worksheet)."""
    c1, c2 = st.columns(2)
    with c1:
        csv_download(csv_df, csv_label, export_file_name(base_name, "csv"), key=f"{key}_csv")
    with c2:
        # Workbook disusun hanya saat tombol diklik (data berupa callable, Streamlit >= 1.44) sehingga rerun halaman
        # tidak terbebani (682 lowongan ≈ 1 detik). VOICEJOB_EXPORT_EAGER=1 memaksa penyusunan saat render (pengujian).
        def _build() -> bytes:
            return build_workbook(report_title, sheets, notes=notes)

        try:
            data = _build() if os.environ.get("VOICEJOB_EXPORT_EAGER") == "1" else _build
            xlsx_download(data, xlsx_label, export_file_name(base_name, "xlsx"), key=f"{key}_xlsx")
        except Exception as exc:  # ekspor tidak boleh menjatuhkan halaman
            st.error(f"Gagal menyusun file Excel: {exc.__class__.__name__}: {exc}")


def _wib_naive(value: Any):
    dt = to_jakarta(value) if value else None
    return dt.replace(tzinfo=None) if dt else None


def jobs_export_dataframe(jobs: list[dict[str, Any]]) -> pd.DataFrame:
    """Versi ekspor Excel dari dataset lowongan: angka tetap numerik, tanggal bertipe tanggal (bukan teks)."""
    rows = []
    for j in jobs:
        skills = j.get("required_skills")
        rows.append({
            "ID": j.get("job_id"), "Posisi": j.get("job_title"), "Perusahaan": j.get("company_name"),
            "Industri": j.get("company_industry"), "Kategori": j.get("category"), "Provinsi": j.get("province"),
            "Kota/Kabupaten": j.get("city"), "Negara/Cakupan": j.get("country"), "Jenis": j.get("job_type"),
            "Mode Kerja": j.get("work_mode"), "Pendidikan": j.get("education_level"), "Pengalaman": j.get("experience_level"),
            "Tahun Pengalaman": j.get("years_of_experience"), "Gaji Min": j.get("salary_min"), "Gaji Maks": j.get("salary_max"),
            "Mata Uang": j.get("currency"), "Periode Gaji": j.get("salary_period"),
            "Skill": ", ".join(skills) if isinstance(skills, list) else skills,
            "Diposting": j.get("posted_date"), "Batas Lamaran": j.get("expired_date"),
            "Kedaluwarsa": bool(j.get("is_expired")), "Sumber": j.get("source"), "Kata Kunci Scraping": j.get("search_keyword"),
            "Diambil (WIB)": _wib_naive(j.get("scraped_at")), "URL": j.get("job_url"),
        })
    return pd.DataFrame(rows)


JOBS_EXPORT_FORMATS = {"Tahun Pengalaman": "float1", "Gaji Min": "money", "Gaji Maks": "money", "Diposting": "date",
                       "Batas Lamaran": "date", "Diambil (WIB)": "datetime"}
JOBS_EXPORT_NOTES = [
    ("ID", "Identitas lowongan: <sumber>-<id sumber>."),
    ("Negara/Cakupan", "Indonesia, atau 'Remote Worldwide' untuk lowongan remote internasional (Remotive) yang terbuka bagi pelamar Indonesia."),
    ("Gaji Min / Gaji Maks", "Nominal apa adanya dari sumber dalam Mata Uang dan Periode Gaji yang tertera; tidak dikonversi."),
    ("Kedaluwarsa", "Ya bila batas lamaran sudah lewat atau lowongan diposting lebih dari 180 hari tanpa batas lamaran (dihitung per hari ekspor)."),
    ("Skill", "Gabungan skill yang dicantumkan sumber dan yang terdeteksi kamus dari deskripsi/kualifikasi."),
    ("Diambil (WIB)", "Waktu scraping dalam zona Asia/Jakarta."),
]


def recommendations_export_frames(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Tabel rekomendasi untuk Excel: skor sebagai angka 0–100 (diformat persen), gaji numerik."""
    rows = []
    for r in records:
        rows.append({
            "Peringkat": r.get("rank"), "Posisi": r.get("job_title"), "Perusahaan": r.get("company_name"),
            "Kota": r.get("city"), "Provinsi": r.get("province"), "Negara/Cakupan": r.get("country"),
            "Mode Kerja": r.get("work_mode"), "Jenis": r.get("job_type"), "Gaji Min": r.get("salary_min"),
            "Gaji Maks": r.get("salary_max"), "Mata Uang": r.get("currency"), "Periode Gaji": r.get("salary_period"),
            "Skor Akhir (%)": r.get("score_percent"), "Kategori Relevansi": r.get("category_label"),
            "Skor Posisi": r.get("job_score"), "Skor Skill": r.get("skill_score"), "Skor Lokasi": r.get("location_score"),
            "Skor Pengalaman": r.get("experience_score"), "Skor Pendidikan": r.get("education_score"),
            "Skor Gaji": r.get("salary_score"), "Kelengkapan Data Kriteria": r.get("data_completeness"),
            "Skill Cocok": ", ".join(r.get("matched_skills") or []), "Skill Belum": ", ".join(r.get("missing_skills") or []),
            "Belum Diketahui": ", ".join(r.get("unknown_fields") or []), "Peringkat Baseline TF-IDF": r.get("baseline_rank"),
            "Skor Baseline TF-IDF": r.get("baseline_score"), "Alasan": r.get("reason"), "Diposting": r.get("posted_date"),
            "Sumber": r.get("source"), "URL": r.get("job_url"),
        })
    return pd.DataFrame(rows)


RECOMMENDATION_EXPORT_FORMATS = {"Skor Akhir (%)": "percent100", "Skor Posisi": "float", "Skor Skill": "float",
                                 "Skor Lokasi": "float", "Skor Pengalaman": "float", "Skor Pendidikan": "float",
                                 "Skor Gaji": "float", "Kelengkapan Data Kriteria": "percent", "Skor Baseline TF-IDF": "float",
                                 "Gaji Min": "money", "Gaji Maks": "money", "Diposting": "date"}
RECOMMENDATION_EXPORT_NOTES = [
    ("Skor Akhir (%)", "Σ (bobot aktif ternormalisasi × skor kriteria 0–1) × 100. Dukungan keputusan, bukan probabilitas diterima."),
    ("Skor Posisi", "Gabungan kecocokan frasa judul, token overlap, dan TF-IDF + cosine similarity (0–1)."),
    ("Skor Skill", "Proporsi skill yang disebut pengguna dan ditemukan pada lowongan."),
    ("Skor Lokasi", "1,0 kota sama/remote sesuai; 0,85 Jabodetabek; 0,7 satu provinsi atau remote internasional; 0 berbeda."),
    ("Skor Pengalaman / Pendidikan / Gaji", "0–1; 0,5 (netral) bila data lowongan tidak diketahui, dicatat pada kolom Belum Diketahui."),
    ("Kelengkapan Data Kriteria", "Proporsi kriteria aktif yang datanya tersedia pada lowongan."),
    ("Kategori Relevansi", "≥85% Sangat Relevan; 70–84% Relevan; 50–69% Cukup Relevan; <50% Kurang Relevan (parameter rancangan awal)."),
    ("Peringkat Baseline TF-IDF", "Peringkat lowongan yang sama bila hanya memakai TF-IDF + cosine tanpa pembobotan kriteria."),
]


def paginate(items: list[Any], page_size: int, key: str) -> list[Any]:
    total = len(items)
    pages = max(1, (total + page_size - 1) // page_size)
    col1, col2 = st.columns([1, 3])
    with col1:
        page = st.number_input("Halaman", min_value=1, max_value=pages, value=1, step=1, key=key)
    with col2:
        st.caption(f"Menampilkan {min(total, (page - 1) * page_size + 1)}–{min(total, page * page_size)} dari {total} data")
    return items[(page - 1) * page_size: page * page_size]


def stage_table(stages: list[Any]) -> pd.DataFrame:
    names = {"speech_recognition": "Speech Recognition", "nlp": "NLP", "web_scraping": "Web Scraping",
             "save_raw": "Simpan raw", "data_cleaning": "Data Cleaning", "save_cleaned": "Simpan cleaned + SQLite",
             "load_offline": "Muat dataset offline", "recommendation": "Rekomendasi & ranking"}
    return pd.DataFrame([{"Tahap": names.get(s.stage, s.stage), "Durasi (ms)": s.duration_ms, "Status": s.status}
                         for s in stages])
