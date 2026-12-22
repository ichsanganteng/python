# Taxonomy Produk VoiceJob AI

## Kategori lama

| Kode | Label | Kode | Label |
|---|---|---|---|
| `laptop` | Laptop | `desktop` | Komputer desktop |
| `monitor` | Monitor | `console_adapter` | Kabel konsol atau adaptor serial |
| `ssd` | SSD | `headset` | Headset atau headphone |
| `network` | Perangkat jaringan | `smartphone` | Smartphone |
| `network_tools` | Peralatan instalasi jaringan | `powerbank` | Power bank |
| `server` | Server | `security_key` | Kunci keamanan |
| `nas` | NAS | `barcode_scanner` | Pemindai barcode |
| `ups` | UPS | `label_printer` | Printer label |
| `keyboard` | Keyboard | `receipt_printer` | Printer struk |
| `pen_tablet` | Pen tablet | `document_scanner` | Pemindai dokumen |
| `firewall` | Firewall appliance | `webcam` | Webcam |

## Kategori baru

| Kategori utama | Kelompok | Subkategori yang bisa dipetakan |
|---|---|---|
| Otomotif (`otomotif`) | Powertrain & Elektrifikasi | Kendaraan Listrik, Kendaraan Komersial, Komponen Kendaraan Hybrid |
| Otomotif | Drivetrain, Kaki-kaki & Aftermarket | Sistem Transmisi, Ban & Velg, Modifikasi Kendaraan |
| Elektronik (`elektronik`) | Komputasi Personal | Laptop Gaming, Laptop Business, Ultrabook |
| Elektronik | Perangkat Bergerak | Smartphone, Handphone |
| Elektronik | Smart Living & Rumah Tangga | Home Appliances, Smart Home & IoT |
| Elektronik | Imaging, Storage & Output | Camera & Photography, Storage Device, Printing Equipment |
| Security & Surveillance (`security_surveillance`) | Pengawasan Visual (Optik & Termal) | CCTV & Surveillance, Thermal Camera |
| Security & Surveillance | Proteksi Perimeter & Keamanan Fisik | Perimeter Security & Vehicle Security, Alarm & Intrusion Alarm, Fire Detection |
| Security & Surveillance | Kontrol Akses Fisik & Pintu Masuk | Electronic Lock / Locking System, Biometric & Biometric Access, RFID Access Control, Physical Access & Entrance Control |
| Security & Surveillance | Infrastruktur Jaringan & Pertahanan Siber | Networking Equipment, IoT & Smart Home Security, Network Firewall, Cybersecurity & Network Defense |

Kode, induk, istilah fungsi, pengecualian, dan alias untuk 42 entri baru tersedia di [konfigurasi kategori produk](../config/product_categories.yaml).
Pencarian pada kategori utama atau kelompok mencakup subkategorinya. Statistik menyajikan jumlah produk yang ditetapkan langsung
dan jumlah kumulatif tiap hierarki.

## Alias dan pemetaan

| Label sumber | Tujuan atau cara pemetaan |
|---|---|
| `Electronics`, `Electronic` | Elektronik. Fungsi produk menentukan subkategori. |
| `Automotive` | Otomotif. Fungsi produk menentukan subkategori. |
| `Security`, `Security and Surveillance` | Security & Surveillance |
| `CCTV & Video Surveillance` | Pengawasan Visual (Optik & Termal) |
| `Emergency, Communication & Safety` | Security & Surveillance untuk produk yang cocok dengan fungsi yang didukung. |
| `Telecomm`, `Telecom`, `Telecommunications`, `Telecommunication Devices`, `IoT & Smart Home` | Label dikenal. Periksa fungsi produk untuk menentukan tujuan. |

| Produk | Hasil pemetaan berdasarkan bukti fungsi dan sumber |
|---|---|
| Lenovo ThinkPad, ASUS ROG Gaming Laptop, MacBook Air | Laptop Business, Laptop Gaming, Ultrabook |
| Samsung Galaxy Smartphone, Nokia 3310, External NVMe SSD | Smartphone, Handphone, Storage Device |
| Handy Talky pada sumber `Telecomm` | Belum terpetakan dengan konfigurasi bawaan. |
| CCTV Camera, Thermal Camera | CCTV & Surveillance, Thermal Camera |
| Network Switch, Network Firewall | Networking Equipment, Network Firewall dengan konteks sumber yang sesuai. Kode `network` dan `firewall` tetap didukung. |
| Smart Door Lock, RFID Reader, Fire Alarm | Electronic Lock / Locking System, RFID Access Control, Fire Detection |
| Electric Vehicle Charger, Transmission Gearbox | Kendaraan Listrik, Sistem Transmisi |

Alias inti kategori lama tetap tersedia. Subkategori yang setara dapat melayani kebutuhan rekomendasi lama setelah lolos
validasi fungsi, misalnya Storage Device hanya cocok untuk kebutuhan SSD jika perangkat itu memang SSD. Produk dengan
bukti fungsi yang kurang atau saling bertentangan tampil sebagai belum terpetakan. Kategori sumber asing tanpa bukti
yang cukup memerlukan pemeriksaan alias atau data.

