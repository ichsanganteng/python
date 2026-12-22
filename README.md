# VoiceJob AI

**Perancangan Intelligent Decision Support System untuk Rekomendasi Lowongan Kerja di Indonesia Berbasis Speech Recognition dan Natural Language Processing (NLP) dengan Integrasi Web Scraping, dilengkapi Rekomendasi Produk Teknologi Pendukung Pekerjaan (offline SQLite dan live provider online).**

Proyek UAS Project-Based Learning mata kuliah Kecerdasan Buatan, Program Studi Teknik Informatika · Jalur 4 (Tema Mandiri) · Kelompok [XX].

## Deskripsi dan tujuan

VoiceJob AI menerima perintah suara Bahasa Indonesia (bercampur istilah pekerjaan berbahasa Inggris), memahami kebutuhan pencari kerja (posisi, lokasi, skill, pendidikan, pengalaman, jenis kerja, mode kerja, gaji), mengambil lowongan dari portal publik Indonesia yang mengizinkan scraping, membersihkan dan menyimpannya ke SQLite, lalu memeringkat lowongan dengan skor relevansi yang transparan. Setelah pengguna memilih satu lowongan, sistem menganalisis judul, deskripsi, kualifikasi, dan skill lowongan untuk menentukan kategori kebutuhan perangkat kerja (laptop, monitor, SSD, perangkat jaringan, alat instalasi jaringan, server, NAS, UPS, keyboard, pen tablet, firewall) dan menampilkan produk nyata: dari **katalog SQLite lokal** (mode offline) atau dari **provider online** (mode live). Sistem memberi **dukungan keputusan**; keputusan akhir pada pengguna.

Tujuan proyek: (1) pipeline end-to-end Speech Recognition → NLP → Web Scraping → Data Cleaning → SQLite → Recommendation Engine → Dashboard yang benar-benar terintegrasi; (2) rekomendasi produk teknologi yang relevan, bersumber jelas, dan tidak dikarang; (3) pengukuran kinerja modul (WER, Precision/Recall/F1, Precision@K, parsing success rate); (4) pengujian penerimaan pengguna (Black-Box dan UAT); (5) alur kontribusi dataset yang aman untuk seluruh anggota tim.

## Fitur

