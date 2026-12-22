# Sumber Data Produk Mode Live

Mode **Live scraping** mengambil produk dari provider online melalui adapter terpisah di `src/products/live/`.
Katalog offline (`data/products.db`) **tidak** dibaca pada mode ini, dan hasil live **tidak** ditulis ke katalog
(hanya ke cache sementara `data/cache/live_products_cache.db`, TTL 6 jam, maks. 400 entri).

## Alur

1. Pengguna memilih lowongan → `job_needs()` memetakan kebutuhan (judul + skill + deskripsi + kualifikasi) ke kategori.
2. `generate_product_keywords()` membuat kata kunci spesifik (Indonesia/Inggris) dari aturan, kategori, dan bukti lowongan.
3. Setiap kata kunci dikirim ke semua provider aktif (cache dicek lebih dulu kecuali pengguna menekan **Coba ulang**).
4. Produk divalidasi (`validate_candidate`): nama, URL, harga, mata uang, kesesuaian fungsi kategori, aturan CCTV.
5. Duplikat dibuang (URL kanonis, lalu nama + toko).
6. Produk diberi skor 0–100: fungsi 40, skill 20, deskripsi pekerjaan 10, kelengkapan 20, kualitas sumber 10.
7. Keberagaman: kategori digilir sesuai prioritas kebutuhan, maksimal satu produk per keluarga fungsi pada putaran pertama.
8. UI menampilkan status per sumber (berhasil/gagal/ditolak/waktu habis/belum dikonfigurasi), jumlah, waktu, pesan, tombol coba ulang.

## Kelayakan sumber (diverifikasi 20 Des 2026)

| Sumber | Jenis akses | robots.txt / ketentuan | Data yang tersedia | Status di aplikasi |
|---|---|---|---|---|
| **Plaza IT** (plazait.co.id) — toko komputer resmi, Medan/Banda Aceh, kirim se-Indonesia | HTML server-side halaman kategori `/product/kategori/?kategori_path=…&p=n`; halaman produk ber-JSON-LD `schema.org/Product` | `robots.txt`: `Allow` halaman kategori dan produk; **`Disallow /product/search/`, `?q=`, filter brand/harga/spec/sort** → pencarian situs tidak dipakai, penyaringan kata kunci dilakukan lokal. S&K: "dilarang … scraping tidak sah" → provider dibatasi pada jalur yang diizinkan robots, 1 halaman/kategori/permintaan, jeda ≥ 2 s, cache 6 jam, atribusi + tautan ke halaman asli. Nonaktifkan lewat `settings.yaml` bila kebijakan berubah. | nama, harga (termasuk rentang varian), URL, gambar, status stok, jumlah terjual, kategori toko; detail opsional: deskripsi/spesifikasi, merek, SKU | **Aktif default**, tanpa API key. Kategori: laptop, monitor, SSD, router/switch/AP/WiFi adapter, network tools/kabel, server, NAS, UPS, keyboard. |
| **Google Shopping via SerpAPI** | API JSON resmi pihak ketiga (`engine=google_shopping`, `gl=id`, `hl=id`) | Ketentuan SerpAPI; kuota per akun (paket gratis tersedia) | judul, harga, merchant, tautan, gambar, rating | Aktif bila `VOICEJOB_SERPAPI_KEY` diisi. |
| **Google Shopping via Serper.dev** | API JSON (`POST /shopping`) | Ketentuan Serper; kredit gratis awal | judul, harga, merchant, tautan, gambar, rating | Aktif bila `VOICEJOB_SERPER_API_KEY` diisi. |
| **eBay Browse API** | API resmi marketplace, OAuth client credentials | Ketentuan eBay Developer Program | judul, harga (USD untuk EBAY_US), tautan, gambar, kondisi, penjual, lokasi | Aktif bila `VOICEJOB_EBAY_CLIENT_ID` + `VOICEJOB_EBAY_CLIENT_SECRET` diisi. |
| Tokopedia, Shopee, Blibli, Bukalapak | HTML/API internal | `robots.txt` melarang halaman pencarian (`/search`, `/cari/*`, `?search`), API internal tidak resmi, proteksi anti-bot | — | **Tidak di-scrape**. Hanya tautan pencarian manual (fitur tambahan, ditandai bukan hasil pengambilan). |
| Bhinneka | HTML | `Disallow /search`, `Content-Signal: ai-train=no` | — | Tidak dipakai. |
| Pricebook, Jakmall | HTML client-side (produk dimuat JavaScript) | robots mengizinkan, tetapi data tidak tersedia tanpa browser | — | Tidak dipakai (butuh browser otomatis; di luar kebijakan proyek). |

Pembuktian live 20 Des 2026 (lihat laporan akhir): IT Support → router MikroTik, switch managed, tang crimping, kabel LAN Cat6,
laptop; semua dengan harga Rupiah, URL produk asli, dan waktu pengambilan dari Plaza IT.

## Konfigurasi

`config/settings.yaml` → bagian `products.live`:

```yaml
products:
  offline_limit: 4
  live:
    enabled: true
    limit: 6                      # kartu produk yang ditampilkan
    max_keywords: 6
    max_keywords_per_category: 2
    results_per_keyword: 10
    request_timeout_sec: 12
    rate_limit_sec: 2.0
    cache_ttl_minutes: 360
    cache_max_entries: 400
    providers:
      plazait: {enabled: true, max_pages: 1, max_detail_pages: 0}
      serpapi_shopping: {enabled: true, country: id, language: id}
      serper_shopping: {enabled: true, country: id, language: id}
      ebay_browse: {enabled: true, marketplace: EBAY_US}
```

API key disimpan di `.env` (lihat `.env.example`), **tidak** di `settings.yaml` dan tidak di Git.

## Menambah provider baru

1. Buat kelas turunan `BaseProductProvider` di `src/products/live/<nama>.py` dengan `code`, `name`, `access_note`,
   `configuration_hint`, `is_configured()`, dan `search(keyword, category, limit) -> ProviderResult`.
2. Kembalikan `LiveProduct` hanya dengan field yang benar-benar ada di respons sumber.
3. Tangani kegagalan dengan `classify_exception()`; jangan melempar exception jaringan.
4. Daftarkan kelas di `build_providers()` (`src/products/live/service.py`) dan tambahkan blok opsinya di `settings.yaml`.
5. Tambahkan tes dengan fixture (tanpa jaringan) seperti `tests/test_live_products.py`.

## Mengetahui apakah pengambilan berhasil

Pada detail lowongan (mode live) tampil: status pengambilan, produk ditemukan/ditampilkan, waktu pengambilan,
tabel per sumber (status, jumlah, dari cache, ms, pesan), sumber yang gagal (merah), daftar produk ditolak validasi,
dan provider yang belum dikonfigurasi. Status `failed` berarti tidak ada sumber yang merespons; aplikasi **tidak**
menampilkan data offline sebagai pengganti dan menyarankan mencoba ulang atau beralih ke mode offline.

## Batasan

- Plaza IT adalah satu toko; cakupan merek/harga terbatas pada stoknya dan tidak selalu memuat spesifikasi pada daftar
  (ambil detail dengan `max_detail_pages > 0`, lebih lambat).
- Provider Google Shopping/eBay membutuhkan akun dan kuota; tanpa key statusnya "belum dikonfigurasi".
- Kata kunci dibuat dari aturan konfigurasi; lowongan tanpa sinyal perangkat kerja tidak menghasilkan rekomendasi.
- Tidak ada konversi mata uang (eBay menampilkan USD apa adanya).
