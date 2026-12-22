# Audit Teknis VoiceJob AI — FASE 1 (Inventory) & FASE 2 (Audit)

Tanggal: 17 Desember 2026. Semua angka diukur ulang pada tanggal ini di lingkungan pengembangan (Windows 11, Python 3.11.9, CPU 12 thread logis, tanpa GPU). Backup kode + database sebelum perubahan: `backups/backup_pre_audit_20261217_1241.zip` (101 file, 0,86 MB). Tidak ada kode yang diubah selama FASE 1–2 kecuali pemasangan `psutil` sebagai alat ukur pengembangan.

## 1. Executive summary

Arsitektur modular berjalan dan 106 pengujian lolos, tetapi audit menemukan **4 bug P0/P1 yang terverifikasi** (hard filter meloloskan data tidak diketahui pada 4 kriteria; riwayat pencarian suara tidak tertaut ke transkripsi; log scraping tidak menyimpan statistik validasi; label "keyakinan" transkripsi menyesatkan), **1 masalah performa terukur** (NLP 53 ms/perintah karena regex dikompilasi ulang, cache `re` meluap), dan **beberapa ketidaksesuaian dokumentasi–data**. Ukuran proyek didominasi dependencies (877 MB) dan model Whisper small (461 MB); kode proyek < 1 MB dan paket distribusi 1,9 MB, sehingga optimasi ukuran yang masuk akal adalah menjaga model tetap unduh-saat-perlu (sudah) dan membuang satu dependensi yang tidak dipakai (`soundfile`), bukan mengganti model.

## 2. FASE 1 — Inventory

### 2.1 Arsitektur awal (tidak diubah)

Input (mikrofon `st.audio_input` / unggah / teks) → `src/perception/speech_recognition.py` (Faster-Whisper, CPU int8, lazy load) → `src/nlp/*` (normalisasi, intent, entitas, gaji, lokasi) → `src/pipeline/orchestrator.py` → live: adapter `src/scraper/adapters/{kalibrr,lokerindonesia,dealls,jooble}` via `HttpClient` (rate limit 2 s, timeout 20 s, retry 3) → `data_cleaner.py` → `exporter.py` (CSV/JSON raw & cleaned) + `Repository.upsert_jobs` (SQLite 9 tabel) | offline: `Repository.fetch_jobs` → `src/recommendation/{similarity,scoring,ranking}` (TF-IDF + cosine + weighted scoring + hard filter) → `app/` Streamlit 8 halaman; riwayat, transkripsi, NLP, rekomendasi, log scraping, evaluasi, UAT disimpan ke SQLite.

### 2.2 Ukuran (diukur)

| Komponen | Ukuran | Catatan |
|---|---:|---|
| `src/` kode inti | 0,59 MB | |
| `app/` UI | 0,09 MB | |
| `tests/` (+3 fixture HTML asli) | 0,84 MB | |
| `docs/` | 0,23 MB | |
| `data/raw` | 2,92 MB | 648 record mentah (CSV+JSON) |
| `data/cleaned` | 2,42 MB | 637 record bersih (CSV+JSON) + laporan kualitas |
| `data/voicejob.db` | 1,68 MB | |
| `models/` Whisper small | 463,7 MB | `model.bin` 461,2 MB; diunduh saat instalasi/pertama kali, dikecualikan dari zip |
| `.venv/` dependencies | 877,3 MB | terbesar: scipy 112,7 · pyarrow 88,7 · av.libs 73,5 · pandas 71,8 · ctranslate2 65,9 · plotly 52,9 · onnxruntime 52,4 · sklearn 42,0 · streamlit 37,1 · numpy 33,0 · pydeck 26,1 |
| `__pycache__` proyek | 0,6 MB | dikecualikan dari zip |
| **Distribusi `Kelompok_XX_Project_AI.zip`** | **1,9 MB** | tanpa .venv, models, .env, log |
| **Total instalasi lokal** (venv + model + proyek) | ≈ 1,35 GB | |

Dependensi: 13 paket diimpor langsung; `ctranslate2`, `av`, `onnxruntime`, `huggingface_hub`, `tokenizers` adalah dependensi transitif Faster-Whisper (wajib); `altair`, `pyarrow`, `pydeck` dependensi Streamlit; `scipy` dependensi scikit-learn; `lxml` dipakai sebagai parser BeautifulSoup (string `"lxml"`); `tzdata` dipakai `zoneinfo`. **`soundfile` tidak dipakai sama sekali** (dekode audio memakai PyAV lewat `faster_whisper.audio.decode_audio`).

### 2.3 Benchmark baseline (sebelum perubahan)