- **Dua mode data yang terpisah tegas** (sidebar): *Dataset offline (SQLite)* membaca `data/voicejob.db` dan `data/products.db` tanpa akses internet; *Live scraping* memanggil adapter lowongan online dan provider produk online, melaporkan status setiap sumber, dan **tidak** diam-diam memakai data offline sebagai hasil live.
- Rekam suara di browser, unggah audio (WAV/MP3/M4A/OGG/FLAC/WEBM), atau ketik teks; transkripsi Faster-Whisper (CPU, int8) Bahasa Indonesia dengan koreksi dan validasi audio.
- NLP rule-based: normalisasi, intent, 15 parameter (posisi, lokasi 38 provinsi, skill, gaji Rupiah, pendidikan, pengalaman, jenis dan mode kerja).
- Scraper lowongan modular: Kalibrr, LokerIndonesia, Dealls, Karirhub Kemnaker, Jooble (API, key opsional), Remotive (API): rate limit, timeout, retry + backoff, deteksi perubahan struktur, logging, dedup, dataset raw dan cleaned (CSV/JSON) + SQLite.
- Recommendation engine lowongan: TF-IDF + Cosine Similarity + Weighted Scoring, filter wajib, kategori relevansi, alasan, baseline.
- **Rekomendasi perangkat berdasarkan jabatan** menggunakan 15 kategori dan 124 jabatan di SQLite. Detail lowongan menampilkan profil skill dan software, spesifikasi MINIMUM dan STANDARD, perangkat pendukung, serta alasan per produk. Admin dapat menambah, mengubah, menonaktifkan dan memetakan jabatan.
- **Generator kata kunci produk dinamis** (Indonesia/Inggris, spesifik, tanpa duplikat, dipicu bukti lowongan seperti "mikrotik" → `router mikrotik`).
- **Provider produk live** dengan adapter terpisah: Plaza IT (toko komputer resmi, HTML server-side yang diizinkan robots.txt, tanpa API key), Google Shopping via SerpAPI / Serper.dev (API key), eBay Browse API (API resmi, key). Setiap produk memuat nama, harga, sumber, URL, gambar (bila ada), deskripsi (bila ada), waktu pengambilan, kategori.
- **Validasi dan ranking produk**: nama harus menyebut jenis perangkat, aksesori/suku cadang ditolak, CCTV hanya bila lowongan menyebut CCTV, capture card bukan laptop, detektor asap bukan monitor; URL/harga/mata uang divalidasi; duplikat (URL kanonis, nama+toko) dibuang; skor fungsi/skill/deskripsi/kelengkapan/kualitas sumber dengan alasan per produk; keberagaman per keluarga produk.
- **Caching live** (SQLite terpisah `data/cache/`, TTL 6 jam, maks. 400 entri), timeout per permintaan, penanganan error per provider, tombol **Coba ulang / ambil data terbaru**.
- UI Streamlit 10 halaman: Dashboard, Pencarian Suara, Rekomendasi Lowongan (detail + produk), Database Lowongan, **Katalog Produk** (status katalog offline, provider, cache, panduan impor), **Admin Data** (impor XLSX/CSV dengan preview dan konfirmasi, riwayat impor, statistik database, template, unduh cadangan), Riwayat Pencarian, Evaluasi Model, Pengujian UAT, Tentang Aplikasi. Indikator mode: *Offline: Dataset lokal aktif* / *Live: Live data aktif*.
- **Impor dataset anggota tim** (CSV/JSON/JSONL/XLSX) untuk lowongan dan produk dengan `--dry-run`, validasi per baris, backup otomatis, dedup, laporan JSON; **laporan database**; **optimasi katalog** tanpa menghapus data; **bundel distribusi database** dengan checksum dan pemeriksaan skema.
- Ekspor CSV/Excel, evaluasi (WER, intent, P@K/NDCG@K, scraper), UAT, backup/restore, Dockerfile dan panduan deployment.

## Arsitektur sistem

```
Suara / Unggah / Teks → Speech Recognition (Faster-Whisper) → NLP (intent + parameter)
   ├─ OFFLINE: SQLite data/voicejob.db (lowongan) ──────────────────────────────┐
   └─ LIVE   : adapter lowongan online → data/raw → cleaning → data/cleaned + SQLite ─┤
                                                                                   ▼
   Recommendation Engine lowongan (TF-IDF + Cosine + Weighted Scoring) → Rekomendasi Lowongan → pilih lowongan
                                                                                   ▼
   Master jabatan SQLite → profil MINIMUM/STANDARD + perangkat pendukung → kata kunci produk
   ├─ OFFLINE: ProductRepository(data/products.db) → validasi → ranking → kartu produk
   └─ LIVE   : LiveProductService → cache TTL → provider [Plaza IT | SerpAPI | Serper | eBay]
               → validasi → dedup → skor → kartu produk + status per sumber + coba ulang
```

Panduan master jabatan, spesifikasi, impor, dan backup tersedia di [Rekomendasi perangkat berdasarkan jabatan](docs/JOB_HARDWARE.md). Rincian provider dan alur aplikasi tersedia di [Sumber produk live](docs/LIVE_PRODUCT_SOURCES.md) dan [diagram arsitektur](docs/diagrams/diagrams.md).

## Technology stack

Python 3.11 · Faster-Whisper 1.2.1 · scikit-learn 1.9.1 · pandas 3.1.2 · Requests 2.34.2 · BeautifulSoup4 4.15.0 + lxml 6.2.1 · Streamlit 1.68.0 · Plotly 7.2.0 · PyYAML · openpyxl · SQLite (stdlib) · JiWER · pytest 9.2.0. Versi lengkap di `requirements.txt`.

## Struktur direktori

