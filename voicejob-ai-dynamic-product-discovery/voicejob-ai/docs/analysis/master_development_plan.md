# Master Development Plan — VoiceJob AI

Mengikuti empat milestone PDF (Bagian 4). Tanggal tenggat diisi setelah dosen mengumumkan jadwal.

## Tahap 1 — Proposal & Desain (tenggat: [Isi Tanggal Tahap 1])

| Aktivitas | Output | Status (13 Des 2026) |
|---|---|---|
| Analisis requirement PDF + master requirement kelompok | `docs/analysis/requirement_analysis.md` | Completed |
| Validasi judul terhadap Jalur 4 dan identifikasi risiko | bagian 2–4 dokumen analisis | Completed (menunggu persetujuan dosen) |
| Verifikasi kelayakan sumber scraping (robots.txt, ToS, struktur) | `docs/analysis/source_feasibility.md` | Completed |
| Arsitektur, flowchart, use case, activity, sequence, ERD (Mermaid) | `docs/diagrams/diagrams.md` | Completed |
| Proposal teknis Lampiran A (1–2 halaman) | `docs/proposal/proposal_teknis.md` → PDF | Draft selesai, perlu identitas anggota & tanda tangan |
| Struktur proyek, virtual environment, requirements | repositori, `.venv`, `requirements.txt` | Completed |
| Rencana pengujian (metrik, black-box, UAT) | `docs/uat/*` | Completed (rencana) |

## Tahap 2 — Implementasi Modul (tenggat: [Isi Tanggal Tahap 2])

| Modul | File utama | Status |
|---|---|---|
| Database SQLite + repository | `src/database/schema.sql`, `connection.py`, `repository.py` | Completed, diuji |
| Speech Recognition (Faster-Whisper, validasi audio, privasi) | `src/perception/speech_recognition.py` | Completed; WER menunggu dataset audio |
| NLP (preprocessing, intent, entitas, gaji, lokasi) | `src/nlp/*` | Completed; dev set 75 perintah, holdout 30 perintah |
| Web Scraping (adapter Kalibrr, LokerIndonesia; HTTP client) | `src/scraper/*` | Completed; dieksekusi nyata |
| Data Cleaning + laporan kualitas | `src/scraper/data_cleaner.py` | Completed, diuji |
| Recommendation Engine (TF-IDF, cosine, weighted scoring, ranking) | `src/recommendation/*` | Completed, diuji |
| Dataset awal (raw & cleaned) | `data/raw`, `data/cleaned`, `data/voicejob.db` | Completed (iterasi pertama); target ≥500 lowongan valid masih dikejar |
| Commit awal Git | repositori GitHub | Not Started (dilakukan anggota) |

## Tahap 3 — Integrasi, Metrik & UAT (tenggat: [Isi Tanggal Tahap 3])

| Aktivitas | Status |
|---|---|
| Orkestrator pipeline end-to-end + session state Streamlit | Completed, diuji (offline & fallback jaringan) |
| Dashboard 8 halaman | Completed, smoke test AppTest lolos |
| Evaluasi NLP (Accuracy, P/R/F1, exact match) | Completed (hasil aktual tercatat) |
| Evaluasi scraper (parsing success, valid, duplicate, completeness, response time) | Completed (dari log eksekusi nyata) |
| Evaluasi Speech (WER ≥30 sampel) | Not Started — perlu perekaman anggota (`data/test_dataset/speech_references.csv`) |
| Evaluasi rekomendasi (P@K, R@K, NDCG@K vs baseline) | Not Started — perlu pelabelan relevansi manual (`relevance_labels.csv`) |
| Black-Box Testing 24 skenario | In Progress — skenario otomatis lolos, skenario manual menunggu eksekusi tim |
| UAT 5–10 responden luar kelompok | Not Started |
| Bug fixing | Berjalan |

## Tahap 4 — Finalisasi & Sidang (tenggat: [Isi Tanggal UAS])

| Aktivitas | Status |
|---|---|
| Optimasi aplikasi & verifikasi ulang sumber (H-1) | Not Started |
| README lengkap | Completed (perlu pembaruan hasil akhir) |
| Laporan Bab 1–5 (PDF & DOCX) | Draft (`docs/report/laporan_bab1-5.md`), hasil pengujian placeholder |
| UAT_Report.pdf | Template siap; isi setelah UAT |
| Slide ≤10 & video demo 3–5 menit | Outline & naskah siap; rekaman belum |
| Persiapan live demo + daftar pertanyaan dosen | Completed (dokumen) |
| Final requirement audit (RTM) | `docs/analysis/requirement_traceability_matrix.md` — diperbarui berkala |
| Arsip `Kelompok_XX_Project_AI.zip` | Not Started |

## Pembagian peran yang disarankan (4 anggota; sesuaikan bila 5–8)

1. Speech Recognition, perekaman 30 sampel audio, evaluasi WER.
2. NLP: kamus sinonim, dataset perintah uji, evaluasi P/R/F1.
3. Web Scraping & Data Cleaning: adapter, verifikasi sumber, laporan kualitas, evaluasi scraper.
4. Recommendation Engine, database, UI Streamlit, Black-Box, UAT, laporan.

Semua anggota: memahami arsitektur end-to-end untuk uji penguasaan individu (25%).
