# Laporan Akhir Audit Teknis VoiceJob AI (FASE 3–5)

Tanggal: 17 Desember 2026. Lanjutan dari `audit_teknis_fase1-2.md` (inventory, baseline, daftar masalah). Semua angka hasil pengukuran aktual pada lingkungan yang sama (Windows 11, Python 3.11.9, CPU, tanpa GPU). Backup sebelum perubahan: `backups/backup_pre_audit_20261217_1241.zip`.

## 1. Executive summary

Tujuh perbaikan terukur diterapkan tanpa mengubah arsitektur, skema database, teknologi utama, atau data: (1) hard filter tidak lagi meloloskan lowongan yang datanya tidak diketahui pada lokasi, gaji, jenis pekerjaan, dan mode kerja; (2) riwayat pencarian suara kini tertaut ke baris transkripsi; (3) label "keyakinan" transkripsi diganti indikator yang jujur; (4) log scraping menyimpan statistik valid/duplikat/tidak valid per eksekusi dan evaluasi scraper melaporkan dua jenis duplicate rate; (5) latency NLP turun dari 53,1 ms menjadi 1,3 ms per perintah dan cleaning 648 record dari 12,6 s menjadi 4,0 s dengan hasil evaluasi identik; (6) 30 argumen Streamlit yang deprecated diganti; (7) dependensi tidak terpakai dibuang. Pengujian naik dari 106 menjadi **112 lolos**. Ukuran distribusi tetap 1,9 MB; model Whisper small dipertahankan setelah dibandingkan dengan base dan tiny.

## 2. Arsitektur awal

Tidak berubah. Lihat `audit_teknis_fase1-2.md` bagian 2.1 dan `docs/diagrams/diagrams.md`.

## 3. Daftar masalah yang ditemukan (ringkas; rincian di FASE 2)

| ID | Prioritas | Masalah | Status |
|---|---|---|---|
| P0-1 | P0 | Hard filter lokasi/gaji/jenis/mode meloloskan data tidak diketahui | **Diperbaiki + test** |
| P0-2 | P0 | `search_history.transcription_id` NULL pada pencarian suara dari UI | **Diperbaiki + test** |
| P1-1 | P1 | `avg_confidence` ditampilkan sebagai keyakinan/akurasi | **Diperbaiki** |
| P1-2 | P1 | `scraping_logs` tanpa statistik validasi; duplicate rate ambigu | **Diperbaiki + test** |
| P1-3 | P1 | `work_mode` LokerIndonesia 2,5% | Keterbatasan sumber (JSON-LD tanpa field); didokumentasikan |
| P2-1 | P2 | NLP 53 ms karena kompilasi regex berulang | **Diperbaiki + test** |
| P2-2 | P2 | 30 `use_container_width` deprecated | **Diperbaiki** |
| P2-3 | P2 | `soundfile` tidak dipakai | **Dihapus dari requirements** |
| P2-4 | P2 | TF-IDF di-fit ulang per query (±200 ms) | Ditunda (dapat diterima pada skala saat ini) |
| P2-5 | P2 | Jumlah dikecualikan karena data tidak diketahui tidak tampil | **Diperbaiki** |
| P3-1 | P3 | Jooble belum diuji live | Unresolved (butuh API key) |
| P3-2 | P3 | Kata kunci Indonesia vs slug Dealls Inggris | Belum (opsi peta sinonim ID→EN) |
| U-1..U-3 | — | WER/CER, P@K/NDCG/MRR, UAT | Unresolved (butuh audio, label, responden) |

## 4. Bukti dan lokasi masalah

