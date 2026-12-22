# VoiceJob AI

**Perancangan Intelligent Decision Support System untuk Rekomendasi Lowongan Kerja di Indonesia Berbasis Speech Recognition dan Natural Language Processing (NLP) dengan Integrasi Web Scraping**

Proyek UAS Project-Based Learning mata kuliah Kecerdasan Buatan, Program Studi Teknik Informatika · Jalur 4 (Tema Mandiri) · Kelompok [XX].

## Deskripsi dan tujuan

VoiceJob AI menerima perintah suara Bahasa Indonesia (bercampur istilah pekerjaan berbahasa Inggris), memahami kebutuhan pencari kerja (posisi, lokasi, skill, pendidikan, pengalaman, jenis kerja, mode kerja, gaji), mengambil lowongan dari portal publik Indonesia yang mengizinkan scraping, membersihkan dan menyimpannya ke SQLite, lalu memeringkat lowongan dengan skor relevansi yang transparan. Target pengguna: mahasiswa tingkat akhir, fresh graduate, pencari kerja, dan profesional. Sistem memberi **dukungan keputusan**; keputusan akhir pada pengguna.

Tujuan proyek: (1) membangun pipeline end-to-end Speech Recognition → NLP → Web Scraping → Data Cleaning → SQLite → Recommendation Engine → Dashboard yang benar-benar terintegrasi; (2) mengukur kinerja setiap modul dengan metrik standar (WER, Precision/Recall/F1, Precision@K, parsing success rate); (3) menguji penerimaan pengguna (Black-Box dan UAT).

## Fitur

- Pilih lowongan di halaman **Rekomendasi Lowongan** untuk melihat detail dan perangkat teknologi pendukung. Sistem membaca judul, deskripsi, kualifikasi, serta skill lowongan, lalu memilih kategori dan mengurutkan produk berdasarkan bukti spesifikasi yang tersedia.

