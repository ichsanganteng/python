# Rekomendasi perangkat berdasarkan jabatan

Buka detail lowongan di **Rekomendasi Lowongan**. VoiceJob AI menampilkan kategori, jabatan dan bukti pemetaan, profil skill dan software, cuplikan tanggung jawab, spesifikasi **MINIMUM** dan **STANDARD**, perangkat pendukung, serta alasan pemilihan produk. Pilih **Dataset offline** atau **Live scraping** dari sidebar untuk menentukan sumber produk.

## Alur data

1. Pencarian suara atau teks memakai pipeline lowongan yang sama. Saat pengguna membuka detail, judul dipetakan melalui pemetaan manual, nama jabatan, atau alias. Deklarasi eksplisit seperti `Jabatan: Network Engineer` juga dapat digunakan dari deskripsi. Hasil yang ambigu ditampilkan untuk pemetaan manual oleh admin.
2. Profil dan perangkat pendukung dibaca dari SQLite. Skill yang tercantum dan nama software yang dikenali ditampilkan sebagai bukti lowongan. Jika jabatan belum dikenali, mesin meneruskan kebutuhan kategori berbasis aturan existing tanpa menerbitkan tier hardware. Jabatan baru tanpa dua tier menampilkan status belum lengkap.
3. Produk offline dibaca dari katalog SQLite. Produk live diperoleh dari provider yang aktif, dengan batas kueri, timeout, validasi, deduplikasi dan cache sesuai pengaturan. Respons live disimpan di cache terpisah. Daftar produk live yang terlihat di sesi mengikuti perubahan profil yang dibaca dari database.
4. Untuk laptop dan desktop, pemeringkatan mengutamakan bukti kecocokan kapasitas inti. Listing di bawah persyaratan dikeluarkan. Listing dengan kapasitas inti yang belum cukup terbukti diberi tanda *Spesifikasi inti belum terverifikasi*. Calon perangkat pendukung dinilai melalui kategori dan istilah fungsi yang ditetapkan oleh profil.

## Spesifikasi dan bukti

`MINIMUM` menargetkan beban kerja dasar. `STANDARD` menargetkan multitasking dan penggunaan rutin. Profil berisi jenis komputer, keluarga CPU sebagai referensi, target skor Cinebench R23 multi-core, RAM dan SSD dalam GB, VRAM dedicated bila relevan, layar, konektivitas, dan alasan. Skor adalah ambang awal aplikasi yang dapat dikalibrasi admin untuk workload dan software tim.

Untuk membandingkan CPU pada setiap listing, masukkan skor model/konfigurasi yang relevan dalam kolom spesifikasi, misalnya `Cinebench R23 Multi: 8200; RAM: 16 GB; SSD: 512 GB`. Untuk GPU dedicated, cantumkan model dan VRAM, misalnya `GPU: RTX 4060; VRAM: 8 GB`. Gunakan skor dan konfigurasi yang tercatat dari sumber yang dapat diperiksa. Model CPU tanpa skor pembanding, kapasitas varian yang bertentangan, dan spesifikasi yang tidak lengkap tetap dapat muncul dengan tanda belum terverifikasi. Status kapasitas inti mencakup CPU, RAM, SSD dan VRAM yang diwajibkan. Layar, port, driver, ketersediaan dan kompatibilitas software perlu diperiksa pada listing sebelum pembelian.

## Penyimpanan SQLite

| File | Data |
|---|---|
| `data/voicejob.db` | Lowongan, riwayat aplikasi dan impor, serta master jabatan |
| `data/products.db` | Katalog produk offline. Kunci produk menggunakan identitas sumber dan URL kanonis |
| `data/cache/live_products_cache.db` | Respons sementara dari provider produk online |

Migrasi `001_job_role_knowledge_base` berjalan ketika master jabatan pertama kali dipakai. Jika database sudah berisi data, aplikasi menyiapkan snapshot SQLite sebelum migrasi. DDL, seed awal dan penanda migrasi ditulis dalam satu transaksi. Seed memuat 15 kategori, 124 jabatan dan 248 baris tier. Master hasil edit dibaca dari SQLite saat aplikasi berjalan.

| Tabel tambahan di `voicejob.db` | Kunci dan relasi |
|---|---|
| `job_categories` | `code`, nama, deskripsi, status aktif |
| `job_roles` | `code`, FK `category_code` berindeks, nama, deskripsi, alias dan status |
| `role_skills`, `role_software_requirements` | FK `role_code` dan nama sebagai PK gabungan |
| `role_device_requirements` | PK `(role_code, tier)`, FK ke role, dengan pemeriksaan kapasitas dan tier |
| `role_device_categories` | PK `(role_code, category, keyword)`, FK ke role. Kategori produk divalidasi terhadap `config/product_categories.yaml` |
| `job_role_mappings` | Judul ternormalisasi sebagai PK dan FK ke role |
| `schema_migrations` | Penanda migrasi, waktu dan lokasi backup |

`import_history` mencatat ringkasan berdasarkan jenis data. Penghapusan riwayat memengaruhi tabel audit saja. Kategori dan role dinonaktifkan melalui status `active` untuk mempertahankan referensi master.

## Impor XLSX dan CSV

