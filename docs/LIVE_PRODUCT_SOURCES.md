# Sumber Data Produk Mode Live

Mode **Live scraping** menggunakan adapter di `src/products/live/`. Tokopedia mendapat prioritas utama
setelah feed berizin dikonfigurasi. Plaza IT tersedia sebagai sumber sekunder. Katalog offline
(`data/products.db`) tetap tersedia saat mode Live dipilih, di detail lowongan dan halaman Katalog Produk.

## Alur

1. Pengguna memilih lowongan. Profil jabatan, skill, deskripsi, dan kualifikasi menentukan kategori perangkat dan spesifikasi Minimum dan Standard dari master jabatan.
2. `generate_product_keywords()` membuat kata kunci spesifik (Indonesia/Inggris) dari aturan, kategori, dan bukti lowongan.
3. Kata kunci dikirim ke Tokopedia terlebih dahulu jika terkonfigurasi, kemudian ke sumber tambahan yang terkonfigurasi. Tombol **Coba ulang** mengambil data baru.
4. Produk divalidasi (`validate_candidate`): nama, URL, harga, mata uang, kesesuaian fungsi kategori, aturan CCTV.
5. Duplikat dibuang berdasarkan ID sumber, URL kanonis, atau nama dan penjual.
6. Produk diberi skor 0–100: fungsi 40, skill 20, deskripsi pekerjaan 10, kelengkapan 20, kualitas sumber 10.
7. Kategori digilir sesuai kebutuhan. Di dalam kategori, produk yang memenuhi tingkat kompatibilitas yang sama mengutamakan Tokopedia.
8. UI menampilkan status per sumber (berhasil/gagal/ditolak/waktu habis/belum dikonfigurasi), jumlah, waktu, pesan, tombol coba ulang.

## Akses Tokopedia diperiksa pada 23 Desember 2026