- P0-1: reproduksi 3 lowongan (A cocok, B semua null, C tidak cocok) dengan keempat filter wajib → **sebelum**: lolos `['A','B']`; **sesudah**: lolos `['A']`, B dikecualikan dengan catatan "… tidak diketahui; dikecualikan oleh filter wajib …", `excluded_unknown_count=1`, `excluded_mismatch_count=1`. Lokasi: `src/recommendation/scoring.py` (blok location/salary/job_type/work_mode).
- P0-2: query DB sebelum: 2 dari 3 riwayat voice/upload `transcription_id NULL`. Penyebab: `app/pages/voice_search.py` menyimpan transkripsi setelah `pipeline.run`. Sesudah: transkripsi disimpan lebih dulu dan id diteruskan lewat parameter baru `run(transcription_id=, transcription=)`; test `test_pipeline_keeps_precomputed_transcription_link` memverifikasi tautan. (Dua baris riwayat lama tidak diubah; data historis dibiarkan.)
- P1-2: sebelum 100/100 baris `records_valid NULL`; sesudah eksekusi uji "network engineer" (Kalibrr): `records_parsed 15, valid 14, duplicate 0, invalid 1` (1 lowongan berlokasi di luar Indonesia). `evaluate_scraper` kini memuat `run_valid_record_rate 93,3%`, `run_duplicate_rate 0%`, `run_invalid_rate 6,7%` (dari eksekusi berstatistik) di samping `valid_record_rate 98,5%` / `duplicate_rate 0,31%` (dari file tersimpan).
- P2-1: cProfile 20 panggilan: 3,76 s dari 3,94 s di `re._compile` (23.520 kompilasi). Penyebab: pola dibuat per frasa kamus setiap panggilan di `_find_phrases`, `extract_location_from_command`, `extract_job_skills`.

## 5. Perubahan yang dilakukan

| # | Perubahan | Risiko | Rollback |
|---|---|---|---|
| 1 | `scoring.py`: cabang `s is None` pada lokasi/gaji dan `not job.get(...)` pada jenis/mode → `passed=False`, `excluded_unknown=True`, catatan eksplisit; field baru `ScoredJob.excluded_unknown` | Rendah; perilaku tanpa hard filter tidak berubah (test) | kembalikan file dari backup |
| 2 | `ranking.py`: properti `excluded_unknown_count`, `excluded_mismatch_count`; `recommendations.py` menampilkan keduanya | Rendah | idem |
| 3 | `orchestrator.run()`: parameter opsional `transcription_id`, `transcription`; `voice_search.py` menyimpan transkripsi sebelum `run` | Rendah; parameter opsional, default lama tetap | idem |
| 4 | `voice_search.py`: teks "Indikator keyakinan model … bukan probabilitas akurasi" | Nihil | idem |
| 5 | `base_scraper.scraping_log_fields()` dipakai `orchestrator`, `run_scraper.py`, `job_database.py`; `scraper_eval.py` menambah `run_*` | Rendah; cleaning ekstra per eksekusi (±ms) | idem |
| 6 | Prakompilasi regex: `entity_extractor._compiled_phrases`, `location_normalizer._ALIAS_RE/_CITY_RE/_PROVINCE_RE`, `data_cleaner._skill_patterns` | Rendah; evaluasi NLP dev/holdout identik sebelum–sesudah | idem |
| 7 | `use_container_width=True` → `width="stretch"` (7 file di `app/`) | Rendah; AppTest 9 halaman lolos | idem |
| 8 | `requirements.txt` tanpa `soundfile`; `requirements-dev.txt` (psutil) | Nihil (`pip check` bersih) | idem |
| 9 | Test baru `tests/test_audit_regressions.py` (6 test) | — | — |

Tidak ada: perubahan skema, penghapusan data, penggantian model/teknologi, scraping di luar ketentuan.

## 6. File yang dimodifikasi / ditambahkan

Dimodifikasi: `src/recommendation/scoring.py`, `src/recommendation/ranking.py`, `src/pipeline/orchestrator.py`, `src/scraper/base_scraper.py`, `src/evaluation/scraper_eval.py`, `src/nlp/entity_extractor.py`, `src/nlp/location_normalizer.py`, `src/scraper/data_cleaner.py`, `scripts/run_scraper.py`, `app/pages/voice_search.py`, `app/pages/recommendations.py`, `app/pages/job_database.py`, `app/pages/dashboard.py`, `app/pages/history.py`, `app/pages/evaluation.py`, `app/pages/uat.py`, `app/components/ui.py` (width), `requirements.txt`, `.gitignore` (backups/).
Ditambahkan: `tests/test_audit_regressions.py`, `requirements-dev.txt`, `backups/backup_pre_audit_20261217_1241.zip`, `docs/analysis/audit_teknis_fase1-2.md`, dokumen ini.

