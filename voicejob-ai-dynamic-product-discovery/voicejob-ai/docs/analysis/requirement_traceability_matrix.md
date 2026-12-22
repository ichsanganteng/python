# Requirement Traceability Matrix (RTM) — VoiceJob AI

Status per 13 Desember 2026. Status mengikuti kondisi aktual: Completed / In Progress / Not Started / Blocked.

| ID | Ketentuan (PDF / master requirement) | Modul implementasi | File source code | Bukti pengujian | Deliverable | Status |
|---|---|---|---|---|---|---|
| RT-01 | Modul persepsi AI: Speech Recognition Bahasa Indonesia (CPU) | perception | `src/perception/speech_recognition.py` | `tests/test_speech.py` (validasi); WER: `src/evaluation/speech_eval.py` | Halaman Pencarian Suara, laporan Bab 4.2 | Completed (kode); WER **Belum diuji** (audio belum direkam) |
| RT-02 | Rekam mikrofon, unggah audio, input teks fallback | app | `app/pages/voice_search.py` | `tests/test_app_pages.py` | UI | Completed |
| RT-03 | Audio kosong/rusak/hening/terlalu besar/format salah ditangani | perception | `speech_recognition.py::validate_audio` | `tests/test_speech.py` (7 kasus) | Black-Box BB-02..BB-04 | Completed |
| RT-04 | Koreksi transkripsi, waktu proses | app, perception | `voice_search.py`, `TranscriptionResult` | AppTest | UI | Completed |
| RT-05 | NLP: case folding, normalisasi, tokenisasi, stopword, istilah teknis terlindungi | nlp | `src/nlp/preprocessing.py` | `tests/test_nlp.py` | Bab 3.3 | Completed |
| RT-06 | Intent recognition | nlp | `src/nlp/intent_classifier.py` | dev 75: acc 100%; holdout 30: acc 96,7% | Halaman Evaluasi | Completed |
| RT-07 | Ekstraksi 15 parameter, null bila tidak disebut | nlp | `src/nlp/entity_extractor.py`, `processor.py` | dev: entity F1 1,00; holdout: F1 0,996 | JSON di UI | Completed |
| RT-08 | Normalisasi sinonim posisi, lokasi Indonesia (JKT, Jaksel, Tangsel, Jogja, Jabodetabek), pendidikan, pengalaman, jenis kerja, WFH/WFO | nlp | `dictionaries.py`, `indonesia_regions.py`, `location_normalizer.py` | `tests/test_nlp.py` | Bab 3 | Completed |
| RT-09 | Normalisasi gaji Rupiah (kata, angka, jt, Rp, rentang, USD, UMR, periode) | nlp | `src/nlp/salary_parser.py` | `tests/test_nlp.py` (12 kasus) | Bab 3 | Completed |
| RT-10 | Dataset uji NLP 50–100 perintah dengan ground truth | nlp | `data/test_dataset/nlp_test_commands.csv` (75), `_holdout.csv` (30) | `src/evaluation/nlp_eval.py` | Lampiran | Completed (perlu verifikasi anggota) |
| RT-11 | Scraper modular, adapter per sumber, robots.txt/ToS diperiksa | scraper | `base_scraper.py`, `adapters/*` | `docs/analysis/source_feasibility.md` | Bab 3 | Completed |
| RT-12 | Dynamic keyword search, timeout, rate limit, retry, backoff, pagination, logging, validasi, dedup, deteksi perubahan HTML | scraper | `http_client.py`, `base_scraper.py`, `data_cleaner.py` | `tests/test_scraper.py` (retry, blocked, structure change) | Bab 3 | Completed (pagination Kalibrr tidak tersedia di sumber) |
| RT-13 | Simpan raw & cleaned CSV/JSON + SQLite | scraper, database | `exporter.py`, `repository.py` | eksekusi `scripts/run_scraper.py` | `data/raw`, `data/cleaned`, `data/voicejob.db` | Completed |
| RT-14 | Mode live & offline berlabel waktu data | app, pipeline | `main.py`, `ui.data_mode_badge`, `orchestrator.py` | `tests/test_pipeline.py` | UI | Completed |
| RT-15 | Data cleaning (dedup, invalid, HTML, spasi, normalisasi, tanggal, missing, URL) + laporan kualitas | scraper | `data_cleaner.py` | `tests/test_scraper.py`; laporan aktual `data/cleaned/data_quality_report.json` | Bab 4.2 | Completed |
| RT-16 | Hanya lowongan Indonesia; country = Indonesia; currency asli dipertahankan | scraper, recommendation | `data_cleaner.py`, `ranking.py` | `test_clean_record_rejects_invalid_and_foreign` | Bab 3 | Completed |
| RT-17 | TF-IDF + Cosine + Weighted Scoring, bobot YAML, normalisasi bobot aktif, unknown ≠ skor penuh | recommendation | `similarity.py`, `scoring.py`, `config/scoring_weights.yaml` | `tests/test_recommendation.py` | Bab 3–4 | Completed |
| RT-18 | Tampilkan skor akhir, ranking, rincian kriteria, skill cocok/belum, alasan, info belum diketahui, kategori | app | `recommendations.py`, `ui.job_card`, `ranking.criteria_breakdown` | AppTest | UI | Completed |
| RT-19 | Filter wajib vs preferensi; filter kelayakan Indonesia sebelum ranking | recommendation | `scoring.py` (hard_filters), `ranking.py` | `test_hard_filters_exclude_jobs` | UI | Completed |
| RT-20 | Evaluasi bobot dengan dataset relevansi berlabel; perbandingan baseline TF-IDF | evaluation | `recommendation_eval.py` | `relevance_labels.csv` kosong | Halaman Evaluasi | **Not Started** (pelabelan manual) |
| RT-21 | UI Streamlit 8 navigasi, Bahasa Indonesia, Rp, DD/MM/YYYY, WIB | app | `app/main.py`, `app/pages/*`, `ui.py`, `time_utils.py` | `tests/test_app_pages.py` (9 lolos) | UI | Completed |
| RT-22 | Dashboard: total lowongan, sumber, perusahaan, pencarian, distribusi kategori/wilayah/jenis/gaji, pembaruan terakhir | app | `dashboard.py`, `repository.dashboard_stats` | AppTest | UI | Completed |
| RT-23 | Filter, sorting, pagination, export CSV | app | `recommendations.py`, `job_database.py`, `ui.paginate/csv_download` | AppTest | UI | Completed |
| RT-24 | Session state agar scraping/AI tidak berulang | app | `state.py`, `voice_search.py` | manual | UI | Completed |
| RT-25 | Database 9 tabel, PK/FK/unique/index, parameterized query, init otomatis | database | `schema.sql`, `connection.py`, `repository.py` | `tests/test_database.py` | ERD | Completed |
| RT-26 | Tidak menyimpan audio permanen tanpa persetujuan | perception, app | `transcribe_temporary`, checkbox persetujuan | manual | Bab 3 | Completed |
| RT-27 | Evaluasi WER ≥30 audio (normal, noise, cepat, istilah Inggris, pendek/panjang) | evaluation | `speech_eval.py`, `speech_references.csv` | audio belum ada | Bab 4.2 | **Not Started** (perekaman) |
| RT-28 | Evaluasi scraper: parsing success, valid, duplicate, completeness, response time | evaluation | `scraper_eval.py` | hasil aktual dari log | Bab 4.2 | Completed |
| RT-29 | Black-Box ≥20 skenario dengan status jujur | docs, tests | `docs/uat/blackbox_test_plan.md` | pytest + eksekusi manual | UAT_Report | In Progress |
| RT-30 | UAT 5–10 responden luar kelompok, Likert, ID anonim, rumus kelayakan, grafik, tindak lanjut | app, docs | `uat.py`, `docs/uat/uat_instrument.md` | belum ada responden | UAT_Report.pdf | **Not Started** |
| RT-31 | Keamanan: validasi input, sanitasi, parameterized SQL, env, batas file, logging aman, hapus audio temp | semua | `.env.example`, `logging_config.py`, `speech_recognition.py` | tests | Bab 3 | Completed |
| RT-32 | Proposal Lampiran A | docs | `docs/proposal/proposal_teknis.md` | - | PDF | In Progress (identitas & persetujuan) |
| RT-33 | Laporan Bab 1–5 (PDF & DOCX) | docs | `docs/report/laporan_bab1-5.md` | - | PDF/DOCX | In Progress (draf, hasil placeholder) |
| RT-34 | README lengkap dengan perintah PowerShell aktual | docs | `README.md` | perintah dijalankan | README | Completed |
| RT-35 | Slide ≤10, naskah video 3–5 menit, skenario live demo, cadangan offline, pertanyaan dosen | docs | `docs/presentation/*` | - | Slide/Video | In Progress (outline; rekaman belum) |
| RT-36 | Dataset ≥500 lowongan valid (target MVP) | scraper | `scripts/run_scraper.py` | laporan kualitas 13 Des 2026: Kalibrr+LokerIndonesia 595 raw → 543 bersih; Dealls 92 raw → 91 bersih; total DB 637 lowongan unik (282 aktif, 355 kedaluwarsa) | dataset | In Progress (637 valid tercapai; lowongan aktif 282, perlu kata kunci tambahan) |
| RT-37 | Repositori Git + log kontribusi anggota | - | - | - | tautan repo | Not Started (dilakukan anggota) |
| RT-38 | Arsip Kelompok_XX_Project_AI.zip | - | - | - | ZIP | Not Started |
