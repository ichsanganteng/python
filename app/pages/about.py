"""Halaman Tentang Aplikasi: arsitektur, sumber data, etika, keterbatasan, dan tim."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from app.components.state import init_state, settings  # noqa: E402
from app.components.ui import hero, inject_css  # noqa: E402
from src.config import load_weights  # noqa: E402
from src.database.connection import DEFAULT_SOURCES  # noqa: E402

inject_css()
init_state()
cfg = settings()
hero("Tentang VoiceJob AI", "Perancangan Intelligent Decision Support System untuk Rekomendasi Lowongan Kerja di "
                            "Indonesia Berbasis Speech Recognition dan NLP dengan Integrasi Web Scraping.")

st.markdown(f"""
**Versi** {cfg['app']['version']} · **Jalur studi kasus** Jalur 4 (Tema Mandiri) · **Mata kuliah** Kecerdasan Buatan (PJBL)

VoiceJob AI membantu mahasiswa tingkat akhir, fresh graduate, pencari kerja, dan profesional menemukan lowongan di
Indonesia melalui perintah suara. Sistem hanya memberikan **dukungan keputusan**; keputusan akhir tetap pada pengguna.
""")

st.subheader("Arsitektur end-to-end pipeline")
st.graphviz_chart("""
digraph G {
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#e8f0f8", color="#1f4e79", fontname="Helvetica"];
  A [label="Input suara\\n(mikrofon / unggah / teks)"];
  B [label="Speech Recognition\\nFaster-Whisper (CPU, id)"];
  C [label="NLP\\nnormalisasi, intent,\\nentitas, gaji, lokasi"];
  D [label="Web Scraping\\nKalibrr, LokerIndonesia, Dealls,\\nKarirhub, Jooble/Remotive API\\n(rate limit, retry)"];
  E [label="Data Cleaning\\ndedup, normalisasi,\\nvalidasi Indonesia"];
  F [label="SQLite + CSV/JSON\\nraw & cleaned", fillcolor="#fef3c7"];
  G [label="Recommendation Engine\\nTF-IDF + Cosine +\\nWeighted Scoring"];
  H [label="IDSS Ranking\\nskor, kategori, alasan"];
  I [label="Dashboard Streamlit", fillcolor="#dcfce7"];
  A -> B -> C -> D -> E -> F -> G -> H -> I; C -> F; H -> F;
}
""")

st.subheader("Sumber data dan kepatuhan")
for code, name, url, allowed, note in DEFAULT_SOURCES:
    st.markdown(f"- **{name}** ({url}) — robots.txt diizinkan: {'ya' if allowed else 'tidak'}. {note}")
st.caption("Karirhub Kemnaker dibaca dari halaman daftar terbaru + detail (pencarian situs memakai /api/ yang dilarang robots); "
           "Remotive hanya lewat API resmi dengan atribusi dan cache 6 jam, hanya lowongan Worldwide/Asia yang disimpan "
           "(negara 'Remote Worldwide'). Arbeitnow (0 lowongan relevan Indonesia) dan Adzuna (butuh API key, tanpa cakupan "
           "Indonesia) dievaluasi dan tidak diintegrasikan. "
           "JobStreet dan Karir.com tidak dipakai karena robots.txt melarang halaman pencarian/lowongan; "
           "Glints dan Karir Jakarta tidak dipakai karena Syarat & Ketentuannya melarang scraping/pengumpulan data "
           "tanpa izin tertulis. Dealls diambil lewat "
           "sitemap resmi dan halaman detail karena daftar lowongannya dimuat client-side. Jooble hanya lewat API resmi "
           "dengan API key (tanpa key dilewati). Tidak ada bypass CAPTCHA, "
           "login, atau anti-bot. Rate limit {0} detik, timeout {1} detik, maksimal {2} percobaan ulang.".format(
               cfg["scraper"]["rate_limit_sec"], cfg["scraper"]["request_timeout_sec"], cfg["scraper"]["max_retries"]))

st.subheader("Bobot rekomendasi (konfigurasi config/scoring_weights.yaml)")
w = load_weights()
st.table({"Kriteria": ["Posisi", "Skill", "Lokasi", "Pengalaman", "Pendidikan", "Gaji"],
          "Bobot awal": [f"{w['weights'][k] * 100:.0f}%" for k in ("job_title", "skills", "location", "experience", "education", "salary")]})
st.markdown(f"""
Final Score = Σ (bobot aktif ternormalisasi × skor kriteria 0–1). Kriteria yang tidak disebutkan pengguna dikeluarkan.
Data lowongan yang tidak tersedia pada kriteria yang diminta mendapat skor netral {w['unknown_criterion_score']} dan
ditandai “belum diketahui”. Kategori: ≥85% Sangat Relevan, 70–84% Relevan, 50–69% Cukup Relevan, <50% Kurang Relevan
(parameter rancangan awal yang dievaluasi, bukan standar ilmiah).
""")

st.subheader("Privasi dan etika")
st.markdown("""
- Audio hanya diproses untuk transkripsi dan **tidak disimpan permanen**; file sementara dihapus setelah diproses.
- Hanya teks transkripsi, hasil NLP, dan riwayat pencarian yang disimpan di SQLite lokal.
- Tidak mengambil data pribadi pencari kerja maupun kontak yang tidak diperlukan dari sumber lowongan.
- Tidak ada pemeringkatan berdasarkan agama, ras, jenis kelamin, atau karakteristik pribadi lain.
- Tidak ada credential yang di-hardcode; konfigurasi melalui `.env` (lihat `.env.example`).
""")

st.subheader("Keterbatasan")
st.markdown("""
- Kalibrr tidak menyediakan pagination server-side pada halaman pencarian, sehingga maksimal 15 lowongan per kata kunci.
- Sebagian lowongan LokerIndonesia berumur lama; lowongan lebih dari 180 hari atau melewati batas lamaran ditandai kedaluwarsa.
- Kamus posisi, skill, dan wilayah bersifat rule-based dan dapat diperluas oleh tim.
- Akurasi Speech Recognition bergantung pada kualitas mikrofon dan noise; hasil WER dilaporkan pada halaman Evaluasi.
""")

st.subheader("Tim")
st.markdown("""
| Nama | NIM | Peran teknis |
|---|---|---|
| [Nama Anggota 1] | [NIM] | Speech Recognition & evaluasi WER |
| [Nama Anggota 2] | [NIM] | NLP (intent & entity extraction) |
| [Nama Anggota 3] | [NIM] | Web Scraping & Data Cleaning |
| [Nama Anggota 4] | [NIM] | Recommendation Engine, Database, UI, UAT & laporan |
""")
st.caption("Identitas anggota diisi oleh kelompok. Jumlah anggota mengikuti ketentuan dosen (PDF menyebut 5–8 di halaman 1 "
           "dan 3–4 pada Tahap 1; perlu dikonfirmasi).")