## 7. Hasil pengujian

| Tahap | Hasil |
|---|---|
| Sebelum perubahan | `pytest`: 106 passed |
| Sesudah perubahan | `pytest`: **112 passed** (9,5 s), termasuk 6 test regresi baru |
| Evaluasi NLP dev (75) | sebelum 1,000 / 1,000 / 1,000 → sesudah 1,000 / 1,000 / 1,000 (intent / entity-F1 / exact) |
| Evaluasi NLP holdout (30) | sebelum 0,967 / 0,996 / 0,933 → sesudah 0,967 / 0,996 / 0,933 |
| Smoke 8 halaman Streamlit (AppTest) | lolos, tanpa peringatan `use_container_width` |
| `pip check` | tidak ada dependensi rusak |
| Eksekusi live scraper (1 kata kunci Kalibrr) | success, 15 record, 14 valid, 1 tidak valid (luar Indonesia), 0 duplikat |

## 8. Benchmark sebelum dan sesudah

| Pengukuran | Sebelum | Sesudah | Perubahan |
|---|---:|---:|---|
| NLP `process_command` avg / median / p95 / max (105 perintah) | 53,1 / 49,3 / 62,8 / 74,0 ms | **1,3 / 1,2 / 1,8 / 2,5 ms** | −97,5% |
| Data cleaning 648 record | 12.577 ms | **4.023 ms** | −68% |
| Ranking 282 kandidat avg / median / p95 / max | 220,0 / 191,5 / 262,8 / 391,2 ms | 217,2 / 199,0 / 286,8 / 300,7 ms | ≈ sama (TF-IDF per query tidak diubah) |
| End-to-end offline teks avg / median / p95 / max | 303,5 / 289,8 / 345,8 / 364,1 ms | **239,7 / 229,0 / 290,0 / 296,9 ms** | −21% |
| Import modul inti | 3.693 ms | 2.917 ms | variasi cache OS; tidak diubah |
| Startup Streamlit (AppTest → Dashboard) | 2.498 ms | 2.173 ms | ≈ sama |
| RAM setelah import / setelah Streamlit | 160 / 215 MB | 161 / 215 MB | sama |
| Whisper small: load / latency 6,9 s audio / RTF / RAM puncak / CPU | 2,7 s / 4,37 s / 0,63 / 522 MB / ~370% | tidak diubah | model dipertahankan |
| Whisper base (opsi cepat) | 1,23 s / RTF 0,18 / 327 MB | — | tersedia di menu |
| Error rate benchmark E2E (10 query) | 0 | 0 | |

Scraping per sumber (spot-check live 17 Des, 1 kata kunci): Kalibrr 0,8 s (15 record), LokerIndonesia 36,7 s (9 record; jeda rate limit per detail), Dealls 23,6 s (10 record; sitemap 1,6 MB + detail), Jooble skipped (tanpa API key).

## 9. Perbandingan ukuran aplikasi

| Parameter | Sebelum | Sesudah | Catatan |
|---|---:|---:|---|
| Ukuran source (`src`+`app`+`scripts`+`config`) | 0,70 MB | 0,71 MB | +test & helper |
| Ukuran model | 463,7 MB (small) | 463,7 MB | dipertahankan; `base` (145 MB) dan `tiny` (75 MB) ikut terunduh saat benchmark dan boleh dihapus dari `models/` bila tidak dipakai |
| Ukuran dependencies (`.venv`) | 877,3 MB | 877,3 MB (+psutil 0,5 MB dev) | `soundfile` dihapus dari requirements; instalasi baru akan lebih kecil ±1 MB; tidak dihapus dari venv aktif agar tidak mengganggu sesi |
| Total distribusi (zip tanpa venv/model/.env) | 1,9 MB | 1,9 MB | |
| Waktu startup | 2,50 s | 2,17 s | |
| Waktu transkripsi (6,9 s audio, small) | 4,37 s | 4,37 s | tidak diubah |
| RAM idle (Streamlit tanpa model) | 215 MB | 215 MB | |
| RAM saat transkripsi (small) | 522 MB puncak | 522 MB | |
| CPU saat transkripsi | ~370% (4 core) | sama | |

