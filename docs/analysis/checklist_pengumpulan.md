# Checklist Pengumpulan UAS PJBL — VoiceJob AI

Disusun dari PDF `Instruksi_Proyek_UAS_PJBL_AI_Teknik_Informatika-v3.pdf` (Bagian 4, 5, 6, Lampiran A dan B). Status per 15 Desember 2026. Tandai kotak saat selesai; isi `XX` dengan nomor kelompok dan `[Nama]` sesuai pembagian peran yang disepakati.

Legenda status: **Siap** = sudah ada dan final · **Draf** = ada, perlu diisi/dirapikan · **Belum** = belum dikerjakan

---

## Tahap 1 — Proposal & Desain · tenggat: [Isi Tanggal Tahap 1]

| ✓ | Berkas / tindakan | Ketentuan PDF | Lokasi di proyek | Status | PJ |
|---|---|---|---|---|---|
| ☐ | Bentuk kelompok dan bagi peran | 5–8 orang (hal. 1) atau 3–4 orang (hal. 3) → **konfirmasi dosen** | — | Belum | Ketua |
| ☐ | Minta persetujuan tema Jalur 4 | Jalur 4 menyebut bidang kesehatan/transportasi/edukasi/keamanan siber; tema lowongan kerja perlu persetujuan eksplisit | — | Belum | Ketua |
| ☐ | **Formulir Proposal Teknis (Lampiran A)**, PDF, 1–2 halaman | Judul, jalur, anggota+NIM+peran, masalah & tujuan, teknologi & sumber data, diagram pipeline, rencana metrik & UAT | `docs/proposal/proposal_teknis.md` → `Proposal_Teknis_Kelompok_XX.docx` | Draf (isi nama/NIM, simpan PDF) | [Nama] |
| ☐ | Diagram arsitektur pipeline | Dilampirkan pada proposal | `docs/diagrams/diagrams.md` (render Mermaid → PNG) | Siap (perlu render gambar) | [Nama] |

Perintah: `python scripts\export_report.py --input docs\proposal\proposal_teknis.md --output docs\proposal\Proposal_Teknis_Kelompok_XX.docx` lalu Save as PDF di Word.

---

## Tahap 2 — Implementasi Modul · tenggat: [Isi Tanggal Tahap 2]

| ✓ | Berkas / tindakan | Ketentuan PDF | Lokasi di proyek | Status | PJ |
|---|---|---|---|---|---|
| ☐ | **Repositori Git kelompok** (GitHub/GitLab) + commit awal | Wajib; kontribusi individu dinilai dari riwayat commit | — (`.gitignore` sudah siap) | Belum | Ketua + semua |
| ☐ | Setiap anggota commit modulnya dari akun sendiri | Bukti kontribusi individu | `src/perception`, `src/nlp`, `src/scraper`, `src/recommendation`+`app` | Belum | Semua |
| ☐ | Sampel data mentah (raw) | CSV/JSON | `data/raw/jobs_raw.csv`, `.json` | Siap (595+92 record) | [Nama scraper] |
| ☐ | Sampel data bersih (cleaned) | CSV/JSON | `data/cleaned/jobs_cleaned.csv`, `.json`, `data_quality_report.json` | Siap (637 lowongan unik) | [Nama scraper] |
| ☐ | Modul AI & scraper modular | `src/perception`, `src/scraper`, `src/pipeline`, `app` | Sudah ada + `src/nlp`, `src/recommendation`, `src/database`, `src/evaluation` | Siap | Semua |

Perintah Git (ketua, sekali): `git init` → `git add .` → `git commit -m "Inisialisasi VoiceJob AI"` → `git branch -M main` → `git remote add origin <url>` → `git push -u origin main`.
Perintah Git (tiap anggota): `git clone <url>` → `git config user.name "Nama"` → `git config user.email "email-github"` → kerjakan modul → `git add <folder modul>` → `git commit -m "Modul X: ..."` → `git push`.

---

## Tahap 3 — Integrasi, Metrik & UAT · tenggat: [Isi Tanggal Tahap 3]

