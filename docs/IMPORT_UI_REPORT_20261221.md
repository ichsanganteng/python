# Laporan Implementasi 21 Desember 2026 — Import XLSX/CSV ke SQLite lewat Antarmuka (Admin Data)

Ditulis untuk: anggota kelompok VoiceJob AI dan penilai yang membaca repositori.

## 1. File yang diubah dan dibuat

Diubah:
- `src/database/schema.sql` — tabel audit `import_history` (CREATE TABLE IF NOT EXISTS; migrasi aditif, idempoten).
- `src/database/repository.py` — `insert_import_history`, `fetch_import_history`, `delete_import_history`.
- `src/database/job_import.py` — dipecah menjadi `prepare_jobs()` (validasi + preview) dan `commit_jobs()` (backup + transaksi + riwayat); `import_jobs()` tetap untuk CLI.
- `src/products/dataset_import.py` — dipecah menjadi `prepare_products()` dan `commit_products()`; `import_products()` tetap untuk CLI; pemeriksaan identitas/URL yang sudah ada di katalog untuk angka "akan ditambahkan/diperbarui".
- `app/main.py` — menu **Admin Data**.
- `scripts/import_products.py` — mencatat riwayat impor CLI.
- `README.md`, `docs/DATA_CONTRIBUTION_GUIDE.md`, `.env.example`, `docs/IMPLEMENTATION_REPORT_20261220.md`.

Dibuat:
- `app/pages/admin_data.py` — halaman Admin Data (Import Lowongan, Import Produk, Riwayat Import, Statistik Database, Template & Backup).
- `src/utils/import_assets.py` — simpan unggahan, template CSV/XLSX, cadangan untuk diunduh.
- `tests/test_import_admin_ui.py` — 12 tes (alur UI, validasi, rollback, volume besar, riwayat, persistensi lintas proses, kata sandi).
- Laporan ini.

Tidak ada modul yang dihapus; alur pencarian lowongan, rekomendasi produk, Live Scraping, provider, dan cache live tidak diubah.

## 2. Struktur database yang digunakan

- `data/voicejob.db` (SQLite, WAL): tabel utama `jobs` (lowongan), `job_sources` (FK sumber), tabel lain yang sudah ada, dan tabel baru `import_history`
  (`import_id`, `created_at`, `data_type`, `file_name`, `source_code`, `channel`, `rows_read`, `rows_valid`, `rows_invalid`, `rows_duplicate`,
  `inserted`, `updated`, `unchanged`, `skipped`, `failed`, `status`, `backup_path`, `report_path`, `message`).
- `data/products.db` (SQLite): tabel utama `products` (skema `database/products.sql`, PK `(source_id, source_product_id)`, `canonical_url` UNIQUE).
- Tabel audit tidak menggantikan tabel utama dan tidak dibaca oleh modul pencarian/rekomendasi.

## 3. Pemetaan kolom XLSX/CSV ke tabel

Lowongan: `job_title`→`jobs.job_title`, `job_url`→`jobs.job_url` (UNIQUE), `company_name`, `location`/`city`/`province`→`city`,`province` (dinormalisasi),
`job_type`, `work_mode`, `education_level`, `experience_level`, `years_of_experience`, `required_skills` (teks `;`/`,` atau array → JSON array),
`salary_min`/`salary_max`/`salary_period`/`currency` (diparse), `job_description`, `qualifications`, `benefits`, `posted_date`/`expired_date` (YYYY-MM-DD),
`source` (default kode sumber; didaftarkan ke `job_sources`), `scraped_at`; `data_mode` selalu `offline`. Rinci: `docs/JOB_DATA_SCHEMA.md`.

Produk: `product_name`, `product_url` (wajib) → `products.product_name`, `product_url` + `canonical_url`; `source_id` (default kode sumber),
`source_product_id` (default URL kanonis), `marketplace`, `category` (kode/alias; dipakai hanya bila nama tidak menyebut jenis perangkat),
`brand`, `price` (`13499000`, `Rp 13.499.000`, `$199.99`), `currency` (3 huruf, default IDR), `description`, `specifications` (JSON atau `k: v; k: v`),
`image_url`, `scraped_at` (ISO 8601). Rinci: `docs/PRODUCT_DATA_SCHEMA.md`.

Header tidak peka huruf; XLSX dibaca dari lembar pertama (baris 1 header); format: `.xlsx`, `.csv` (UTF-8/BOM), `.json`, `.jsonl`.

## 4. Mekanisme deteksi duplikasi

- Dalam file: lowongan → URL dan fingerprint (judul+perusahaan+kota) oleh `clean_records()`; produk → URL kanonis.
- Terhadap database: lowongan → `job_url` UNIQUE (baris yang ada **diperbarui**, dihitung "diperbarui"); produk → identitas `(source_id, source_product_id)`
  dan `canonical_url` UNIQUE (`unchanged` bila data sama, `updated` bila lebih baru, `duplicate_url` bila URL milik produk lain → tidak ditulis).
- Preview menampilkan status per baris ("baru" / "diperbarui" / "sudah ada").

## 5. Backup dan rollback

- Sebelum menulis: `backup_sqlite()` (API backup SQLite, `PRAGMA quick_check`) → `backups/voicejob_before_import_<waktu>.db`; katalog produk
  dicadangkan oleh `import_snapshot()` → `backups/products-<waktu>-<id>.db` (bila katalog sudah ada).
