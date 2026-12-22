# Audit awal dan rencana pengembangan

Audit dilakukan pada root aplikasi aktif. Salinan proyek di `voicejob-ai-dynamic-product-discovery/` memiliki basis data sendiri (723 lowongan dan 0 produk) dan dikecualikan dari implementasi. Root aktif tidak memiliki metadata Git.

## Temuan

| Bagian | Kondisi awal |
|---|---|
| Aplikasi | `app/main.py` mendaftarkan sepuluh halaman Streamlit. Detail lowongan di `app/components/job_detail.py` sudah menjadi pintu masuk rekomendasi produk. `app/components/state.py` menyimpan pilihan mode dan instance layanan. |
| Lowongan | `src/pipeline` menghubungkan pengenalan suara, NLP, scraper, pembersihan, SQLite dan pemeringkat TF-IDF. Adapter berada di `src/scraper/adapters`. Offline mencari di SQLite; live memakai adapter yang dipilih dan menyimpan data lowongan sesuai alur saat ini. |
| Produk | `src/products/recommendation.py` memakai aturan YAML berbasis bukti. `src/products/service.py` memilih katalog offline atau layanan provider live. Validasi fungsi, URL, harga, deduplikasi dan diversifikasi sudah tersedia. Tech Scraper bridge dan importer snapshot merupakan jalur lain yang sudah ada. |
| Cache | Provider menyimpan respons dengan TTL dan batas entri di SQLite terpisah. Detail menyimpan hasil live per lowongan di sesi. Cache per lowongan dapat kedaluwarsa ketika profil role diubah. |
| Impor | Admin Data dan CLI sudah mendukung CSV/XLSX untuk lowongan dan produk, dengan preview, template, backup, riwayat, dan pelaporan. Akses web terbuka saat kata sandi kosong. Jalur lowongan mendaftarkan sumber dalam transaksi terpisah. Belum ada impor master role atau pilihan untuk melewati baris existing. |
| Konfigurasi dan pengujian | Pengaturan, bobot, kategori produk dan aturan lowongan dikelola di `config/`. Dependensi Streamlit dan openpyxl sudah tersedia di venv. `pytest.ini` menunjuk ke `tests/` dan mengecualikan salinan proyek. Dokumentasi impor, skema, deployment dan distribusi sudah tersedia. |

## SQLite sebelum perubahan

| File | Tabel dan jumlah baris |
|---|---|
| `data/voicejob.db` | `jobs` 725, `job_sources` 6, `speech_transcriptions` 3, `nlp_results` 39, `search_history` 37, `job_recommendations` 680, `scraping_logs` 186, `evaluation_results` 121, `uat_responses` 0, `import_history` 0 |
| `data/products.db` | `products` 25.017. 24.939 tanpa kategori, 35 network, 28 UPS dan 15 firewall. |
| `data/cache/live_products_cache.db` | `live_product_cache` 23. |

Ketiga file aktif lulus `quick_check` dan `foreign_key_check`. `jobs` memiliki 30 kolom, PK job_id, URL unik, FK ke job_sources, dan indeks judul, kota, provinsi, kategori, sumber, fingerprint, kata kunci dan tanggal. Riwayat pencarian merujuk NLP/transkripsi; rekomendasi merujuk pencarian serta lowongan. `products` memiliki 15 kolom, PK (source_id, source_product_id), URL kanonis unik, indeks kategori dan waktu scraping. Cache memiliki kunci unik dan indeks kedaluwarsa. Skema kolom existing tersedia di `src/database/schema.sql` dan `database/products.sql`.

## Rencana sebelum perubahan kode

1. Tambahkan migrasi atomik pada SQLite lowongan, dengan penanda versi, snapshot konsisten sebelum migrasi database existing dan seed satu kali. Pertahankan tabel existing. Gunakan entitas kategori, role, skill, software, tier perangkat, perangkat pendukung, dan pemetaan judul manual.
2. Berikan kode stabil, alias lokal, profil workload, dan alasan per role untuk lima belas kategori. Gunakan pencocokan judul yang konservatif. Tampilkan status ambigu atau belum dikenal dan gunakan rekomendasi berbasis bukti existing tanpa membuat spesifikasi.
3. Perluas Admin Data dan alur impor existing. Wajibkan autentikasi admin, tambahkan template, validasi relasi, pilihan update, preview, backup, transaksi dan riwayat. Pengelolaan kategori/role memakai kode yang sama saat edit atau menonaktifkan.
4. Hubungkan profil ke jalur offline/live existing. Beri label tier hanya saat seluruh persyaratan terverifikasi. Pertahankan status provider, cache, batas pencarian, dan validasi. Katalog saat ini membutuhkan tambahan produk kerja agar hasil untuk profesi non-IT tersedia secara offline.
5. Uji migrasi pada salinan SQLite, rollback, persistensi lintas proses, akses admin, pemetaan lintas profesi, dan pemisahan mode. Laporkan regresi dan batas verifikasi provider yang dapat diakses.