## Penyimpanan dan administrasi

- Skema tabel `products` tetap sama. Kolom `category` menyimpan kode VoiceJob. Label sumber, subkategori sumber, penjual,
  kata kunci, dan alasan pemetaan tersimpan di `source_record` bila tersedia.
- Impor ulang dengan identitas yang sama mempertahankan kategori yang tersimpan. Pembaruan kolom lain mengikuti aturan
  timestamp dan duplikasi. Preview menampilkan kategori tersimpan di samping hasil pemetaan.
- Admin Data → Kategori Produk menampilkan hierarki, status, statistik, alias, dan label sumber yang belum terpetakan.
  Admin dapat menambah kategori atau subkategori, mengubah label atau induk kategori baru, menonaktifkan cabang,
  dan mengelola alias tambahan. Kode dan definisi kategori lama dilindungi.
- Perubahan admin disimpan saat pertama kali diterapkan di `products.taxonomy.db`, di samping katalog produk sesuai
  konfigurasi lokal. File ini menyimpan perubahan registri, terpisah dari tabel produk SQLite.
  Definisi tambahan lokal mengikuti file registri itu jika katalog dipindahkan ke instalasi lain.
- Offline Catalog menggunakan SQLite lokal. Pencarian live menggunakan provider aktif dan cache live. Jalur Tech Scraper
  yang memang diaktifkan untuk impor menggunakan label kategori dan subkategori asli dari snapshot.

## Hasil audit dan preview

Seluruh 22 entri lama beserta aturan pengecualian dan pengubah kata kuncinya identik dengan versi sebelumnya.
Audit SQLite secara baca saja menemukan 25.017 baris katalog dengan distribusi berikut.

| Kode tersimpan | Produk |
|---|---:|
| `network` | 35 |
| `firewall` | 15 |
| `ups` | 28 |
| Tanpa kategori | 24.939 |

`PRAGMA quick_check` menghasilkan `ok`. Checksum SHA-256 katalog cocok sebelum dan sesudah implementasi. Pencarian
katalog menemukan produk untuk ketiga kode yang terisi. Rekomendasi offline pada skenario Network Engineer
mengembalikan produk `firewall` dan `ups`. Suite `pytest` lulus 318 pengujian, termasuk hierarki Streamlit,
perlindungan kategori lama, impor dan duplikasi, serta pemeringkatan live dengan provider uji.

### Dry run 25.000 produk

Spesifikasi menyebut ukuran batch. Preview menggunakan sampel sistematis 25.000 dari 95.697 baris berlabel
`Electronics` pada sheet `Data_Gabungan` di `E:/Download/gabungan_produk_teknologi.xlsx`. Sampel mengambil baris
dengan indeks berbasis nol `floor(i × 95.697 / 25.000)` setelah menyaring label `Electronics`.

| Hasil | Baris |
|---|---:|
| Dibaca | 25.000 |
| Valid setelah deduplikasi | 24.962 |
| Ditolak validasi | 0 |
| Duplikat dalam sampel, dilewati | 38 |
| Valid dengan kategori baru | 5.789 |
| Valid dengan kategori lama | 2.164 |
| Valid dan belum terpetakan | 17.009 |

Tiga label subkategori dengan jumlah belum terpetakan terbanyak adalah Mobile Devices (3.013), Telecommunication
Devices (2.692), dan Computer Components (2.550). Jumlah belum terpetakan merupakan bagian dari baris valid.
Laporan `logs/import/products_import_20261222_181112_685748_dryrun.json` memuat distribusi lengkap dan contoh
baris beserta alasannya. Pemeriksaan memakai dry run. Status batch asli yang disebut dalam spesifikasi masih
perlu dipastikan karena workbook gabungan memuat beberapa batch sumber.

### File yang diubah

- Konfigurasi dan penyimpanan registri melalui `config/product_categories.yaml`, `config/job_product_rules.yaml`,
  `src/products/categories.py`, dan `.gitignore`.
- Pemetaan dan impor melalui `src/products/classification.py`, `src/products/normalization.py`,
  `src/products/dataset_import.py`, `src/products/importer.py`, `src/products/tech_scraper_bridge.py`,
  `src/products/optimize.py`, dan `scripts/import_products.py`.
- Katalog dan rekomendasi melalui `src/products/repository.py`, `src/products/recommendation.py`, `src/products/service.py`,
  `src/products/live/service.py`, `src/products/keywords.py`, dan `src/products/quality.py`.
- Antarmuka melalui `app/pages/admin_data.py`, `app/pages/product_catalog.py`, `app/components/product_categories.py`,
  dan `app/components/job_detail.py`.
- Verifikasi dan dokumentasi melalui `tests/test_additive_product_taxonomy.py`, `tests/test_import_admin_ui.py`,
  `docs/PRODUCT_DATA_SCHEMA.md`, dan laporan ini.