```
voicejob-ai/
├── app/                      # Streamlit: main.py (sidebar mode data), pages/ (9 halaman), components/ (ui, state, job_detail)
├── src/
│   ├── perception/           # speech_recognition.py
│   ├── nlp/                  # preprocessing, intent, entity, salary, location, dictionaries, processor
│   ├── scraper/              # http_client, base_scraper, adapters/ (kalibrr, lokerindonesia, dealls, karirhub, jooble, remotive), data_cleaner, exporter
│   ├── recommendation/       # similarity, scoring, ranking (lowongan)
│   ├── pipeline/             # orchestrator.py (live/offline lowongan; flag live_fetched_count/live_fallback)
│   ├── database/             # schema.sql, connection, repository, maintenance (backup/laporan), job_import, bundle
│   ├── products/             # categories, normalization, recommendation, keywords, quality, service (pemilih mode),
│   │   │                     # importer, dataset_import, optimize, repository, discovery (tautan pencarian), tech_scraper_bridge
│   │   └── live/             # base, cache, plazait, serpapi_shopping, serper_shopping, ebay_browse, service
│   ├── evaluation/ · utils/  # evaluasi modul; logging, teks, waktu, excel, datasets (pembaca CSV/JSON/XLSX), db_sync
│   └── config.py
├── config/                   # settings.yaml (paths, scraper, products.live), scoring_weights.yaml,
│                             # job_product_rules.yaml (kebutuhan → kategori), product_categories.yaml (kategori, validasi, kata kunci)
├── database/products.sql     # skema katalog produk
├── data/                     # voicejob.db, products.db (tidak di Git), raw/, cleaned/, cache/ (live), import/{jobs,products,templates}/, test_dataset/
├── scripts/                  # init_db, run_scraper, run_evaluation, backup_db, import_jobs, import_products, db_report,
│                             # optimize_products_db, db_bundle, export_report, make_archive, deploy_hf_space, db_sync
├── tests/                    # 239 tes pytest (unit, integrasi, smoke halaman, pemisahan mode, provider live, impor dataset) + fixtures
├── docs/                     # DATA_CONTRIBUTION_GUIDE, JOB_DATA_SCHEMA, PRODUCT_DATA_SCHEMA, LIVE_PRODUCT_SOURCES,
│                             # DATABASE_DISTRIBUTION, analysis/, diagrams/, deployment/, proposal/, report/, uat/, presentation/
├── backups/ · logs/          # cadangan SQLite (otomatis sebelum impor/optimasi); log aplikasi, logs/import/, laporan optimasi
├── pytest.ini · .streamlit/  # testpaths=tests; konfigurasi Streamlit
├── Dockerfile · install.bat · run.bat · requirements*.txt · .env.example · .gitignore
```

> Folder `voicejob-ai-dynamic-product-discovery/` adalah salinan lama dari patch sebelumnya (bukan bagian aplikasi); `pytest.ini` mengabaikannya.

## Persyaratan dan instalasi

Windows 10/11 64-bit · Python 3.11 (diuji; `install.bat` menerima 3.10–3.14) · RAM ≥ 8 GB · internet untuk instalasi, unduhan model Whisper pertama (~460 MB untuk `small`), dan mode live · mikrofon opsional.

Instalasi cepat: `install.bat` lalu `run.bat` (aplikasi di `http://localhost:8501`). Manual:

```powershell
cd "C:\path\ke\voicejob-ai"
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1              # bila diblokir: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env               # isi API key provider live bila punya (opsional)
python scripts\init_db.py                 # membuat skema data\voicejob.db
# Dataset awal: terima bundel database dari tim (docs\DATABASE_DISTRIBUTION.md) ATAU scraping sendiri:
python scripts\run_scraper.py --keywords-file data\test_dataset\scrape_keywords.txt --sources kalibrr lokerindonesia dealls --pages 2
streamlit run app\main.py
```

> Catatan: bila `.venv` dibuat di komputer lain, `.venv\pyvenv.cfg` menunjuk ke Python yang tidak ada. Buat ulang venv (`py -3.11 -m venv .venv`) atau perbaiki baris `home =` agar menunjuk ke instalasi Python 3.11 lokal.

## Menjalankan aplikasi dan tes

