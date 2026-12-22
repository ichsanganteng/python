# VoiceJob AI × Tech Scraper — Audit & Tahap 1

## Ringkasan
- VoiceJob AI sudah memiliki modul `src/products/` (normalisasi, importer, repository, recommendation) dan UI rekomendasi pada detail lowongan.
- Live scraping yang sudah ada di VoiceJob AI adalah pipeline lowongan kerja. Belum ada bukti bahwa tombol/alur tersebut menjalankan scraping produk.
- Tech Scraper V4.3.6 memiliki engine, adapter, classifier, validator, deduplicator, SQLite storage, checkpoint, dan export. Preset 25.000 yang dikirim berfokus pada Security & Surveillance; jangan jadikan preset itu konfigurasi utama rekomendasi karier.
- ZIP Tech Scraper tidak menyertakan database output aktif. CSV Security yang terlampir adalah data kategori Security, bukan katalog lintas kategori.

## Perubahan Tahap 1
Ditambahkan:
- `voicejob-ai/src/products/tech_scraper_bridge.py`: bridge read-only untuk membaca skema SQLite Tech Scraper V4.x dan membuat snapshot sementara yang sesuai dengan kontrak importer VoiceJob AI.
- `voicejob-ai/tests/test_tech_scraper_bridge.py`: dua test fixture untuk pemetaan skema, import, perlindungan database sumber, dan penolakan skema yang tidak cocok.

Test yang dijalankan:
- `pytest -q tests/test_tech_scraper_bridge.py`
- Hasil: **2 passed**.

## Cara kerja bridge
1. Membuka database sumber dalam mode read-only.
2. Membaca tabel `products`.
3. Memetakan `source_website` → `source_id`, `product_id` → `source_product_id`, `seller` → `marketplace`, dan `subcategory/category` ke kategori sumber.
4. Membuat snapshot SQLite sementara.
5. Memanggil importer VoiceJob AI yang sudah ada, termasuk backup dan deduplikasi.
6. Tidak menulis atau menghapus database sumber.

Contoh pemakaian dari root proyek VoiceJob AI:
```python
from pathlib import Path
from src.config import get_path
from src.products.tech_scraper_bridge import import_tech_scraper_snapshot

result = import_tech_scraper_snapshot(
    Path(r"E:\path\to\scraper.db"),
    get_path("products_database"),
)
print(result)
```

## Batasan yang belum selesai
Bridge ini adalah jalur impor data, bukan pemicu live scraping. Tahap berikutnya harus:
1. Menyediakan runner/adapter yang menjalankan engine Tech Scraper dengan kategori dan sumber yang dipilih.
2. Membatasi kategori awal ke kebutuhan profesi: laptop, monitor, SSD/storage, dan networking.
3. Menghormati robots.txt, rate limit, larangan akses, dan batas halaman; jangan mencoba melewati CAPTCHA/403.
4. Mengimpor hasil run ke `products.db` melalui bridge.
5. Menambahkan kontrol UI yang terpisah dari Live Job Scraping, misalnya tombol **Perbarui Katalog Produk** di area admin/pengaturan, bukan melakukan scraping setiap kali detail lowongan dibuka.
6. Menambahkan status, jumlah kandidat/produk diterima/ditolak, waktu update, dan pesan kegagalan yang transparan.
7. Menjalankan test end-to-end untuk alur: job dipilih → kebutuhan profesi dipetakan → produk relevan tampil.

## Catatan penting
- Jangan mengimpor CSV Security sebagai dataset produk umum.
- Jangan menghapus atau mengubah database lowongan.
- Jangan menyimpan API key, cookie, atau kredensial dalam source.
- Jangan mengklaim semua adapter bekerja tanpa pengujian sumber yang aktual.


## Tahap 2 — Live Product Scraping dan UI
Ditambahkan:
- `src/products/live_scraper.py`: runner dengan target maksimal 200, maksimal 3 halaman per sumber, delay 2–4 detik, retry 1, dan timeout 15 menit.
- `app/pages/product_catalog.py`: halaman katalog, status jumlah produk, dan tombol **Mulai Live Product Scraping**.
- Kategori default scraper: 5 (Computer & Laptop), 6 (PC Components), 7 (Computer Peripherals), 9 (Networking Equipment), dan 10 (Network Infrastructure).
- Hasil scraping dari SQLite scraper diimpor ke `data/products.db`; database lowongan tidak disentuh.

## Menjalankan di lingkungan aplikasi
Folder source Tech Scraper harus tersedia sebagai folder `tech_scraper_v4_1` pada server atau path yang dikonfigurasi melalui environment variable `TECH_SCRAPER_ROOT`. Contoh:
```text
TECH_SCRAPER_ROOT=/app/tech_scraper_v4_1
```
Di Windows PowerShell:
```powershell
$env:TECH_SCRAPER_ROOT = "E:\uts-ai\scrap_new2\tech_scraper_v4_1"
streamlit run app/main.py
```
Pastikan Chrome/Chromium dan driver yang kompatibel tersedia sesuai kebutuhan engine. Jangan menaruh `.env`, cookies, kredensial, model besar, `output/`, atau database mentah di patch.

## Pengujian
- `pytest -q tests/test_tech_scraper_bridge.py` → **3 passed**.
- Test ketiga menjalankan alur fixture penuh: baris produk Tech Scraper → bridge/importer → katalog VoiceJob → pilih lowongan Software Engineer → job needs → rekomendasi laptop.
- Pengujian live terhadap marketplace tidak dijalankan dari lingkungan ini; perlu dijalankan pada host yang memiliki browser/driver dan akses jaringan. Adapter tetap harus menghormati robots.txt, rate limit, dan penolakan sumber.
- Percobaan mengumpulkan `test_product_integration.py` di lingkungan ini tidak dapat dimulai karena Streamlit tidak terpasang; bukan kegagalan assertion. Jalankan suite lengkap dalam environment proyek setelah `pip install -r requirements.txt`.