Kesimpulan ukuran: 99,9% ukuran instalasi berasal dari dependencies wajib (scipy/pandas/pyarrow/ctranslate2/onnxruntime/av) dan model Whisper. Opsi yang dievaluasi: lazy loading model (sudah diterapkan: model dimuat hanya saat transkripsi pertama), download-on-demand (sudah: `install.bat` opsional + unduh otomatis), cache model benar (`models/` lokal, dipakai ulang), pemisahan dependensi inti vs dev (`requirements-dev.txt`), penghapusan dependensi tak terpakai (`soundfile`), pembersihan cache (`__pycache__`, `.pytest_cache` dikecualikan dari zip). Mengganti model ke tiny/base menurunkan kualitas (tiny WER sintetis 0,25–0,63) sehingga ditolak sebagai default.

## 10. Security findings

| Area | Temuan | Status |
|---|---|---|
| Secret | Tidak ada key tertanam; `.env` di-gitignore; Jooble key hanya env | OK |
| Validasi input | Audio: ukuran ≤25 MB, ekstensi whitelist, durasi ≤120 s, dekode gagal → error terkendali; teks: dinormalisasi | OK |
| SQL injection | Semua query berparameter; kolom dinamis divalidasi | OK |
| Path traversal | Nama file unggahan hanya dipakai untuk ekstensi/label; file sementara via `tempfile` dan dihapus | OK |
| XSS (Streamlit `unsafe_allow_html`) | Semua nilai dari data di-`html.escape` | OK |
| Logging | Tanpa isi audio/data pribadi/secret | OK |
| Kegagalan sumber | Retry terbatas, 403 tidak di-bypass, fallback SQLite | OK |
| Library rentan | **Belum dipindai** (pip-audit belum terpasang) | Unresolved: jalankan `pip install pip-audit && pip-audit` sebelum pengumpulan |

## 11. Known issues

1. WER/CER resmi, Precision@K/Recall@K/NDCG@K/MRR, dan UAT belum ada karena membutuhkan audio anggota, label manual, dan responden.
2. Jooble hanya berjalan bila API key diisi; belum diuji live.
3. 355 lowongan kedaluwarsa (mayoritas LokerIndonesia) tetap disimpan (riwayat) dan disembunyikan secara default; `work_mode` LokerIndonesia hampir selalu kosong karena sumber.
4. Kata kunci berbahasa Indonesia tidak cocok dengan slug Dealls berbahasa Inggris.
5. TF-IDF di-fit ulang per query (±200 ms); masih di bawah 0,3 s end-to-end offline.
6. Dua baris riwayat lama tetap memiliki `transcription_id NULL` (data historis tidak diubah).
7. Tiga model Whisper (small, base, tiny) kini ada di `models/` lokal (+220 MB) akibat benchmark; hapus `models--Systran--faster-whisper-tiny` bila tidak dipakai.

## 12. Rekomendasi pengembangan berikutnya

1. Lengkapi evaluasi yang belum terverifikasi (audio WER per kondisi, label relevansi dengan dua anotator, UAT) — ini penentu nilai 35% + 25%.
2. Peta sinonim ID→EN untuk kata kunci scraping Dealls/Kalibrr (perawat→nurse, kasir→cashier).
3. Cache TF-IDF per snapshot kandidat bila dataset melampaui ±2.000 lowongan.
4. Penyegaran berkala: jalankan scraper harian dan tandai lowongan yang hilang dari sumber sebagai kedaluwarsa (butuh pengecekan ulang URL dengan rate limit).
5. `pip-audit` di CI sederhana (GitHub Actions) bersama `pytest`.
6. Jika dosen menyetujui, uji model `medium` pada perangkat dengan RAM ≥8 GB untuk membandingkan WER nyata.