```powershell
streamlit run app\main.py                  # aplikasi
python -m pytest -q                        # seluruh tes (251 lulus, 21 Des 2026, tanpa jaringan)
python -m pytest -q tests\test_data_mode_separation.py tests\test_live_products.py tests\test_dataset_import.py
python scripts\run_evaluation.py --modules nlp scraper
```

## Mode data

### Offline — *Dataset lokal aktif*

- Lowongan dibaca dari `data/voicejob.db` (tabel `jobs`, skema `src/database/schema.sql`); produk dari `data/products.db` (tabel `products`, skema `database/products.sql`). Lokasi dapat diubah lewat `VOICEJOB_DB_PATH` / `VOICEJOB_PRODUCTS_DB_PATH`.
- Tidak ada permintaan jaringan: tes `tests/test_data_mode_separation.py` memblokir `requests`/`socket` dan memastikan jalur offline tetap berjalan; objek provider live tidak pernah dibuat.
- Bila tidak ada produk yang cocok, halaman menampilkan pesan dan tautan pencarian manual (ditandai bukan hasil pengambilan).
- Memperbarui dataset: impor file anggota tim (bagian berikut), `scripts/run_scraper.py` (lowongan), atau bundel database tim. Backup: `python scripts\backup_db.py --keep 10` (lowongan); katalog produk dicadangkan otomatis oleh importer/optimasi ke `backups/`.

### Live — *Live data aktif*

- Lowongan: adapter online (`sources` di pengaturan pencarian). Hasil baru digabung dengan lowongan tersimpan yang relevan; aplikasi menampilkan jumlah lowongan yang benar-benar diambil online dan **memperingatkan** bila scraping tidak menghasilkan lowongan baru (kandidat berasal dari data tersimpan).
- Produk: `LiveProductService` memanggil provider aktif untuk setiap kata kunci. Provider dan dasar aksesnya:

| Provider | Butuh key | Dasar akses |
|---|---|---|
| Plaza IT (plazait.co.id) | tidak | robots.txt mengizinkan halaman kategori/produk; pencarian situs dilarang → disaring lokal; JSON-LD Product; jeda 2 s; cache 6 jam |
| Google Shopping (SerpAPI) | `VOICEJOB_SERPAPI_KEY` | API resmi pihak ketiga, `gl=id`, `hl=id` |
| Google Shopping (Serper.dev) | `VOICEJOB_SERPER_API_KEY` | API `POST /shopping` |
| eBay Browse API | `VOICEJOB_EBAY_CLIENT_ID` + `VOICEJOB_EBAY_CLIENT_SECRET` | API resmi marketplace (OAuth client credentials) |

- Cara mengetahui pengambilan berhasil: panel status di detail lowongan (status, produk ditemukan/ditampilkan, waktu, tabel per sumber, sumber gagal, produk ditolak validasi, provider belum dikonfigurasi). Status `failed` tidak digantikan data offline; tersedia tombol **Coba ulang** dan pengguna dapat kembali ke mode offline di sidebar.
- Batasan: Plaza IT adalah satu toko (stok/merek terbatas, spesifikasi di daftar sering kosong); provider berbasis key butuh akun dan kuota; tidak ada bypass CAPTCHA/login/anti-bot; sumber yang menolak (403/429) dilaporkan gagal. Rincian: [docs/LIVE_PRODUCT_SOURCES.md](docs/LIVE_PRODUCT_SOURCES.md).

Konfigurasi di `config/settings.yaml` → `products` (`offline_limit`, `live.limit`, `max_keywords`, `request_timeout_sec`, `rate_limit_sec`, `cache_ttl_minutes`, `cache_max_entries`, `providers.*.enabled`).

## Menambahkan dataset (anggota tim)

