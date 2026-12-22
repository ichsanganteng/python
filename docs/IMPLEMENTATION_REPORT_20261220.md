# Laporan Implementasi 20 Desember 2026 — Mode Data Terpisah, Rekomendasi Produk Live, Impor Dataset, Optimasi Katalog

Ditulis untuk: anggota kelompok VoiceJob AI dan penilai yang membaca repositori.

## 1. Hasil audit kondisi awal

- Pemilihan mode: radio sidebar `app/main.py` → `st.session_state["data_mode"]`; hanya dipakai pipeline lowongan.
  Rekomendasi produk (`app/components/job_detail.py`) **mengabaikan mode** dan selalu membaca `data/products.db`.
- Lowongan live: adapter → cleaning → upsert → kandidat = seluruh `jobs` di DB (hasil live + tersimpan) tanpa indikator jumlah yang benar-benar baru.
- Produk: `src/products/discovery.py` hanya membuat tautan pencarian Google Shopping/Tokopedia/Shopee; `src/products/live_scraper.py`
  bergantung pada Tech Scraper eksternal (Selenium) yang tidak ada; halaman `product_catalog.py` tidak terdaftar di navigasi.
- Pemetaan: 5 aturan, 4 kategori (laptop, monitor, ssd, network); validator kategori hard-coded di Python.
- Katalog `data/products.db`: 25.017 baris, 54,06 MB; 24.682 tanpa kategori (dataset CCTV/keamanan); kategori yang ada salah:
  305 "monitor" = detektor asap/kamera bayi/GPS tracker, 3 "ssd" = DVR/NVR, 1 "laptop" = capture card; `source_record` menyalin
  seluruh baris sebagai JSON (20,5 MB).
- Kontribusi dataset: hanya `python -m src.products --source <sqlite>`; tidak ada impor CSV/JSON untuk lowongan maupun produk;
  README merujuk path yang tidak ada (`../technology-scraper`, `../project-docs`).
- Lingkungan: `.venv\pyvenv.cfg` menunjuk Python di komputer lain (diperbaiki ke `E:\python\Python311`); folder
  `voicejob-ai-dynamic-product-discovery/` adalah salinan lama; tidak ada `pytest.ini` (root `pytest` akan mengumpulkan salinan lama).
- Baseline: 159 tes lulus.

## 2. Masalah yang ditemukan

1. Mode offline/live tidak memisahkan jalur data produk. 2. Tidak ada provider produk online nyata. 3. Klasifikasi produk salah
(nama mirip, fungsi beda). 4. Pemetaan terbatas dan hard-coded. 5. Tidak ada keyword generator. 6. Tidak ada cache/timeout/status per provider.
7. Tidak ada mekanisme impor dataset tim, validasi, laporan, atau distribusi database. 8. Dokumentasi tidak sesuai implementasi.
9. Database membengkak oleh `source_record` redundan. 10. venv rusak.

## 3. File yang diubah

`app/main.py` (halaman Katalog Produk, indikator mode), `app/components/state.py` (`get_live_service`), `app/components/job_detail.py`
(rewrite mode-aware), `app/pages/product_catalog.py` (rewrite), `app/pages/voice_search.py` dan `app/pages/recommendations.py`
(transparansi live), `src/pipeline/orchestrator.py` (`live_fetched_count`, `live_fallback`), `src/products/normalization.py`
(klasifikasi berbasis config, parser harga), `src/products/recommendation.py` (validator config, keluarga produk, reason),
`src/database/repository.py` (`existing_job_urls`, `register_source`, `list_sources`), `config/job_product_rules.yaml` (8 aturan, 11 kategori),
`config/settings.yaml` (paths baru, `products`), `.gitignore`, `.env.example`, `README.md`, `.venv/pyvenv.cfg`.

## 4. File baru

Kode: `src/products/categories.py`, `keywords.py`, `quality.py`, `service.py`, `dataset_import.py`, `optimize.py`,
`src/products/live/{__init__,base,cache,plazait,serpapi_shopping,serper_shopping,ebay_browse,service}.py`,
`src/database/{maintenance,job_import,bundle}.py`, `src/utils/datasets.py`.
Konfigurasi: `config/product_categories.yaml`, `pytest.ini`.
Skrip: `scripts/{import_jobs,import_products,db_report,optimize_products_db,db_bundle}.py`.
Data: `data/import/templates/{jobs,products}_template.{csv,json}`, folder `data/import/{jobs,products}`, `data/cache`, `logs/import`.
Tes: `tests/test_product_categories.py`, `test_product_keywords.py`, `test_product_quality.py`, `test_live_products.py`,
`test_data_mode_separation.py`, `test_product_ui_modes.py`, `test_dataset_import.py`, fixtures `plazait_listing.html`, `plazait_product.html`.
Dokumen: `docs/DATA_CONTRIBUTION_GUIDE.md`, `JOB_DATA_SCHEMA.md`, `PRODUCT_DATA_SCHEMA.md`, `LIVE_PRODUCT_SOURCES.md`,
`DATABASE_DISTRIBUTION.md`, laporan ini. Cadangan file asli: `backups/before_live_products/`.