- Rekam suara di browser (`st.audio_input`), unggah audio (WAV/MP3/M4A/OGG/FLAC/WEBM), atau ketik teks sebagai fallback.
- Transkripsi Faster-Whisper (CPU, int8) berbahasa Indonesia dengan `initial_prompt` istilah pekerjaan, pengukuran waktu, koreksi transkripsi, validasi audio kosong/rusak/hening/terlalu besar.
- NLP rule-based: normalisasi (istilah C++, C#, .NET, CI/CD terlindungi), intent, ekstraksi 15 parameter, normalisasi lokasi Indonesia (38 provinsi, alias Jaksel/Tangsel/Jogja/Jabodetabek), gaji Rupiah (kata/angka/jt/Rp/rentang/USD/UMR), pendidikan, pengalaman, jenis dan mode kerja.
- Scraper modular dengan adapter Kalibrr, LokerIndonesia, Dealls (via sitemap resmi + halaman detail), **Karirhub Kemnaker** (portal resmi Kemnaker: daftar terbaru + halaman detail, ditambahkan 18 Des 2026), Jooble (API resmi, butuh API key gratis), dan **Remotive** (API resmi, lowongan remote internasional yang terbuka untuk Indonesia; opsional, cache 6 jam, atribusi sesuai ketentuan): rate limit, timeout, retry + exponential backoff, deteksi perubahan struktur, logging, dedup URL + fingerprint, lewati halaman detail yang sudah tersimpan ≤ 7 hari saat pencarian live, dataset raw & cleaned (CSV/JSON) + SQLite, mode live dan offline berlabel waktu data.
- Data cleaning: dedup URL & fingerprint lintas sumber, pembersihan HTML, normalisasi, validasi URL, filter Indonesia, penandaan kedaluwarsa, laporan kualitas data.
- Recommendation engine: TF-IDF + Cosine Similarity + Weighted Scoring (bobot di `config/scoring_weights.yaml`), normalisasi bobot aktif, skor netral untuk data tidak diketahui, filter wajib, kategori relevansi, alasan, skill cocok/belum, perbandingan baseline TF-IDF.
- Dashboard Streamlit 8 halaman berbahasa Indonesia: Dashboard, Pencarian Suara, Rekomendasi Lowongan, Database Lowongan, Riwayat Pencarian, Evaluasi Model, Pengujian UAT, Tentang Aplikasi. Filter, sorting, pagination.
- **Ekspor CSV dan Excel (.xlsx)** berdampingan di 6 halaman: hasil pencarian/filter database, rekomendasi, dataset raw & cleaned + laporan kualitas, log scraping, riwayat pencarian, evaluasi (NLP, WER, rekomendasi, scraper, riwayat evaluasi), rekap UAT, ringkasan dashboard. Workbook openpyxl terstruktur (judul, waktu ekspor WIB, header berformat, auto-filter, freeze panes, tipe tanggal/persen/angka, lembar Summary/Detail/Metrics/Catatan); disusun saat tombol diklik.
- Lowongan kedaluwarsa dihitung per hari ini saat dibaca (batas lamaran lewat atau > 180 hari) tanpa menghapus data; skrip backup/restore SQLite; konfigurasi deployment (Dockerfile, Hugging Face Space, cadangan database ke repo Dataset).
- Modul evaluasi yang dapat dijalankan: WER (JiWER), Intent Accuracy/P/R/F1, Precision@K/Recall@K/NDCG@K, metrik scraper.

## Arsitektur sistem

```
Suara / Unggah / Teks → Speech Recognition (Faster-Whisper) → NLP (intent + parameter JSON)
   → Web Scraping (Kalibrr, LokerIndonesia, Dealls, Karirhub, Jooble/Remotive API; rate limit, retry) → data/raw → Data Cleaning → data/cleaned + SQLite
   → Recommendation Engine (TF-IDF + Cosine + Weighted Scoring) → IDSS Ranking (skor, kategori, alasan)
   → Dashboard Streamlit; riwayat, transkripsi, hasil NLP, rekomendasi, log scraping, evaluasi, UAT → SQLite
```

Diagram lengkap (arsitektur, flowchart, use case, activity, sequence, ERD) dalam Mermaid: [docs/diagrams/diagrams.md](docs/diagrams/diagrams.md).

## Technology stack

Python 3.11.9 · Faster-Whisper 1.2.1 (CTranslate2 4.9.3) · scikit-learn 1.9.1 · pandas 3.1.2 · Requests 2.34.2 · BeautifulSoup4 4.15.0 + lxml 6.2.1 · Streamlit 1.68.0 · Plotly 7.2.0 · openpyxl 3.1.5 · SQLite (stdlib) · JiWER 4.0.0 · pytest 9.2.0. Versi lengkap dan terverifikasi di `requirements.txt`.

## Struktur direktori

```
UAS AI/
├── app/                      # Streamlit: main.py, pages/ (8 halaman), components/ (ui.py, state.py), assets/style.css
├── src/
│   ├── perception/           # speech_recognition.py (Faster-Whisper, validasi audio)
│   ├── nlp/                  # preprocessing, intent_classifier, entity_extractor, salary_parser,
│   │                         # location_normalizer, indonesia_regions, dictionaries, processor
│   ├── scraper/              # http_client, base_scraper, adapters/{kalibrr,lokerindonesia,dealls,karirhub,jooble,remotive}_adapter, data_cleaner, exporter
│   ├── recommendation/       # similarity (TF-IDF/cosine), scoring (weighted), ranking (IDSS)
│   ├── pipeline/             # orchestrator.py (end-to-end)
│   ├── database/             # schema.sql, connection.py, repository.py
│   ├── evaluation/           # speech_eval, nlp_eval, recommendation_eval, scraper_eval
│   ├── utils/                # logging_config, text, time_utils, excel_export (xlsx), db_sync (cadangan DB ke HF Dataset)
│   └── config.py
├── config/                   # settings.yaml, scoring_weights.yaml
├── data/                     # raw/, cleaned/, test_audio/, test_dataset/, voicejob.db
├── models/                   # cache model Whisper (diunduh otomatis)
├── scripts/                  # init_db.py, run_scraper.py, run_evaluation.py, backup_db.py, db_sync.py, deploy_hf_space.py, export_report.py, make_archive.py
├── tests/                    # pytest (unit, integrasi, smoke halaman) + fixtures HTML nyata
├── logs/                     # app.log, evaluation_*.json
├── docs/                     # analysis/, diagrams/, proposal/, report/, uat/, presentation/, deployment/
├── .streamlit/config.toml    # headless, batas unggah 25 MB, tanpa telemetry
├── Dockerfile · .dockerignore# image deployment (HF Spaces / Railway / VPS), model diunduh saat build
├── install.bat · run.bat     # instalasi & menjalankan aplikasi sekali klik
├── requirements.txt · .env.example · .gitignore · README.md
```

## System requirements

Windows 10/11 64-bit · Python 3.10–3.14 (versi pengujian 3.11; `install.bat` otomatis memakai versi yang tersedia) · RAM ≥ 8 GB (model `small`) · koneksi internet untuk instalasi, unduhan model pertama (~460 MB untuk `small`), dan mode live scraping · mikrofon (opsional; ada fallback unggah/teks) · Visual Studio Code + Git.

## Instalasi cepat (klik dua kali)

1. `install.bat` — mencari Python yang terpasang di PC (prioritas 3.11, lalu 3.12/3.13/3.10/3.14, minimal 3.10; bisa dipaksa dengan `set VOICEJOB_PYTHON=py -3.12`), membuat `.venv`, memasang `requirements.txt`, membuat `.env`, menginisialisasi SQLite, mengunduh model Whisper `small`, dan menawarkan pembangunan dataset awal (live scraping).
2. `run.bat` — menjalankan aplikasi di `http://localhost:8501` (port lain: `run.bat 8502`). Tekan Ctrl+C untuk berhenti.

Keduanya aman dijalankan berulang: venv dan model yang sudah ada dipakai ulang. Bila versi pin di `requirements.txt` gagal pada versi Python tertentu, `install.bat` otomatis mencoba `requirements-flexible.txt` (tanpa pin). Langkah manual yang setara ada di bawah.

## Instalasi manual (Windows PowerShell)

```powershell
# 1. Masuk ke folder tempat proyek diekstrak/di-clone (sesuaikan dengan lokasi di PC Anda)
cd "C:\path\ke\Kelompok_XX_Project_AI"

# 2. Buat dan aktifkan virtual environment Python 3.11
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
# jika eksekusi skrip diblokir: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Pasang dependensi
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 4. Konfigurasi environment (opsional)
Copy-Item .env.example .env

# 5. Inisialisasi database SQLite (membuat 9 tabel + daftar sumber)
python scripts\init_db.py

# 6. Unduh model Whisper 'small' lebih dulu agar demo tidak menunggu (opsional)
python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root='models')"

# 7. Bangun dataset awal (live scraping, sumber yang diizinkan robots.txt)
python scripts\run_scraper.py --keywords-file data\test_dataset\scrape_keywords.txt --sources kalibrr lokerindonesia dealls --pages 2
python scripts\run_scraper.py --keywords "*" --sources karirhub --pages 10      # daftar terbaru Karirhub (tanpa pencarian kata kunci)
python scripts\run_scraper.py --keywords "*" --sources remotive                # opsional: remote internasional (maks. 4 req/hari)

# 8. Jalankan aplikasi
streamlit run app\main.py
```

Aplikasi terbuka di `http://localhost:8501`. Jika FFmpeg tidak terpasang, tidak masalah: dekode audio memakai PyAV yang dibundel Faster-Whisper.

## Konfigurasi environment

`config/settings.yaml` (model default, bahasa, batas ukuran/durasi audio, rate limit, timeout, retry, sumber default, usia maksimal lowongan, `skip_known_days`, batas detail Karirhub, cache Remotive) dan `config/scoring_weights.yaml` (bobot kriteria, skor netral data tidak diketahui, ambang kategori). Variabel `.env` (lihat `.env.example`): `VOICEJOB_DB_PATH`, `VOICEJOB_WHISPER_MODEL`, `VOICEJOB_WHISPER_DEVICE`, `VOICEJOB_WHISPER_COMPUTE`, `VOICEJOB_SCRAPER_RATE_LIMIT_SEC`, `VOICEJOB_SCRAPER_MAX_PAGES`, `VOICEJOB_LOG_LEVEL`, dan opsional `VOICEJOB_JOOBLE_API_KEY` (daftar gratis di https://id.jooble.org/api/about; tanpa key sumber Jooble dilewati). Untuk hosting tanpa disk permanen: `VOICEJOB_HF_DATASET_REPO` + `HF_TOKEN` mengaktifkan cadangan otomatis SQLite ke repo Dataset privat (kosong = nonaktif). Tidak ada credential lain yang dibutuhkan.

`VOICEJOB_PRODUCTS_DB_PATH` mengatur lokasi katalog SQLite produk. Nilai default adalah `data/products.db`, terpisah dari database lowongan `data/voicejob.db`.

## Penggunaan data produk teknologi lama

Pada **Pencarian Suara**, pakai mikrofon atau unggah audio, lalu pilih **Transkripsi & ekstraksi NLP**. Untuk input teks, ketik perintah dan pilih **Cari lowongan**. Setelah hasil tersedia, buka **Rekomendasi Lowongan** dan pilih satu lowongan pada **Pilih lowongan untuk melihat detail**. Produk muncul di bawah deskripsi, kualifikasi, dan skill lowongan. Jika data produk kosong atau tidak ada kecocokan, halaman memberi status rekomendasi dan detail lowongan tetap tersedia.

Snapshot yang disertakan di `../technology-scraper/data/scraper.db` memiliki tabel `products` kosong. Katalog awal juga kosong sampai tersedia snapshot scraping lama yang berisi produk asli. Gunakan perintah berikut dari direktori `voicejob-ai` saat snapshot tersebut tersedia.

```powershell
python -m src.products --source '..\technology-scraper\data\scraper.db'
# Untuk snapshot lain, tentukan lokasi file SQLite yang berisi tabel products.
python -m src.products --source 'E:\dataset\scraper.db'
```

Importer mengambil tabel `products` melalui koneksi baca saja dan menulis ke katalog VoiceJob AI dalam satu transaksi. Indeks unik mencegah pengulangan identitas sumber atau URL kanonis. Rekaman lama yang diimpor ulang tidak menimpa rekaman dengan timestamp yang lebih baru. Jika katalog tujuan sudah berisi skema, importer menyalin cadangan ke `data/backups/` sebelum menulis. Opsi `--target` dapat dipakai untuk katalog uji terpisah. CLI mencetak jumlah baris yang dibaca, ditambah, diperbarui, dilewati, dan gagal dinormalisasi.

Tabel katalog menyimpan identitas produk dan marketplace, nama, kategori aplikasi, merek, harga, mata uang, spesifikasi, URL produk dan gambar, waktu pengambilan, serta rekaman sumber untuk keterlacakan. Importer mempertahankan rekaman yang memiliki identitas tetapi belum bisa diklasifikasikan. Produk tersebut tidak ikut pemeringkatan kategori. Produk tanpa harga, spesifikasi, atau tautan menampilkan status yang sesuai. Data produk yang diduga fixture dari audit, termasuk MockMarket, tidak dimasukkan ke katalog.

| Modul | Peran |
| --- | --- |
| `src/products/importer.py` dan `src/products/normalization.py` | Membaca SQLite lama, mencadangkan tujuan, menormalkan data, dan mendeduplikasi hasil impor. |
| `database/products.sql` dan `src/products/repository.py` | Mendefinisikan dan membaca tabel katalog produk. |
| `config/job_product_rules.yaml` dan `src/products/recommendation.py` | Menentukan kategori, alasan, dan urutan berdasarkan bukti dari lowongan dan data spesifikasi. |
| `app/components/job_detail.py` | Menampilkan detail dan rekomendasi dari lowongan yang dipilih. |

Jalankan `python -m pytest -q tests/test_product_integration.py` untuk memeriksa fitur produk, atau `python -m pytest -q` untuk suite VoiceJob AI. Uji memakai data sementara yang tidak tampil pada katalog aplikasi. Lihat [laporan audit](../project-docs/audit.md) dan [diagram integrasi](../project-docs/integration-diagram.md).

## Menjalankan scraper, pengujian, dan evaluasi

```powershell
# Scraper mandiri (menambah data; raw -> cleaned -> SQLite)
python scripts\run_scraper.py --keywords "data analyst" "perawat" --sources kalibrr lokerindonesia dealls --pages 2

# Pengujian otomatis (unit, integrasi, smoke halaman Streamlit, regresi audit)
python -m pytest -q

# Alat pengembangan opsional (benchmark RAM/CPU): python -m pip install -r requirements-dev.txt

# Evaluasi modul (hasil ke logs\evaluation_*.json dan tabel evaluation_results)
python scripts\run_evaluation.py --modules nlp scraper
python scripts\run_evaluation.py --modules speech --model small     # butuh audio di data\test_audio
python scripts\run_evaluation.py --modules recommendation            # butuh relevance_labels.csv terisi
```

Evaluasi juga dapat dijalankan dari halaman **Evaluasi Model** di aplikasi.

```powershell
# Ekspor laporan / proposal / template UAT dari Markdown ke DOCX format skripsi (A4, Times New Roman 12 pt, spasi 1,5)
python scripts\export_report.py --input docs\report\laporan_bab1-5.md --output docs\report\Kelompok_XX_Laporan_AI.docx
python scripts\export_report.py --input docs\uat\uat_instrument.md --output docs\uat\UAT_Report_template.docx
# PDF: buka DOCX di Word lalu Save as PDF, atau tambahkan --pdf setelah `pip install docx2pdf`

# Arsip pengumpulan tanpa .venv, models, .env, log (ganti XX dengan nomor kelompok)
python scripts\make_archive.py --kelompok XX

# Backup / pemulihan database (API backup SQLite; aman saat aplikasi berjalan)
python scripts\backup_db.py --keep 10
python scripts\backup_db.py --restore backups\voicejob_YYYYMMDD_HHMMSS.db
```

## Deployment (online)

Rekomendasi: **Hugging Face Spaces (Docker, CPU basic gratis 2 vCPU / 16 GB)** dengan cadangan database ke repo Dataset privat; alternatif berbayar dengan volume persisten: Railway. Kebutuhan terukur: RAM puncak 516 MB saat transkripsi `small`, model 464 MB (diunduh saat build), tanpa GPU/FFmpeg wajib. Evaluasi platform, langkah, dan checklist verifikasi: [docs/deployment/panduan_deployment.md](docs/deployment/panduan_deployment.md).

```powershell
hf auth login                                                   # token write dari https://huggingface.co/settings/tokens
python scripts\deploy_hf_space.py --space <user>/voicejob-ai --dataset <user>/voicejob-db
```

Status 18 Des 2026: konfigurasi siap dan diuji lokal; deployment ke URL publik belum dieksekusi (butuh login akun hosting).

## Dataset uji

- `data/test_dataset/nlp_test_commands.csv` (75 perintah, dataset pengembangan) dan `nlp_test_commands_holdout.csv` (30 perintah, tidak dipakai untuk tuning) dengan ground truth yang dapat dikoreksi anggota.
- `data/test_dataset/speech_references.csv`: 30 kalimat referensi (kondisi normal, noise, cepat, lambat, istilah Inggris, pendek, panjang). Rekam audio anggota kelompok atas persetujuan bersama ke `data/test_audio/<file_name>` sesuai kolom `file_name`.
- `data/test_dataset/relevance_queries.csv` + `relevance_labels.csv`: pelabelan relevansi manual (0/1/2) untuk Precision@K/NDCG@K.
- `data/raw/jobs_raw.*` dan `data/cleaned/jobs_cleaned.*`: hasil scraping aktual (bertambah setiap eksekusi).

## Troubleshooting

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `Activate.ps1 cannot be loaded` | ExecutionPolicy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Unduhan model lambat/gagal | Koneksi HuggingFace | Ulangi langkah 6; model disimpan di `models/` |
| Transkripsi lambat | CPU terbatas | Pilih model `base`/`tiny` di Pengaturan pemrosesan |
| "Audio hening" / "rusak" | Mikrofon tidak merekam / file bukan audio | Cek izin mikrofon browser; pakai unggah audio atau teks |
| Scraping status `failed` | Internet putus / sumber menolak / struktur berubah | Gunakan mode offline; cek `logs/app.log`; perbarui adapter jika `structure_warning` |
| Dashboard kosong | Database belum terisi | Jalankan `scripts/run_scraper.py` atau form scraper di halaman Database |
| Zona waktu salah | tzdata | `pip install tzdata` (sudah di requirements) |

## Keterbatasan sistem

Kalibrr tidak menyediakan pagination server-side (15 lowongan per kata kunci); Dealls diambil dari sitemap (maks. 10 detail per kata kunci) karena pencariannya client-side; Karirhub tidak menyediakan pencarian kata kunci di luar `/api/` (dilarang robots) sehingga adapter hanya menyaring judul dari halaman daftar terbaru; Remotive hanya menyediakan belasan lowongan di API publiknya; Arbeitnow (0 lowongan Indonesia) dan Adzuna (butuh API key, tanpa cakupan Indonesia) tidak diintegrasikan; Karir Jakarta dan JobStreet tidak dipakai karena ToS/robots melarang; banyak lowongan LokerIndonesia berumur lama (ditandai kedaluwarsa); kamus NLP bersifat rule-based; WER bergantung kualitas audio; bobot dan ambang kategori rekomendasi adalah rancangan awal yang harus dievaluasi dengan dataset relevansi berlabel; skor relevansi bukan probabilitas diterima bekerja.

## Etika penggunaan data

robots.txt dan Terms of Use setiap sumber diperiksa (lihat `docs/analysis/source_feasibility.md`); tidak ada bypass CAPTCHA/login/anti-bot; rate limit dan retry terbatas; hanya atribut lowongan publik yang disimpan; audio pengguna tidak disimpan permanen dan memerlukan persetujuan; tidak ada pemeringkatan berdasarkan agama, ras, jenis kelamin; data responden UAT anonim.

## Kontribusi anggota

| Nama | NIM | Peran | Modul / file utama |
|---|---|---|---|
| [Nama 1] | [NIM] | Speech Recognition & WER | `src/perception`, `src/evaluation/speech_eval.py`, dataset audio |
| [Nama 2] | [NIM] | NLP | `src/nlp`, dataset perintah uji |
| [Nama 3] | [NIM] | Web Scraping & Data Cleaning | `src/scraper`, analisis sumber |
| [Nama 4] | [NIM] | Recommendation, Database, UI, UAT, laporan | `src/recommendation`, `src/database`, `app`, `docs` |

Riwayat commit Git tiap anggota menjadi bukti kontribusi; commit dilakukan oleh anggota masing-masing.

## Dokumen pendukung

`docs/analysis` (analisis requirement, kelayakan sumber, master plan, RTM, audit rubrik dosen, audit teknis 17 Des, dan **`audit_fase1-5_20261218.md`**: audit–optimasi–integrasi sumber–pengujian–deployment 18 Des dengan benchmark sebelum/sesudah dan matriks rubrik terbaru) · `docs/deployment` (panduan deployment) · `docs/diagrams` · `docs/proposal` (Lampiran A) · `docs/uat` (Black-Box, instrumen UAT, template UAT_Report) · `docs/report` (draf Bab 1–5) · `docs/presentation` (outline slide, naskah video, skenario live demo, pertanyaan dosen).
