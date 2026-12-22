# Panduan Kontribusi Data untuk Anggota Tim

Panduan ini untuk anggota kelompok yang ingin menambah dataset **lowongan** atau **produk** tanpa harus memahami
seluruh source code. Semua perintah dijalankan dari folder proyek (`voicejob-ai`) di PowerShell dengan virtual
environment aktif (`.\.venv\Scripts\Activate.ps1`).

Dokumen terkait: [Skema dataset lowongan](JOB_DATA_SCHEMA.md) · [Skema dataset produk](PRODUCT_DATA_SCHEMA.md) ·
[Distribusi database](DATABASE_DISTRIBUTION.md) · [Sumber produk live](LIVE_PRODUCT_SOURCES.md).

## Ringkasan alur

```
siapkan file (CSV/JSON/XLSX) -> simpan di data/import/<jobs|products>/ -> --dry-run (validasi)
  -> perbaiki baris yang ditolak -> impor (backup otomatis) -> baca laporan -> python -m pytest -q -> laporkan angka
```

## Cara tercepat: halaman Admin Data di aplikasi

1. Jalankan aplikasi (`streamlit run app\main.py`) → menu **Admin Data** (isi kata sandi bila tim mengaktifkan `VOICEJOB_ADMIN_PASSWORD`).
2. Masuk ke **Admin Data** dengan kata sandi server, lalu unduh template XLSX/CSV dari **Template & Backup** dan isi dengan data asli. Kategori, jabatan, skill, software, kebutuhan dan pemetaan jabatan juga dapat diimpor melalui tab **Master Jabatan**. [Format data master](JOB_HARDWARE.md#impor-xlsx-dan-csv)
3. Tab **Import Lowongan** / **Import Produk** → isi *Kode sumber* → unggah file (CSV/XLSX/JSON/JSONL, ≤ 25 MB) atau isi path file di server.
4. Klik **1️⃣ Periksa & preview**: lihat baris dibaca, valid, ditolak (dengan alasan per baris file), duplikat, akan ditambahkan/diperbarui, dan preview 50 baris pertama. Belum ada yang ditulis.
5. Perbaiki file bila perlu dan periksa ulang; bila sudah benar, centang konfirmasi lalu klik **2️⃣ Konfirmasi import**.
6. Baca ringkasan (ditambahkan, diperbarui, tidak berubah, duplikat, ditolak, total, lokasi backup). Riwayat tersimpan di tab **Riwayat Import**; angka database di tab **Statistik Database**.

File unggahan disalin ke `data/import/<jobs|products>/` sebagai bukti sumber. Data hasil impor tersimpan permanen di SQLite utama (bukan di sesi browser) dan langsung dipakai pencarian lowongan serta rekomendasi produk offline.

## 1. Siapkan dataset

- Mulai dari template: `data/import/templates/jobs_template.csv|json` atau `products_template.csv|json`.
- Isi hanya dengan **data asli** dari sumber yang boleh diambil (robots.txt/ketentuan sumber dicatat di
  `docs/analysis/source_feasibility.md` dan `docs/LIVE_PRODUCT_SOURCES.md`). Jangan mengarang harga, URL, spesifikasi,
  atau gambar. Jika suatu nilai tidak tersedia, biarkan kosong.
- Simpan gambar sebagai **URL**, bukan file.
- Satu file = satu sumber bila memungkinkan (`--source` menjadi `source_id`/`jobs.source`).

## 2. Periksa format kolom

Kolom wajib:

| Dataset | Kolom wajib | Kolom yang sangat disarankan |
|---|---|---|
| Lowongan | `job_title`, `job_url` | `company_name`, `city`/`province`, `job_description`, `qualifications`, `required_skills`, `salary_min`/`salary_max`, `posted_date` |
| Produk | `product_name`, `product_url` | `price`, `currency`, `brand`, `marketplace`, `image_url`, `specifications`, `scraped_at` |

Format nilai yang diterima dijelaskan rinci di JOB_DATA_SCHEMA.md dan PRODUCT_DATA_SCHEMA.md. Aturan paling sering
terlewat: tanggal `YYYY-MM-DD`, URL harus `http(s)://`, harga angka positif, nama produk harus menyebut jenis
perangkat ("Router", "Laptop", "Monitor", "LAN Tester").

## 3. Simpan di folder yang ditentukan

- Lowongan: `data/import/jobs/<namafile>.csv`
- Produk: `data/import/products/<namafile>.csv`

Folder ini tidak ikut Git (lihat `.gitignore`); bagikan file mentah lewat penyimpanan tim bila perlu.

## 4. Jalankan validasi (tidak menulis apa pun)

```powershell
python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a --dry-run
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia --dry-run
```

Keluaran menampilkan jumlah baris dibaca, lolos, ditolak beserta **alasan per baris** (nomor baris file), duplikat,
dan prediksi kategori produk. Perbaiki file sampai baris yang ditolak hanya yang memang tidak layak.

## 5. Jalankan impor

```powershell
python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia
```

Sebelum menulis, skrip membuat cadangan otomatis di `backups/` (`voicejob_before_import_*.db` /
`products-*.db`). Data lama tidak dihapus; baris dengan URL/identitas sama **diperbarui** hanya jika datanya lebih baru.

## 6. Periksa laporan hasil impor

- Layar: ringkasan angka.
- File: `logs/import/jobs_import_<waktu>.json` atau `logs/import/products_import_<waktu>.json`.
- Database: `python scripts\db_report.py` (jumlah per sumber/kategori, ukuran file, cadangan terbaru).
- Aplikasi: halaman **Katalog Produk** (produk) dan **Database Lowongan** (lowongan).

## 7. Jalankan tes

```powershell
python -m pytest -q
```

Seluruh tes harus lulus (termasuk `tests/test_dataset_import.py`, `tests/test_product_integration.py`,
`tests/test_data_mode_separation.py`). Jangan menghapus atau melemahkan tes agar "hijau".

## 8. Laporkan ke tim

Sertakan dalam laporan (chat/PR): nama file, sumber, **berhasil ditambahkan**, **diperbarui**, **duplikat**,
**ditolak** (dan alasan utama), total di database setelah impor, lokasi backup, dan hasil `pytest`.
Format singkat:

```
Dataset  : data/import/products/laptop_tokopedia.csv (sumber: tokopedia)
Dibaca 120 · valid 112 · ditolak 8 (price tidak terbaca 5, URL tidak valid 3) · duplikat di file 2
Ditambahkan 100 · diperbarui 10 · tidak berubah 0 · duplikat URL 0 · tanpa kategori 4
Total katalog 25.117 · backup backups/products-20261221T020000Z-ab12cd34.db · pytest 239 passed
```

## Keamanan dan kolaborasi

- Jangan mengunggah `.env`, API key, cookie, atau kredensial ke GitHub (`.env` sudah di `.gitignore`; isi hanya `.env.example`).
- Jangan mengubah `data/voicejob.db` atau `data/products.db` secara manual (SQLite browser/`DELETE`). Gunakan skrip impor.
- Backup sebelum impor besar: skrip melakukannya otomatis; untuk jaga-jaga jalankan `python scripts\backup_db.py --keep 10`.
- Jangan menghapus dataset lama, data scraping lama, atau cadangan.
- Jangan memasukkan data duplikat; dry-run menunjukkan duplikat di file, importer menolak duplikat identitas/URL.
- Jangan membuat informasi produk fiktif; produk tanpa harga tampil "Harga tidak tersedia", itu lebih baik daripada mengarang.
- Gunakan **Git branch** per anggota (`git checkout -b data/tim-a-laptop`) dan **Pull Request** untuk menggabungkan
  perubahan kode/konfigurasi. Database tidak di-commit; bagikan lewat bundel (`scripts/db_bundle.py`).
- Perubahan kategori/aturan produk dilakukan lewat `config/product_categories.yaml` dan `config/job_product_rules.yaml`,
  lalu jalankan `pytest`.

## Pertanyaan umum

- **Produk saya "tanpa kategori".** Nama produk tidak menyebut jenis perangkat yang dikenali, atau memuat istilah
  aksesori/pengecualian. Lengkapi nama (mis. tambahkan "Laptop"/"Router") atau cek `config/product_categories.yaml`.
- **Lowongan ditolak "lokasi di luar indonesia".** Cleaner hanya menyimpan lowongan Indonesia atau remote global.
- **Impor ulang file yang sama.** Aman: hasilnya `tidak berubah`/`diperbarui`, tidak ada duplikat.
- **Ingin membatalkan impor.** Pulihkan dari backup yang disebut laporan: `python scripts\backup_db.py --restore <file>`
  (lowongan) atau salin kembali `backups/products-*.db` ke `data/products.db` saat aplikasi tidak berjalan.