## 5. Arsitektur setelah perubahan

Lihat diagram di README. Inti: `src/products/service.recommend_for_job(job, data_mode)` adalah satu-satunya pintu; offline →
`ProductRepository` (SQLite), live → `LiveProductService` (kata kunci → cache → provider → validasi → dedup → skor → keberagaman).
Kategori, istilah validasi, keluarga produk, kata kunci dasar, dan pemetaan sumber ada di `config/product_categories.yaml`;
kebutuhan → kategori di `config/job_product_rules.yaml`.

## 6. Alur offline

Sidebar "Dataset offline (SQLite)" → pencarian memakai `jobs` di `data/voicejob.db` → pilih lowongan → `job_needs()` →
`recommend_products()` membaca `data/products.db` (read-only) → validasi fungsi → kartu produk dengan badge "Dataset lokal aktif".
Tidak ada permintaan jaringan (diuji dengan memblokir `requests` dan `socket`). Jika kosong: pesan + tautan pencarian manual (ditandai bukan hasil pengambilan).

## 7. Alur live

Sidebar "Live scraping" → adapter lowongan online (status per sumber, jumlah lowongan baru, peringatan bila 0) → pilih lowongan →
`job_needs()` → `generate_product_keywords()` → provider aktif per kata kunci (cache TTL 6 jam, timeout 12 s, jeda 2 s) → validasi
(nama/URL/harga/mata uang/kategori/CCTV) → dedup → skor 0–100 → keberagaman → kartu + panel status (status, ditemukan, ditampilkan,
waktu, tabel per sumber, sumber gagal, produk ditolak, provider belum dikonfigurasi) + tombol **Coba ulang / ambil data terbaru**.
Kegagalan tidak digantikan data offline; pengguna dapat kembali ke mode offline.

## 8. Sumber online yang benar-benar dipakai

- **Plaza IT (plazait.co.id)** — berhasil, tanpa key. Eksekusi nyata 20 Des 2026 (IT Support, Graphic Designer, Network Engineer,
  System Administrator, Video Editor): status `success`, 40–60 produk ditemukan per lowongan, 6 ditampilkan, 6–29 s (pertama) / < 1 s (cache).
- SerpAPI, Serper.dev, eBay Browse API — adapter siap, endpoint diverifikasi merespons (401/403 tanpa key); belum diuji dengan key milik tim.
- Ditolak: Tokopedia/Shopee/Blibli/Bukalapak/Bhinneka (robots melarang pencarian), Pricebook/Jakmall (client-side).

## 9. Contoh hasil rekomendasi (live, Plaza IT, 20 Des 2026)

- **IT Support** (troubleshooting, TCP/IP, Mikrotik, kabel LAN): Routerboard MikroTik RB951UI-2HND Rp980.000; Vention LAN Kabel Tester
  RJ45 Rp115.000; Vention Tang Crimping Rp155.000; Ruijie Switch RG-ES208GC-V2 managed Rp650.000; Vention Kabel LAN Cat.6; Acer Aspire Lite 14 Rp9.199.000.
- **Network Engineer** (Cisco, Mikrotik, VLAN, UTP, access point): Ruijie managed switch; Vention kabel LAN Cat.6; MikroTik RB951UI;
  LAN kabel tester; laptop bisnis Acer/HP.
- **System Administrator** (Windows/Linux server, VMware, NAS, UPS): Synology DS1522+ 5-bay NAS Rp14.059.000; Synology DS1621+;
  APC Back-UPS BX1600MI Rp2.400.000; APC Back-UPS Pro BR650MI; (baterai UPS ditolak sebagai suku cadang).
- **Graphic Designer** (Photoshop, Illustrator, Figma): Samsung Odyssey G4 IPS Rp3.290.000–3.770.000; Monitor HP P22va G4 Rp1.890.000;
  HP ProBook 4 G1iR 24 GB; Acer Aspire Lite 14; pen tablet dilaporkan "dilewati" (Plaza IT tidak punya kategori itu).