| Pengukuran | avg | median | p95 | max | Keterangan |
|---|---:|---:|---:|---:|---|
| NLP `process_command` (105 perintah) | 53,1 ms | 49,3 ms | 62,8 ms | 74,0 ms | profil: 95% waktu di `re._compile` (23.520 kompilasi/20 panggilan) karena pola regex dibuat ulang per frasa kamus dan cache `re` (512) meluap |
| DB `fetch_jobs` aktif (282 baris, 10×) | 9,7 ms | 9,0 ms | 10,3 ms | 18,5 ms | |
| DB `dashboard_stats` (5×) | 9,4 ms | 9,9 ms | 10,0 ms | 10,3 ms | |
| Ranking TF-IDF + scoring (282 kandidat, 10 query) | 220,0 ms | 191,5 ms | 262,8 ms | 391,2 ms | TF-IDF di-fit ulang tiap query |
| End-to-end offline teks (NLP+DB+ranking+simpan) | 303,5 ms | 289,8 ms | 345,8 ms | 364,1 ms | 10/10 sukses |
| Import modul inti (nlp, db, recommendation, pipeline) | 3.693 ms | | | | sklearn + pandas |
| Startup Streamlit (AppTest `main.py` → Dashboard) | 2.498 ms | | | | tanpa model Whisper |
| RAM: python kosong / setelah import / setelah Streamlit | 20 MB / 160 MB / 215 MB | | | | |

Whisper (CPU int8, 2 WAV **sintetis TTS Windows voice en-US** — hanya indikatif, bukan dataset WER):

| Model | Load | RAM +model | Latency 6,9 s audio | RTF | RAM puncak | CPU% | WER/CER file 1 | WER/CER file 2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| small (default) | 2,7 s | +300 MB | 4,37 s | 0,63 | 522 MB | ~370% (4 core) | 0,062 / 0,010 | 0,250 / 0,051 |
| base | 8,1 s (termasuk unduh 145 MB) | +110 MB | 1,23 s | 0,18 | 327 MB | ~375% | 0,188 / 0,083 | 0,125 / 0,017 |
| tiny | 5,2 s (termasuk unduh 75 MB) | +63 MB | 0,62 s | 0,09 | 270 MB | ~390% | 0,250 / 0,073 | 0,625 / 0,203 |

Keputusan: **small tetap model utama** (kualitas terbaik pada istilah teknis: "SQL" benar vs "sequel" di base/tiny). **base layak sebagai opsi cepat** untuk perangkat lemah (sudah tersedia di menu pengaturan). tiny tidak direkomendasikan untuk Bahasa Indonesia. Tidak ada model yang dihapus.

Scraper (dari 100 eksekusi tercatat): parsing success 100%, valid 98,6%, duplicate (file tersimpan) 0,31%, kelengkapan rata-rata 86,9%, respons rata-rata 360 ms (Kalibrr 490, LokerIndonesia 296, Dealls ±350), 0 structure warning. Spot-check live 17 Des: lihat Lampiran A (diperbarui setelah eksekusi selesai).

### 2.4 Data (diukur ulang terhadap baseline audit awal)

| Baseline audit awal | Kondisi 17 Des | Selisih |
|---|---|---|
| 637 lowongan | 637 | sama |
| 355 kedaluwarsa | 355 (LokerIndonesia 318, Dealls 37, Kalibrr 0) | sama |
| work_mode 42,5% | 312 null dari 637 → 51,0% terisi; **per sumber: Kalibrr 100%, Dealls 100%, LokerIndonesia 2,5%** | sumber masalah teridentifikasi |
| salary_min 42,7% | 368 tanpa gaji → 42,2% terisi; per sumber: LokerIndonesia 68%, Dealls 41%, Kalibrr 6% | sama |
| relevance_labels kosong | 0 baris | sama |
| 30 referensi audio, 0 file | 0 file | sama |
| UAT kosong | 0 responden | sama |
| Lain | 2 lowongan tanpa kota, 9 tanpa provinsi, 0 fingerprint ganda, 0 riwayat tanpa rekomendasi | |

## 3. FASE 2 — Daftar masalah (bukti, dampak, prioritas)

