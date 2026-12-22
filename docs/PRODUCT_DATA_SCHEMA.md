# Skema Dataset Produk (impor anggota tim)

Dokumen ini menjelaskan format file yang diterima `scripts/import_products.py` dan pemetaannya ke tabel
`products` di `data/products.db` (skema aktual: `database/products.sql`).

## Tabel `products` (skema aktual)

| Kolom | Tipe | Keterangan |
|---|---|---|
| `source_id` | TEXT NOT NULL | Kode sumber/marketplace (`tokopedia`, `plaza it`, `toko_kampus`). Bagian kunci utama. |
| `source_product_id` | TEXT NOT NULL | ID produk di sumber. Bila kosong saat impor, diisi URL kanonis. Bagian kunci utama. |
| `product_name` | TEXT NOT NULL | Nama produk apa adanya dari sumber. **Harus menyebut jenis perangkat** agar dapat dikategorikan. |
| `marketplace` | TEXT NOT NULL | Nama toko/penjual atau marketplace. Default = `source_id`. |
| `category` | TEXT | Kategori VoiceJob (lihat daftar di bawah). Diisi otomatis dari nama produk; NULL bila tidak dikenali. |
| `brand` | TEXT | Merek. |
| `price` | REAL (> 0) | Harga numerik tanpa pemisah ribuan. |
| `currency` | TEXT | Kode 3 huruf (`IDR`, `USD`). |
| `description` | TEXT | Deskripsi produk. |
| `specifications` | TEXT | JSON objek `{"RAM": "16 GB"}` atau baris `kunci: nilai`. |
| `product_url` | TEXT | URL produk (http/https). |
| `canonical_url` | TEXT UNIQUE | URL tanpa parameter pelacakan; mencegah duplikat lintas sumber. |
| `image_url` | TEXT | URL gambar (gambar **tidak** diunduh; hanya URL disimpan). |
| `scraped_at` | TEXT | Waktu pengambilan ISO 8601. Data lama tidak menimpa data yang lebih baru. |
| `source_record` | TEXT NOT NULL | JSON ringkas field sumber yang tidak ada di kolom (keterlacakan). |

Indeks: kunci utama `(source_id, source_product_id)`, `canonical_url` UNIQUE, `idx_products_category`,
`idx_products_scraped_at`.

## Kategori produk yang dikenali

Didefinisikan di `config/product_categories.yaml` (kode → label): `laptop` (Laptop), `monitor` (Monitor), `ssd` (SSD),
`network` (Perangkat jaringan: router/switch/access point/adapter), `network_tools` (Peralatan instalasi jaringan:
LAN tester, crimping, kabel UTP), `server`, `nas`, `ups`, `keyboard`, `pen_tablet`, `firewall`.

Kategori ditentukan dari **nama produk** (istilah pada `name_terms`), dengan pengecualian aksesori/suku cadang dan
produk berfungsi lain (`exclude_terms`, mis. detektor asap yang memuat kata "monitor", capture card yang memuat kata
"laptop", DVR yang memuat kata "SSD"). Kolom `category` pada file hanya dipakai sebagai cadangan bila nama tidak
menyebut jenis perangkat, dan **tidak** dipakai untuk perangkat jaringan. Produk yang tidak dapat dikategorikan tetap
disimpan (sebagai aset dataset) tetapi tidak ikut rekomendasi.

## Format file impor

Format: `.csv`, `.json` (daftar objek atau kunci `products`), `.jsonl`, `.xlsx`. Template:
`data/import/templates/products_template.csv` dan `products_template.json`. Simpan dataset di `data/import/products/`.

| Kolom | Wajib | Format | Catatan |
|---|---|---|---|
| `product_name` | **ya** | teks ≥ 3 karakter | Sertakan jenis perangkat: "TP-Link Archer AX53 **Router** WiFi 6". |
| `product_url` | **ya** | URL http(s) | Kunci duplikasi (kanonis). URL palsu/`example.com`/`.invalid` ditolak. |
| `source_id` | tidak | kode huruf kecil | Default dari `--source`. |
| `source_product_id` | tidak | teks | ID/SKU di sumber; default URL kanonis. |
| `marketplace` | tidak | teks | Nama toko/penjual. |
| `category` | tidak | kode atau alias kategori | Kode tidak dikenal → baris ditolak. |
| `brand` | tidak | teks | |
| `price` | tidak | `13499000`, `13.499.000`, `Rp 13.499.000`, `1,500,000.00`, `$199.99` | Harus angka positif; teks tak terbaca → ditolak. Rentang (`Rp 1.000.000 - Rp 2.000.000`) memakai nilai terendah. |
| `currency` | tidak | kode 3 huruf | Default `IDR` bila harga ada. |
| `description` | tidak | teks | |
| `specifications` | tidak | JSON objek, atau `RAM: 16 GB; SSD: 512 GB` | Disimpan sebagai JSON. |
| `image_url` | tidak | URL http(s) | Hanya URL; tidak mengunduh gambar. |
| `scraped_at` | tidak | ISO 8601 (`2026-12-20T10:00:00+07:00`) | Default waktu impor. |

## Validasi, duplikasi, dan relevansi

- **Validasi baris** (`--dry-run` menampilkan alasan per baris): nama, URL, harga, mata uang, kategori, waktu, gambar.
- **Duplikat dalam file**: URL kanonis sama → hanya baris pertama diproses.
- **Duplikat di database**: identitas `(source_id, source_product_id)` sama → diperbarui bila data lebih baru,
  `unchanged` bila sama; `canonical_url` milik produk lain → `duplicate_url` (tidak ditulis).
- **Relevansi**: setiap produk dinilai ulang saat rekomendasi (`validate_product_for_category`): nama harus menyebut
  jenis perangkat, tidak memuat istilah pengecualian, dan produk khusus CCTV hanya tampil bila lowongan menyebut CCTV.
- **Dilarang**: harga/URL/spesifikasi fiktif, gambar tidak sesuai, data duplikat, tautan pencarian sebagai produk.

## Perintah

```powershell
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia --dry-run
python scripts\import_products.py --file data\import\products\laptop_tokopedia.csv --source tokopedia
python scripts\db_report.py
```

Laporan impor (`logs\import\products_import_<waktu>.json`): baris dibaca, lolos validasi, ditolak (alasan),
duplikat di file, prediksi kategori, ditambahkan, diperbarui, tidak berubah, duplikat URL, ditolak normalisasi,
tanpa kategori, total katalog, lokasi backup.
