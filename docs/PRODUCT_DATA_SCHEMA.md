# Skema Dataset Produk (impor anggota tim)

Dokumen ini menjelaskan format file yang diterima `scripts/import_products.py` dan pemetaannya ke tabel
`products` di `data/products.db` (skema aktual: `database/products.sql`).

## Tabel `products` (skema aktual)

| Kolom | Tipe | Keterangan |
|---|---|---|
| `source_id` | TEXT NOT NULL | Kode sumber/marketplace (`tokopedia`, `plaza it`, `toko_kampus`). Bagian kunci utama. |
| `source_product_id` | TEXT NOT NULL | ID produk di sumber. Fallback impor adalah `product_id`, kemudian URL kanonis. Bagian kunci utama. |
| `product_name` | TEXT NOT NULL | Nama produk apa adanya dari sumber. |
| `marketplace` | TEXT NOT NULL | Marketplace sumber. Default mengikuti `source_id`. Nama penjual tersedia di `source_record`. |
| `category` | TEXT | Kode kategori VoiceJob. Kategori produk yang sudah tersimpan dipertahankan ketika identitas yang sama diimpor lagi. |
| `brand` | TEXT | Merek. |
| `price` | REAL (> 0) | Harga numerik tanpa pemisah ribuan. |
| `currency` | TEXT | Kode 3 huruf (`IDR`, `USD`). |
| `description` | TEXT | Deskripsi produk. |
| `specifications` | TEXT | JSON objek `{"RAM": "16 GB"}` atau baris `kunci: nilai`. |
| `product_url` | TEXT | URL produk (http/https). |
| `canonical_url` | TEXT UNIQUE | URL tanpa parameter pelacakan; mencegah duplikat lintas sumber. |
| `image_url` | TEXT | URL gambar (gambar **tidak** diunduh; hanya URL disimpan). |
| `scraped_at` | TEXT | Waktu pengambilan ISO 8601. Data lama tidak menimpa data yang lebih baru. |
| `source_record` | TEXT NOT NULL | JSON data sumber, termasuk kategori, subkategori, ID, penjual, harga asli, kata kunci, kolom metadata tambahan, dan alasan pemetaan jika tersedia. |

Indeks: kunci utama `(source_id, source_product_id)`, `canonical_url` UNIQUE, `idx_products_category`,
`idx_products_scraped_at`.

## Kategori produk yang dikenali

Konfigurasi memuat kategori lama dan hierarki Otomotif, Elektronik, serta Security & Surveillance. Produk baru dipetakan
berdasarkan fungsi yang ditunjukkan nama, subkategori, merek, deskripsi, atau atribut. Kata kunci scraping mendukung
bukti tersebut. Jika bukti untuk label sumber yang dikenali belum cukup, baris valid dapat disimpan dengan
`category = NULL`. Preview menampilkan alasan pemetaan dan alasan penolakan. Lihat [laporan taxonomy](PRODUCT_TAXONOMY.md)
untuk hierarki, alias, dan hasil pengujian.

## Format file impor

Format: `.csv`, `.json` (daftar objek atau kunci `products`), `.jsonl`, `.xlsx`. Template:
`data/import/templates/products_template.csv` dan `products_template.json`. Simpan dataset di `data/import/products/`.

| Kolom | Wajib | Format | Catatan |
|---|---|---|---|
| `product_name` | **ya** | teks ≥ 3 karakter | Sertakan jenis perangkat: "TP-Link Archer AX53 **Router** WiFi 6". |
| `product_url` | **ya** | URL http(s) | Kunci duplikasi (kanonis). URL palsu/`example.com`/`.invalid` ditolak. |
| `source_id` | tidak | kode huruf kecil | Default dari `--source`. |
| `source_product_id`, `product_id` | tidak | teks | ID/SKU dari sumber. |
| `marketplace`, `seller_name` | tidak | teks | Nama marketplace dan nama penjual dari sumber. |
| `category`, `subcategory` | tidak | teks | Label asli sumber. Kategori sumber asing tanpa subkategori yang dikenali atau bukti fungsi untuk kategori baru masuk daftar validasi. |
| `keyword_used` | tidak | teks | Kata kunci yang dipakai scraper. |
| `brand` | tidak | teks | |
| `price` | tidak | `13499000`, `13.499.000`, `Rp 13.499.000`, `1,500,000.00`, `$199.99` | Harus angka positif; teks tak terbaca → ditolak. Rentang (`Rp 1.000.000 - Rp 2.000.000`) memakai nilai terendah. |
| `currency` | tidak | kode 3 huruf | Default `IDR` bila harga ada. |
| `description` | tidak | teks | |
| `specifications` | tidak | JSON objek, teks, atau `RAM: 16 GB; SSD: 512 GB` | Format yang diberikan sumber tersedia di `source_record`. |
| `attributes` | tidak | JSON objek atau teks | Atribut tambahan untuk memeriksa fungsi produk. |
| `image_url` | tidak | URL http(s) | Hanya URL; tidak mengunduh gambar. |
| `scraped_at` | tidak | ISO 8601 (`2026-12-20T10:00:00+07:00`) | Boleh kosong jika waktu scraping tidak tersedia. |

File lama juga dapat menggunakan `name` atau `title`, `url` atau `link`, `seller`,
`source_website`, `sub_category`, dan `keyword`.

## Validasi, duplikasi, dan relevansi

- **Validasi baris** (`--dry-run` menampilkan alasan per baris): nama, URL, harga, mata uang, kategori, waktu, gambar.
- **Duplikat dalam file** diproses sekali per identitas produk atau URL kanonis.
- Identitas yang sudah tersimpan dilewati secara default pada CLI maupun Admin Data. Untuk pembaruan yang
  disengaja, gunakan `--update-existing` atau pilih **Perbarui data yang sudah ada**. Impor melaporkan URL
  kanonis yang dimiliki produk lain sebagai `duplicate_url`.
- **Relevansi** dinilai ulang saat rekomendasi. Kategori baru menggunakan bukti fungsi, pengecualian produk aksesori,
  dan hubungan dengan kebutuhan lowongan.
- **Dilarang**: harga/URL/spesifikasi fiktif, gambar tidak sesuai, data duplikat, tautan pencarian sebagai produk.

## Perintah

```powershell
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia --dry-run
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia
python scripts\db_report.py
```

Laporan JSON di `logs/import/` memuat jumlah valid, ditolak, duplikat, dan valid yang belum terpetakan, serta contoh
baris dengan label sumber, hasil pemetaan, alasannya, dan kategori yang tersimpan untuk identitas yang sudah ada.