| ID | Prioritas | Masalah | Lokasi | Bukti | Dampak |
|---|---|---|---|---|---|
| P0-1 | **P0** | Hard filter **lokasi, gaji, jenis pekerjaan, mode kerja** meloloskan lowongan yang datanya tidak diketahui | `src/recommendation/scoring.py` baris 238 (`s == 0.0`), 268 (`s < 1.0` hanya bila s bukan None), 271–277 (`if job.get(...) and ...`) | Reproduksi 17 Des: lowongan B (kota, gaji, jenis, mode semua null) **lolos** keempat filter wajib bersama A; harapan hanya A | Filter wajib tidak dapat dipercaya; melanggar prinsip "data tidak diketahui ≠ memenuhi syarat" |
| P0-2 | **P0** | Riwayat pencarian suara/unggah tidak tertaut ke transkripsi | `app/pages/voice_search.py` (transkripsi disimpan setelah `pipeline.run`), `orchestrator.run` tidak menerima `transcription_id` | DB: 2 dari 3 `search_history` bermode voice/upload memiliki `transcription_id NULL` | Jejak audit suara→rekomendasi putus; halaman Riwayat tidak bisa menampilkan transkrip |
| P1-1 | P1 | `avg_confidence` = exp(avg_logprob) ditampilkan sebagai "Keyakinan transkripsi" | `speech_recognition.py:155`, `voice_search.py:122` | Nilai ini bukan probabilitas akurasi (baseline butir 11) | Pengguna/dosen bisa salah menafsirkan sebagai akurasi |
| P1-2 | P1 | `scraping_logs` tidak menyimpan `records_valid/duplicate/invalid` | `orchestrator.scrape`, `scripts/run_scraper.py`, `app/pages/job_database.py` mengirim `None` | 100/100 baris NULL | Metrik valid/duplicate per eksekusi tidak tersedia; `scraper_eval` menghitung dari file tersimpan sehingga **duplicate rate 0,31% (file) vs 7,2% (saat eksekusi)** — ketidaksesuaian dokumentasi (baseline butir 10) |
| P1-3 | P1 | Kelengkapan `work_mode` rendah hanya di LokerIndonesia (2,5%) | `lokerindonesia_adapter.py` tidak membaca mode kerja; sumber memang jarang mencantumkan | per-sumber di atas | Skor lokasi/mode memakai nilai netral; perlu dicatat sebagai keterbatasan sumber, bukan bug parser (JSON-LD tidak punya field mode kerja) |
| P2-1 | P2 | NLP lambat 53 ms karena kompilasi regex berulang | `src/nlp/entity_extractor.py::_find_phrases`, `location_normalizer.py`, `data_cleaner.py` | cProfile: 3,76 s dari 3,94 s di `re._compile` | Latency 10× lebih tinggi dari seharusnya; cleaning 637 record butuh 12,6 s |
| P2-2 | P2 | 30 pemakaian `use_container_width` (deprecated Streamlit, dihapus setelah 2025-12-31) | `app/pages/*.py`, `app/components/ui.py` | peringatan saat AppTest | Risiko rusak saat upgrade Streamlit |
| P2-3 | P2 | Dependensi tidak terpakai `soundfile` di requirements | `requirements.txt` | tidak diimpor di mana pun | Ukuran instalasi +~1 MB dan kebingungan |
| P2-4 | P2 | TF-IDF di-fit ulang tiap query (220 ms) | `scoring.py::score_jobs` | benchmark | Masih dapat diterima untuk 282–1.000 kandidat; cache per set kandidat bisa memangkas, tetapi menambah kompleksitas → ditunda (P3) |
| P2-5 | P2 | Jumlah lowongan yang dikecualikan karena data tidak diketahui tidak ditampilkan | `app/pages/recommendations.py` | hanya menampilkan "dikeluarkan oleh batasan wajib" | Transparansi IDSS |
| P3-1 | P3 | Jooble belum diuji live (butuh API key) | `jooble_adapter.py` | — | Unresolved sampai key tersedia |
| P3-2 | P3 | Kata kunci Indonesia tidak cocok dengan slug Dealls berbahasa Inggris | `dealls_adapter.py::match_urls` | 7 dari 20 kata kunci kosong | Volume Dealls terbatas; opsi: peta sinonim ID→EN untuk pencarian |
| P3-3 | P3 | Dokumen lama menyebut 10 tabel / 678 lowongan / 97 pengujian | `docs/analysis/analisis_kesesuaian_instruksi.md` (sudah dikoreksi 15 Des) | 9 tabel / 637 / 106 | Sudah diselaraskan |
| U-1 | Unresolved | WER, CER resmi | perlu 30 audio anggota | — | Tidak boleh diklaim |
| U-2 | Unresolved | Precision@K, Recall@K, NDCG@K, MRR | perlu label manual | — | Tidak boleh diklaim |
| U-3 | Unresolved | UAT | perlu responden | — | — |

### 3.1 Keamanan & keandalan (hasil pemeriksaan)