| ✓ | Berkas / tindakan | Ketentuan PDF | Lokasi di proyek | Status | PJ |
|---|---|---|---|---|---|
| ☐ | Purwarupa aplikasi terintegrasi | Pipeline end-to-end + UI | `app/main.py` (8 halaman), `src/pipeline/orchestrator.py` | Siap (106 pytest lolos) | [Nama UI] |
| ☐ | **Rekam ≥30 audio uji** Bahasa Indonesia (anggota, atas persetujuan) | Dataset uji persepsi AI | `data/test_audio/` sesuai `data/test_dataset/speech_references.csv` | Belum | [Nama speech] |
| ☐ | Log metrik Speech (WER) | Metrik standar | `python scripts\run_evaluation.py --modules speech` → `logs/evaluation_speech_*.json` | Belum | [Nama speech] |
| ☐ | Log metrik NLP (Accuracy, P/R/F1) | Metrik standar | `logs/evaluation_nlp_*.json` (dev 75: 100%; holdout 30: intent 96,7%, F1 0,996) | Siap | [Nama NLP] |
| ☐ | Log metrik scraper (parsing success, valid, duplicate, completeness, response time) | Kebersihan data scraping | `logs/evaluation_scraper_*.json` (parsing 100%, valid 98,4%) | Siap | [Nama scraper] |
| ☐ | **Label relevansi manual** + metrik rekomendasi (P@K, R@K, NDCG@K vs baseline) | Evaluasi kuantitatif | `data/test_dataset/relevance_labels.csv` → `run_evaluation.py --modules recommendation` | Belum | [Nama rekomendasi] |
| ☐ | Black-Box Testing ≥20 skenario dengan status aktual | Pengujian fungsional | `docs/uat/blackbox_test_plan.md` (29 skenario: 22 Pass, 7 belum diuji manual) | Draf | [Nama UI] |
| ☐ | **UAT ke 5–10 responden di luar kelompok** + bukti pengisian + tindak lanjut | Bukti kuesioner UAT | Halaman "Pengujian UAT" di aplikasi; instrumen `docs/uat/uat_instrument.md` | Belum | [Nama UAT] |

---

## Tahap 4 — Finalisasi & Sidang · tenggat: [Isi Tanggal UAS]

### Paket 1 — File Project (tautan repo + `Kelompok_XX_Project_AI.zip`)

| ✓ | Berkas | Ketentuan PDF | Lokasi di proyek | Status | PJ |
|---|---|---|---|---|---|
| ☐ | Source code modular + `requirements.txt` + `.env.example` (tanpa credential) | Wajib | root proyek | Siap | — |
| ☐ | `README.md` | Deskripsi, diagram arsitektur, versi Python & library, instalasi, perintah menjalankan | `README.md` + `install.bat`/`run.bat` | Siap (isi nama anggota) | [Nama UI] |
| ☐ | Dataset uji audio ≤50 MB atau tautan Google Drive | Wajib | `data/test_audio/` | Belum | [Nama speech] |
| ☐ | Dataset scraping raw & cleaned CSV/JSON | Wajib | `data/raw/`, `data/cleaned/` | Siap | — |
| ☐ | **`UAT_Report.pdf`**: rekap Black-Box, daftar responden anonim, bukti kuesioner, skor kelayakan, tindak lanjut | Wajib | `docs/uat/UAT_Report_template.docx` → isi → PDF | Belum (template siap) | [Nama UAT] |
| ☐ | **Video demo 3–5 menit**, ≥720p, MP4/YouTube Unlisted, alur end-to-end | Wajib | naskah `docs/presentation/presentasi_dan_demo.md` bagian B | Belum | [Nama] |
| ☐ | **Slide presentasi ≤10 slide** | Wajib | outline `docs/presentation/presentasi_dan_demo.md` bagian A | Belum | [Nama] |
| ☐ | Arsip `Kelompok_XX_Project_AI.zip` (tanpa `.venv`, `models`, `.env`) | Wajib | `python scripts\make_archive.py --kelompok XX` | Skrip siap | Ketua |