- Transaksi: lowongan di-upsert dalam satu `db_session` (commit di akhir, rollback pada exception); produk dalam `BEGIN IMMEDIATE` (write lock) pada
  koneksi dengan `timeout=30`. Kegagalan di tengah batch tidak meninggalkan baris setengah ter-import (diuji dengan simulasi kegagalan).
- Status impor `failed` dicatat di `import_history` beserta pesan kesalahan; laporan JSON di `logs/import/`.

## 6. Persistensi data

Data hanya dianggap terimpor setelah `INSERT ... ON CONFLICT DO UPDATE` ke tabel utama berhasil di-commit. Session state hanya menyimpan
*rencana* (hasil validasi) sampai pengguna menekan konfirmasi, lalu laporan ringkas. Tes `test_data_persists_without_import_ui_and_after_restart`
membuka file SQLite dari **proses Python terpisah** (tanpa Streamlit, tanpa halaman Import) dan menghitung baris yang sama; `PRAGMA integrity_check` = ok.
Menghapus riwayat (`import_history`) tidak mengubah `jobs`/`products` (diuji).

## 7. Integrasi dengan pencarian dan rekomendasi

- Lowongan hasil impor dibaca `Repository.fetch_jobs()` → pipeline offline menemukannya (tes: pencarian "IT Support di Bandung" mengembalikan baris impor);
  kebutuhan produk terdeteksi dari deskripsinya (laptop + perangkat jaringan).
- Produk hasil impor dibaca `ProductRepository.for_categories()` → `recommend_for_job(job, "offline")` menampilkannya (tes: ThinkPad untuk Software Engineer).
- Live Scraping tidak disentuh: hasil live tetap hanya di cache `data/cache/`, tidak masuk katalog.

## 8. Hasil pengujian

`python -m pytest -q` → **251 passed** (239 sebelumnya + 12 baru), ~31 s, tanpa jaringan. Cakupan baru:
XLSX valid (produk), CSV valid (lowongan), kolom wajib hilang, file kosong, path salah, kode sumber tidak valid, harga/URL tidak valid,
duplikat dalam file dan terhadap database (impor ulang → 0 ditambahkan), impor 5.000 baris (+2 baris rusak → status `partial`, 5.000 tersimpan),
batas baris sekali impor, rollback total lowongan dan produk, riwayat tercatat (UI/CLI), hapus riwayat tidak menghapus data, persistensi lintas proses,
kata sandi admin, template XLSX terbaca kembali, cadangan dapat diunduh, navigasi memuat halaman baru. Regresi: seluruh tes lama lulus
(pencarian lowongan, rekomendasi produk, katalog offline, pemisahan mode live/offline, provider live). Tidak ada fitur login pada aplikasi (lihat 10).

## 9. Jumlah data sebelum dan sesudah

Database produksi tidak diubah oleh pekerjaan ini (tidak ada data contoh yang diimpor ke database asli):
`jobs` 725 → 725; `products` 25.017 → 25.017; `import_history` baru dengan 0 baris. Pada database uji terisolasi: 0 → 3 produk (XLSX), 0 → 2 lowongan (CSV),
0 → 5.000 produk (volume besar), semuanya terverifikasi dari proses terpisah.

## 10. Potensi risiko dan keterbatasan

- **Tidak ada autentikasi.** Halaman Admin Data dapat dibuka siapa pun yang mengakses aplikasi; `VOICEJOB_ADMIN_PASSWORD` hanya kunci sederhana.
  Deployment publik membutuhkan autentikasi sesungguhnya dan pembatasan unduh cadangan (berisi riwayat pencarian pengguna).
- Batas unggah Streamlit 25 MB (`.streamlit/config.toml`, disamakan dengan batas audio); file lebih besar: taruh di `data/import/` dan isi path di server,
  atau pecah file. Batas baris sekali impor 100.000 (XLSX dimuat penuh ke memori).
- Produk yang namanya tidak menyebut jenis perangkat tersimpan `tanpa_kategori` dan tidak ikut rekomendasi.
- Saat transaksi produk berjalan (BEGIN IMMEDIATE), pembaca katalog menunggu hingga 30 detik; impor sangat besar sebaiknya saat aplikasi sepi.
- Riwayat impor CLI untuk katalog uji (`--target` khusus) tidak dicatat agar tidak mengotori database utama.

## 11. Panduan penggunaan

Aplikasi → **Admin Data** → (kata sandi bila diaktifkan) → tab **Template & Backup** untuk template → tab **Import Lowongan/Produk** → kode sumber →
unggah file atau isi path → **1️⃣ Periksa & preview** → perbaiki baris ditolak bila perlu → centang konfirmasi → **2️⃣ Konfirmasi import** → baca ringkasan
→ cek **Riwayat Import** dan **Statistik Database**. Jalur terminal tetap tersedia (`scripts/import_jobs.py`, `scripts/import_products.py`).
Rinci: `docs/DATA_CONTRIBUTION_GUIDE.md`.

## 12. Konfirmasi persistensi

Dikonfirmasi oleh tes otomatis: data hasil impor tersedia dari proses baru tanpa Streamlit (setara aplikasi dimatikan lalu dijalankan ulang),
tetap tersedia tanpa halaman Import (modul inti membaca file SQLite yang sama), dan tidak terhapus saat riwayat impor dihapus.