- Secret: tidak ada API key/password tertanam (grep di `src/`, `app/`, `config/`, `scripts/`); `.env` di-gitignore; Jooble key hanya dari env.
- SQL: seluruh query berparameter; nama kolom dinamis divalidasi terhadap `JOB_COLUMNS`; `LIMIT` di-cast `int`.
- Upload: batas 25 MB, ekstensi whitelist, dekode gagal → error terkendali, file sementara dihapus (`transcribe_temporary`). Nama file hanya dipakai untuk ekstensi dan dicatat sebagai teks; tidak ada path traversal karena tidak ada penulisan ke path dari input pengguna.
- XSS Streamlit: semua teks lowongan yang masuk `unsafe_allow_html` di-`html.escape`.
- Logging: URL dan kata kunci saja; tidak ada isi audio/data pribadi.
- Kegagalan sumber: retry terbatas, 403 tidak di-bypass, fallback ke SQLite (diuji).
- Database lock: `timeout=30`, WAL; tidak ada penulisan konkuren berat.
- Library rentan: tidak diaudit dengan pemindai CVE (pip-audit tidak terpasang) → **unresolved**, rekomendasi jalankan `pip-audit` sebelum pengumpulan.

## 4. Rencana perbaikan (FASE 3) dan cara rollback

| Urutan | Perubahan | File | Uji sebelum/sesudah |
|---|---|---|---|
| 1 | P0-1: data tidak diketahui **dikecualikan** oleh hard filter (dengan catatan "data tidak diketahui") dan dihitung terpisah (`excluded_unknown`) | `scoring.py`, `ranking.py`, `recommendations.py` | skrip reproduksi 3 lowongan + test baru `test_hard_filter_unknown_excluded` |
| 2 | P0-2: `orchestrator.run(transcription_id=...)` + halaman suara menyimpan transkripsi **sebelum** `run` | `orchestrator.py`, `voice_search.py` | test pipeline baru; cek `search_history.transcription_id` |
| 3 | P1-1: ubah label menjadi "indikator keyakinan model (exp avg_logprob), bukan akurasi" | `voice_search.py`, docstring | smoke test |
| 4 | P1-2: isi `records_valid/duplicate/invalid` per eksekusi; `scraper_eval` melaporkan duplicate rate per eksekusi dan per file | `orchestrator.py`, `run_scraper.py`, `job_database.py`, `scraper_eval.py` | eksekusi scraper 1 kata kunci; `evaluate_scraper()` |
| 5 | P2-1: prakompilasi pola kamus sekali (`functools.lru_cache`) | `entity_extractor.py`, `location_normalizer.py`, `data_cleaner.py` | benchmark 105 perintah; evaluasi NLP dev/holdout harus identik |
| 6 | P2-2: `use_container_width=True` → `width="stretch"` | `app/` | AppTest 9 halaman |
| 7 | P2-3: hapus `soundfile`; tambah `requirements-dev.txt` (psutil) | `requirements*.txt` | `pip check` |
| 8 | P2-5: tampilkan jumlah dikecualikan karena data tidak diketahui | `recommendations.py` | AppTest |

Rollback: setiap perubahan dibatasi pada file di atas; backup zip tersedia; pytest penuh dijalankan setelah tiap langkah. Tidak ada perubahan skema database, tidak ada penghapusan data, tidak ada penggantian teknologi.

## Lampiran A — Spot-check live adapter (17 Des 2026, kata kunci "data analyst", 1 halaman)

| Adapter | Status | Record | Valid | Bersih | Kedaluwarsa | Respons rata-rata | Total waktu | Kelengkapan gaji / mode kerja / kota / tanggal posting | Struktur berubah |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| Kalibrr | success | 15 | 15 | 15 | 0 | 779 ms | 0,8 s | 0% / 100% / 100% / 100% | tidak |
| LokerIndonesia | success | 9 | 9 | 9 | 9 (semua lama) | 1.874 ms | 36,7 s (1 daftar + 9 detail, jeda 2 s) | 56% / 0% / 100% / 100% | tidak |
| Dealls | success | 10 | 10 | 10 | 1 | 329 ms | 23,6 s (sitemap 1,6 MB + 10 detail) | 10% / 100% / 100% / 100% | tidak |
| Jooble | skipped | 0 | – | – | – | – | 0 s | – | – (API key belum diisi) |

Kesimpulan: ketiga adapter HTML berjalan dan diparsing penuh; waktu LokerIndonesia dan Dealls didominasi jeda rate limit per halaman detail (disengaja, etis). Kekosongan `work_mode` LokerIndonesia adalah keterbatasan sumber (JSON-LD JobPosting tidak memuat mode kerja), bukan kegagalan parser.