### Paket 2 — File Laporan (`Kelompok_XX_Laporan_AI.pdf` + `.docx`)

| ✓ | Bagian | Ketentuan PDF | Status di draf | PJ |
|---|---|---|---|---|
| ☐ | Halaman judul (judul, nama & NIM semua anggota, prodi, tahun) | Bagian awal | Placeholder | [Nama laporan] |
| ☐ | Lembar pembagian tugas & pernyataan kontribusi **bertanda tangan** | Bagian awal | Placeholder | Semua |
| ☐ | Abstrak ≤250 kata (latar belakang, metode, hasil metrik & UAT) | Bagian awal | Draf, angka WER/UAT placeholder | [Nama laporan] |
| ☐ | Daftar isi, gambar, tabel | Bagian awal | Dibangkitkan di Word | [Nama laporan] |
| ☐ | Bab 1 Pendahuluan (1.1–1.5) | Lampiran B | Draf siap | [Nama laporan] |
| ☐ | Bab 2 Tinjauan Pustaka: landasan teori + **3–5 jurnal terverifikasi** + tabel perbandingan | Lampiran B | Teori draf; jurnal placeholder | [Nama NLP] |
| ☐ | Bab 3 Metode (3.1–3.4: alur, arsitektur & ERD, data & rumus metrik, rancangan Black-Box & UAT) | Lampiran B | Draf siap | [Nama rekomendasi] |
| ☐ | Bab 4 Hasil (4.1 implementasi + screenshot, 4.2 metrik AI & scraper, 4.3 Black-Box & UAT, 4.4 edge cases) | Lampiran B | NLP & scraper terisi; WER, P@K, UAT, screenshot placeholder | Semua |
| ☐ | Bab 5 Penutup (kesimpulan menjawab rumusan masalah, saran) | Lampiran B | Placeholder | [Nama laporan] |
| ☐ | Daftar pustaka IEEE konsisten | Bagian akhir | Placeholder | [Nama NLP] |
| ☐ | Lampiran: tautan repo, tautan video, bukti UAT, **log kontribusi Git** (`git shortlog -sne`) | Bagian akhir | Placeholder | Ketua |
| ☐ | Format: A4, Times New Roman 12 pt, spasi 1,5, margin sesuai pedoman prodi | Lampiran B | DOCX sudah A4/TNR 12/1,5/margin 4-3-3-3 (sesuaikan bila pedoman berbeda) | [Nama laporan] |

Perintah: `python scripts\export_report.py --input docs\report\laporan_bab1-5.md --output docs\report\Kelompok_XX_Laporan_AI.docx` → rapikan di Word → Save as PDF.

### Sidang & Live Demo

| ✓ | Tindakan | Lokasi | PJ |
|---|---|---|---|
| ☐ | H-1: verifikasi ulang sumber scraping (`pytest`, `run_scraper.py` 1 kata kunci), isi dataset offline, model Whisper sudah terunduh | `scripts/`, `models/` | [Nama scraper] |
| ☐ | Siapkan 1 file audio cadangan di `data/test_audio` dan mode offline bila internet/mikrofon bermasalah | `docs/presentation/presentasi_dan_demo.md` bagian C | [Nama speech] |
| ☐ | Semua anggota mempelajari daftar pertanyaan dosen dan modul masing-masing (bobot individu 25%) | `docs/presentation/presentasi_dan_demo.md` bagian D | Semua |

---

## Ringkasan prioritas (berdasarkan bobot nilai)

1. **35% AI & scraping**: rekam audio → WER; label relevansi → P@K; analisis edge cases di Bab 4.4.
2. **25% integrasi & UAT**: UAT 5–10 responden + tindak lanjut; selesaikan 7 Black-Box manual.
3. **25% individu**: Git commit per anggota; setiap orang paham arsitektur dan kodenya.
4. **15% laporan, README, video**: isi placeholder laporan, ekspor PDF/DOCX, rekam video, buat slide.