- **Video Editor** (Premiere, DaVinci, color grading): Kioxia Exceria Plus G3 NVMe 2 TB Rp5.430.000; Samsung 970 EVO Plus; Acer Aspire Go 14 16 GB;
  Asus ExpertBook P3 16 GB; Samsung Odyssey G4; Monitor HP P22va.
Setiap kartu memuat alasan (kebutuhan + bukti nama/kata kunci/skill/spesifikasi + kelengkapan), sumber, waktu pengambilan, URL asli.

## 10. Mekanisme impor dataset

`scripts/import_jobs.py` dan `scripts/import_products.py` (CSV/JSON/JSONL/XLSX): `--dry-run` validasi per baris dengan alasan →
impor dengan backup otomatis → cleaning/normalisasi yang sama dengan scraper (lowongan) atau importer katalog (produk: dedup
identitas + URL kanonis, tidak menimpa data lebih baru) → laporan JSON di `logs/import/`. `scripts/db_report.py` untuk memeriksa hasil,
`scripts/db_bundle.py` untuk membagikan database (checksum + skema), `scripts/optimize_products_db.py` untuk optimasi tanpa menghapus data.

## 11. Pembaruan README dan dokumentasi

README ditulis ulang sesuai implementasi (fitur, arsitektur, struktur, instalasi, mode data, impor dataset, distribusi, optimasi,
environment, troubleshooting, keterbatasan, etika) dan menautkan lima dokumen pendukung baru di `docs/`.

## 12. Hasil tes

`python -m pytest -q` → **239 passed** (159 tes lama tetap ada dan lulus + 80 tes baru), ~18 s, tanpa jaringan.
Smoke aplikasi: `streamlit run app/main.py --server.headless true` → `/_stcore/health` = `ok`, halaman root HTTP 200.

## 13. Kendala yang tersisa

- Katalog offline berisi dataset CCTV: hanya 78 baris berkategori perangkat kerja (35 network, 28 UPS, 15 firewall) sehingga
  rekomendasi offline sering kosong sampai tim mengimpor dataset produk kerja.
- Provider tanpa key hanya satu toko (Plaza IT); spesifikasi pada daftar sering kosong (`max_detail_pages` memperlambat).
- Provider berbasis key belum diuji live dengan kredensial tim.
- Kandidat lowongan live masih menggabungkan DB tersimpan (desain lama yang diuji); kini transparan lewat `live_fetched_count`/`live_fallback`.
- Folder salinan lama `voicejob-ai-dynamic-product-discovery/` dan dua cadangan pra-optimasi identik (55 MB) belum dihapus (keputusan tim).
- Tech Scraper eksternal tetap opsional dan tidak terkonfigurasi.

## 14. Menjalankan aplikasi

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt   # bila belum
python scripts\init_db.py
streamlit run app\main.py                   # pilih mode data di sidebar
python -m pytest -q
```

## 15. Menambahkan dataset (ringkas)

Siapkan file dari `data/import/templates/` → simpan di `data/import/jobs|products/` → `--dry-run` → impor → `python scripts\db_report.py`
→ `python -m pytest -q` → laporkan ditambahkan/diperbarui/duplikat/ditolak. Rincian: `docs/DATA_CONTRIBUTION_GUIDE.md`.

## Tambahan 21 Des 2026 — Import XLSX/CSV lewat UI (Admin Data)

Lihat `docs/IMPORT_UI_REPORT_20261221.md`.

## Optimasi ukuran katalog (sebelum → sesudah)

| Metrik | Sebelum | Sesudah |
|---|---|---|
| Ukuran `data/products.db` | 54,06 MB | 29,06 MB |
| Baris | 25.017 | 25.017 (identitas PK identik) |
| `source_record` | 20,52 MB (salinan seluruh kolom) | 3,23 MB (`source_category`, `source_product_id`, `product_id`) |
| Kategori | monitor 305 (salah), network 26, ssd 3, laptop 1 | network 35, ups 28, firewall 15; 24.939 tanpa kategori |
| Duplikat identitas / URL | 0 / 0 | 0 / 0 (217 pasangan nama+toko+harga mirip dilaporkan, tidak dihapus) |
| Indeks | category | category + scraped_at |
| Cadangan | — | `backups/products_before_optimize_20261220_192722.db` |

Laporan JSON: `logs/products_optimize_20261220_192731.json`.