- `robots.txt` merespons HTTP 200 dan melarang penelusuran otomatis pada URL pencarian dan GraphQL.
  `/terms` melewati batas waktu saat diperiksa. [Tokopedia robots.txt](https://www.tokopedia.com/robots.txt)
- Partner Center merespons HTTP 200. API katalog resminya ditujukan untuk katalog toko yang
  diotorisasi penjual. Ketentuan penjual membatasi penggunaan standar API ke pengelolaan internal
  dan mensyaratkan persetujuan tertulis untuk penggunaan di luar cakupan. API afiliasi mencari produk
  kolaborasi TikTok Shop dan pemetaan ID Tokopedia memerlukan otorisasi tersendiri.
  [Product API](https://partner.tiktokshop.com/docv2/page/solution-guidance-product-api)
  [Ketentuan penjual](https://seller-id.tiktok.com/university/article/agreement?identity=1&knowledge_id=10001020)
  [Pencarian afiliasi](https://partner.tiktokshop.com/docv2/page/search-open-collaboration-products-202405)
  [Pemetaan ID](https://partner.tiktokshop.com/docv2/page/get-tokopedia-and-tiktok-shop-product-id-mappings-202607)
- Alternatif untuk VoiceJob AI adalah feed dari Tokopedia atau mitra yang memiliki izin tertulis
  untuk menyediakan data katalog bagi pencarian dan penayangan rekomendasi. Belum ada endpoint atau
  token feed yang tersedia di instalasi ini. Tes `router mikrotik` berstatus
  `not_configured` dengan 0 permintaan pencarian dan 0 produk Tokopedia.
- Plaza IT mengembalikan 10 produk untuk `laptop lenovo` melalui halaman kategori setelah pemeriksaan
  robots.txt. Verifikasi melalui layanan rekomendasi menampilkan 2 produk dalam 4,342 detik.
  [Plaza IT robots.txt](https://www.plazait.co.id/robots.txt)

## Kontrak feed Tokopedia

Set `VOICEJOB_TOKOPEDIA_FEED_URL` ke endpoint HTTPS feed yang mendapat izin tersebut dan simpan
`VOICEJOB_TOKOPEDIA_FEED_TOKEN` di `.env`. Kontrak di bawah ini adalah antarmuka VoiceJob untuk feed
mitra. Integrator mitra memetakan format sumber dan memastikan izin mencakup data yang dikirim.

- Kirim `POST` dengan `Authorization: Bearer <token>` dan JSON berisi `keyword` serta `limit`.
  Untuk halaman berikutnya, kirim nilai `next_cursor` sebelumnya sebagai `cursor`. Jumlah halaman
  maksimal diatur lewat `products.live.providers.tokopedia.max_pages` dan default-nya dua.
- Balasan JSON memuat array `products` dan `next_cursor` opsional. Daftar kosong yang valid berstatus
  `empty`. Tiap produk memerlukan `product_id`, `product_name`, dan URL asli produk Tokopedia
  dalam `product_url`. Sertakan `category`, `subcategory`, `brand`, `price`, `price_max`,
  `currency`, `seller_name`, `scraped_at`, `image_url`, `description`, dan `specifications`
  bila tersedia dari feed. Detail produk diambil dari atribut yang diberikan feed.
- VoiceJob mempertahankan ID, URL, penjual, dan subkategori sumber, menetapkan marketplace
  `Tokopedia`, dan memakai taksonomi VoiceJob untuk kategori. Kata kunci permintaan disimpan sebagai
  `keyword_used`. Waktu pengambilan digunakan bila feed tidak mengirim `scraped_at`.
- HTTP 401/403 mengakhiri pengambilan Tokopedia dalam pencarian tersebut. HTTP 429 juga menghentikan
  pengambilan dan menunda permintaan berikut sesuai `Retry-After`, atau 60 detik jika header tidak tersedia.
  Respons yang sudah diperoleh dari halaman sebelumnya dapat tetap menghasilkan rekomendasi.
- Jalankan pencarian live dari **Katalog Produk** setelah konfigurasi. Status terkonfigurasi hanya
  menunjukkan bahwa endpoint dan token tersedia. Provider tampil sebagai berhasil mengambil produk
  setelah respons memuat produk nyata yang dapat dinormalisasi.

## Provider tambahan

| Sumber | Jenis akses | robots.txt / ketentuan | Data yang tersedia | Status di aplikasi |
|---|---|---|---|---|
| **Plaza IT** (plazait.co.id) | HTML halaman kategori dengan filter kata kunci lokal. Detail produk opsional memakai JSON-LD. | Halaman kategori dan produk sesuai robots.txt, jeda minimal 2 detik, atribusi dan tautan asli. | nama, harga, URL, gambar, stok, kategori toko, deskripsi dan spesifikasi bila tersedia | **Sekunder**, diaktifkan lewat konfigurasi default. |
| **Google Shopping via SerpAPI** | API JSON resmi pihak ketiga (`engine=google_shopping`, `gl=id`, `hl=id`) | Ketentuan SerpAPI; kuota per akun (paket gratis tersedia) | judul, harga, merchant, tautan, gambar, rating | Konfigurasi melalui `VOICEJOB_SERPAPI_KEY`. |
| **Google Shopping via Serper.dev** | API JSON (`POST /shopping`) | Ketentuan Serper; kredit gratis awal | judul, harga, merchant, tautan, gambar, rating | Konfigurasi melalui `VOICEJOB_SERPER_API_KEY`. |
| **eBay Browse API** | API resmi marketplace, OAuth client credentials | Ketentuan eBay Developer Program | judul, harga (USD untuk EBAY_US), tautan, gambar, kondisi, penjual, lokasi | Konfigurasi melalui `VOICEJOB_EBAY_CLIENT_ID` dan `VOICEJOB_EBAY_CLIENT_SECRET`. |
| Tokopedia, Shopee | Tautan pencarian manual di detail lowongan | Pengguna membuka tautan di browser | — | Tersedia sebagai tautan manual. |
| Bhinneka | HTML | `Disallow /search`, `Content-Signal: ai-train=no` | — | Tidak dipakai. |
| Pricebook, Jakmall | HTML client-side (produk dimuat JavaScript) | robots mengizinkan, tetapi data tidak tersedia tanpa browser | — | Tidak dipakai (butuh browser otomatis; di luar kebijakan proyek). |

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
      tokopedia: {enabled: true, max_pages: 2}
      plazait: {enabled: true, max_pages: 1, max_detail_pages: 0}
      serpapi_shopping: {enabled: true, country: id, language: id}
      serper_shopping: {enabled: true, country: id, language: id}
      ebay_browse: {enabled: true, marketplace: EBAY_US}
```

API key disimpan di `.env` (lihat `.env.example`), **tidak** di `settings.yaml` dan tidak di Git.

Provider tambahan memakai cache SQLite `data/cache/live_products_cache.db` dengan TTL 6 jam
dan maksimal 400 entri. Hasil feed Tokopedia hanya berada dalam memori sesi detail lowongan
dan kedaluwarsa sesuai TTL live. Impor snapshot Tech Scraper lama tersedia melalui
`python -m src.products --tech-scraper --source <snapshot.sqlite>`.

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
dan provider yang belum dikonfigurasi. Status `failed` menandai kegagalan sumber online. Bagian SQLite tetap
tersedia dan tombol **Coba ulang** mengambil hasil online lagi. Jika provider mengalami timeout, layanan beralih
ke provider berikutnya. Kegagalan cache SQLite ditangani dengan meneruskan pencarian online.

## Batasan

- Plaza IT adalah satu toko; cakupan merek/harga terbatas pada stoknya dan tidak selalu memuat spesifikasi pada daftar
  (ambil detail dengan `max_detail_pages > 0`, lebih lambat).
- Provider Google Shopping/eBay membutuhkan akun dan kuota; tanpa key statusnya "belum dikonfigurasi".
- Kata kunci dibuat dari aturan konfigurasi; lowongan tanpa sinyal perangkat kerja tidak menghasilkan rekomendasi.
- Tidak ada konversi mata uang (eBay menampilkan USD apa adanya).