1. Atur `VOICEJOB_ADMIN_PASSWORD` di environment server atau `.env`, jalankan aplikasi, lalu masuk ke **Admin Data**.
2. Pilih **Template & Backup** dan unduh format CSV atau XLSX. CSV memakai UTF-8 dengan header baris pertama. XLSX membaca lembar pertama dengan header pada baris pertama. Gunakan satu jenis data per file.
3. Untuk jenis master, pilih **Master Jabatan**, lalu pilih jenis data dan unggah file atau masukkan path file di server. Untuk lowongan dan produk, gunakan tab masing-masing dan isi kode sumber. Unggah kategori sebelum role, kemudian skill, software, spesifikasi, perangkat atau pemetaan.
4. Aktifkan **Perbarui data yang sudah ada** jika ingin mengubah data berkunci sama. Pada master, isi kembali kolom opsional yang hendak dipertahankan. Nilai opsional kosong memakai nilai default. Kategori dan jabatan juga bisa ditambah, diubah atau dinonaktifkan melalui editor. Pilih **Pemetaan judul manual** untuk menetapkan judul yang belum dikenal.
5. Jalankan preview dan periksa status baris serta detail kesalahan. Centang konfirmasi untuk menyimpan baris valid. Jika transaksi penulisan gagal, batch di-rollback. UI dan riwayat menampilkan jumlah dibaca, ditambahkan, diperbarui, duplikat, dilewati, dan gagal.

| Jenis | Kolom wajib | Kolom opsional utama |
|---|---|---|
| Lowongan | `job_title, job_url` | Perusahaan, lokasi, salary, tanggal, deskripsi, kualifikasi dan skill. Lihat [skema lowongan](JOB_DATA_SCHEMA.md). |
| Produk | `product_name, product_url` | Identitas sumber, kategori, harga, mata uang, spesifikasi, dan waktu pengambilan. Lihat [skema produk](PRODUCT_DATA_SCHEMA.md). |
| Kategori pekerjaan | `code, name` | `description, active` |
| Jabatan | `code, category_code, name, description` | `aliases` dipisah titik koma, `active` |
| Skill | `role_code, name` | |
| Spesifikasi | `role_code, tier, computer, cpu_reference, cpu_r23_multi, ram_gb, ssd_gb, display, connectivity, reason` | `gpu_vram_gb` dengan default 0 |
| Perangkat pendukung | `role_code, category, keyword, reason` | `match_terms` dipisah titik koma, `priority` dengan default 90 |
| Software | `role_code, name` | |
| Pemetaan manual | `job_title_key, role_code` | |

Gunakan `active` bernilai 1 atau 0 dan `computer` bernilai `laptop`, `desktop`, atau `either`. Isi `tier` dengan `MINIMUM` atau `STANDARD`. Setiap kapasitas STANDARD minimal sama dengan MINIMUM. Prioritas pencarian perangkat pendukung menerima 1–120. File dibatasi 25 MB; XLSX dibatasi 100 MB setelah dekompresi. Satu file master dapat berisi hingga 20.000 baris. Satu file lowongan atau produk dapat berisi hingga 100.000 baris.

## Backup dan restore

Unduh snapshot SQLite dari **Template & Backup** atau gunakan skrip backup yang tercantum pada panduan distribusi. Cadangan migrasi disimpan dengan prefix `voicejob_before_job_roles`. Untuk memulihkan snapshot, hentikan aplikasi dan proses scraper, cadangkan database yang sedang aktif, periksa snapshot dengan `PRAGMA quick_check;` dan `PRAGMA foreign_key_check;`, lalu pulihkan snapshot melalui SQLite Backup API atau mode `replace` pada skrip bundel jika cadangan berupa bundel. Setelah aplikasi kembali berjalan, periksa statistik, pemetaan jabatan, dan hasil pencarian. Mode `merge` bundel lowongan menggabungkan baris lowongan. Gunakan snapshot lengkap atau impor template master untuk memindahkan profil. [Panduan distribusi database](DATABASE_DISTRIBUTION.md)

SQLite bersifat lokal pada masing-masing instalasi. Untuk pemakaian tim, jalankan satu aplikasi pada satu server dengan penyimpanan persisten untuk `VOICEJOB_DB_PATH`, `VOICEJOB_PRODUCTS_DB_PATH` dan folder backup. Jalur tulis impor menggunakan transaksi SQLite dan penguncian penulis. Akses Admin Data memakai kata sandi bersama yang dikonfigurasi di server. Gunakan kontrol akses deployment jika dibutuhkan identitas admin per orang.

## Menjalankan dan menguji

```powershell
.\run.bat
.\.venv\Scripts\python.exe -m pytest -q
```

Buka `http://localhost:8501`. Gunakan `install.bat` untuk menyiapkan venv jika belum tersedia. Tes memeriksa profil lintas kategori, template, batas file, relasi, duplikat, rollback, akses admin, persistence lintas proses, serta integrasi rekomendasi. Provider live dapat dikonfigurasi seperti di [panduan sumber produk](LIVE_PRODUCT_SOURCES.md).

Master mencakup profesi lintas industri dengan alias awal Indonesia dan Inggris. Cakupan geografis lowongan tetap mengikuti adapter yang dikonfigurasi. Stok dan cakupan perangkat live bergantung pada provider. Katalog SQLite awal terutama berisi perangkat keamanan dan jaringan, sehingga beberapa jabatan baru dapat menampilkan profil lengkap walau produk offline belum tersedia. Untuk pekerjaan klinis, profil perangkat mencakup penggunaan komputer kerja umum dan pengelolaan data institusi. Persyaratan perangkat khusus mengikuti kebijakan institusi.