**Lewat aplikasi**, set `VOICEJOB_ADMIN_PASSWORD` di `.env` atau environment server dan masuk ke **Admin Data**. Pilih *Import Lowongan*, *Import Produk* atau *Master Jabatan*. Unduh template XLSX/CSV dari *Template & Backup*. Unggah file hingga 25 MB, periksa preview, pilih apakah baris existing boleh diperbarui, lalu konfirmasi. Aplikasi mencadangkan SQLite, menyimpan baris valid dalam transaksi, dan mencatat ringkasannya di `import_history`. Data utama tetap tersedia setelah restart dan setelah riwayat impor dihapus. [Panduan impor dan format master](docs/JOB_HARDWARE.md#impor-xlsx-dan-csv)

**Lewat terminal.** Panduan lengkap langkah demi langkah: [docs/DATA_CONTRIBUTION_GUIDE.md](docs/DATA_CONTRIBUTION_GUIDE.md). Skema kolom: [docs/JOB_DATA_SCHEMA.md](docs/JOB_DATA_SCHEMA.md) dan [docs/PRODUCT_DATA_SCHEMA.md](docs/PRODUCT_DATA_SCHEMA.md). Template: `data/import/templates/`.

```powershell
# Lowongan (CSV/JSON/JSONL/XLSX; kolom wajib job_title, job_url)
python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a --dry-run
python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a

# Produk (kolom wajib product_name, product_url)
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia --dry-run
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia

# Snapshot SQLite scraper lama (tabel products) dan laporan database
python -m src.products --source E:\dataset\scraper.db
python scripts\db_report.py
```

Keluaran impor: dibaca, valid, ditolak (alasan per baris), duplikat, ditambahkan, diperbarui, tidak berubah, tanpa kategori, total, lokasi backup, laporan JSON di `logs/import/`.

## Database, distribusi, dan optimasi

- `data/voicejob.db` menyimpan lowongan dan master jabatan, `data/products.db` menyimpan katalog offline, dan `data/cache/` menyimpan respons provider sementara. Dataset impor, laporan, dan cadangan menggunakan `data/import/`, `logs/import/` dan `backups/`. Instalasi lokal memiliki SQLite masing-masing. Tim dapat memakai database bersama dengan menjalankan aplikasi pada satu server yang memakai disk persisten. [Panduan distribusi database](docs/DATABASE_DISTRIBUTION.md)
- Optimasi katalog (20 Des 2026, `python scripts\optimize_products_db.py`): 25.017 baris tetap; ukuran 54,06 MB → 29,06 MB; `source_record` 20,52 MB → 3,23 MB (JSON ringkas: hanya kategori/identitas versi sumber, tanpa salinan kolom); 363 baris diklasifikasi ulang (305 "monitor" yang ternyata detektor asap/kamera/GPS tracker → tanpa kategori; 3 DVR "ssd" dan 1 capture card "laptop" → tanpa kategori; +28 UPS, +15 firewall, +10 perangkat jaringan); indeks `idx_products_scraped_at`; VACUUM setelah backup `backups/products_before_optimize_20261220_192722.db`. Laporan: `logs/products_optimize_20261220_192731.json`.
- Katalog lama berisi dataset Security/CCTV (24.939 baris tanpa kategori perangkat kerja; kategori versi sumber tetap tersimpan di `source_record.source_category`). Baris ini tetap disimpan sebagai aset, tetapi rekomendasi offline hanya memakai baris berkategori; perkaya katalog lewat impor dataset produk kerja (laptop, monitor, jaringan, dst.).

## Konfigurasi environment

`config/settings.yaml`, `config/scoring_weights.yaml`, `config/job_product_rules.yaml`, `config/product_categories.yaml`. Variabel `.env` (lihat `.env.example`): `VOICEJOB_DB_PATH`, `VOICEJOB_PRODUCTS_DB_PATH`, `VOICEJOB_WHISPER_*`, `VOICEJOB_SCRAPER_*`, `VOICEJOB_LOG_LEVEL`, `VOICEJOB_JOOBLE_API_KEY`, `VOICEJOB_SERPAPI_KEY`, `VOICEJOB_SERPER_API_KEY`, `VOICEJOB_EBAY_CLIENT_ID`, `VOICEJOB_EBAY_CLIENT_SECRET`, `VOICEJOB_EBAY_ENV`, `VOICEJOB_HF_DATASET_REPO`, `HF_TOKEN`. Jangan commit `.env`.

## Deployment, dataset uji, troubleshooting

Deployment: [docs/deployment/panduan_deployment.md](docs/deployment/panduan_deployment.md) (Hugging Face Spaces/Docker; `scripts/deploy_hf_space.py`). Dataset uji: `data/test_dataset/` (perintah NLP, referensi suara, label relevansi). 

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `No Python at ...` saat menjalankan `.venv` | venv dibuat di komputer lain | buat ulang venv atau perbaiki `home =` di `.venv\pyvenv.cfg` |
| Produk live "belum dikonfigurasi" | API key kosong | isi `.env`; Plaza IT tetap aktif tanpa key |
| Produk live `failed` / `blocked` | jaringan putus / sumber menolak | tekan Coba ulang; cek `logs/app.log`; pilih mode offline |
| Produk offline kosong | katalog belum berisi produk kerja berkategori | impor dataset produk (`scripts/import_products.py`) |
| Scraping lowongan `failed` | internet / sumber / struktur berubah | mode offline; perbarui adapter bila `structure_warning` |
| Unduhan model lambat | koneksi HuggingFace | ulangi; model di `models/` |

## Keterbatasan sistem

Kalibrr tanpa pagination server-side; Dealls via sitemap; Karirhub tanpa pencarian kata kunci (filter judul); Remotive belasan lowongan; JobStreet/Glints/Karir Jakarta tidak dipakai karena ToS/robots. Produk live: satu toko tanpa key (Plaza IT) + API berbayar/berkuota opsional; marketplace besar Indonesia melarang pencarian oleh robot sehingga hanya disediakan tautan pencarian manual. Kamus NLP rule-based; WER bergantung audio; bobot/ambang rekomendasi adalah rancangan awal; skor relevansi bukan probabilitas diterima.

## Keamanan akses

**Admin Data** mengharuskan kata sandi yang dikonfigurasi di server. Pengaturan yang kosong menutup seluruh operasi admin, termasuk unduhan cadangan. Pengguna umum dapat membuka fitur pencarian dan rekomendasi. Gunakan kontrol akses pada deployment publik jika perlu identitas admin per pengguna.

## Etika penggunaan data

robots.txt dan ketentuan setiap sumber diperiksa dan dicatat (`docs/analysis/source_feasibility.md`, `docs/LIVE_PRODUCT_SOURCES.md`); tidak ada bypass CAPTCHA/login/anti-bot; rate limit, timeout, retry terbatas, cache; hanya atribut publik yang disimpan; atribusi dan tautan ke sumber asli; audio pengguna tidak disimpan permanen; tidak ada pemeringkatan berdasarkan agama, ras, jenis kelamin; data UAT anonim.

## Kontribusi anggota

| Nama | NIM | Peran | Modul / file utama |
|---|---|---|---|
| [Nama 1] | [NIM] | Speech Recognition & WER | `src/perception`, `src/evaluation/speech_eval.py`, dataset audio |
| [Nama 2] | [NIM] | NLP | `src/nlp`, dataset perintah uji |
| [Nama 3] | [NIM] | Web Scraping, Data Cleaning, provider produk live | `src/scraper`, `src/products/live`, analisis sumber |
| [Nama 4] | [NIM] | Recommendation, Database, UI, UAT, laporan | `src/recommendation`, `src/database`, `src/products`, `app`, `docs` |

Setiap anggota bekerja di branch sendiri dan menggabungkan lewat Pull Request; riwayat commit menjadi bukti kontribusi. Kontribusi dataset mengikuti [docs/DATA_CONTRIBUTION_GUIDE.md](docs/DATA_CONTRIBUTION_GUIDE.md).

## Dokumen pendukung

`docs/DATA_CONTRIBUTION_GUIDE.md` · `docs/JOB_DATA_SCHEMA.md` · `docs/PRODUCT_DATA_SCHEMA.md` · `docs/LIVE_PRODUCT_SOURCES.md` · `docs/DATABASE_DISTRIBUTION.md` · `docs/analysis` (requirement, kelayakan sumber, audit) · `docs/deployment` · `docs/diagrams` · `docs/proposal` · `docs/uat` · `docs/report` · `docs/presentation`.
