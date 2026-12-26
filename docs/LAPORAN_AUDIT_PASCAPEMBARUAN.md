# Laporan audit VoiceJob AI pascapembaruan

26 Desember 2026 · Windows · Python 3.11.9 · SQLite 3.45.1 · Streamlit 1.68.0

**Siap untuk pengujian internal dengan data uji. Validasi provider yang membutuhkan kredensial, perekaman mikrofon aktual, dan penyelesaian temuan kredensial masih diperlukan sebelum publikasi.**

## Cakupan dan hasil

Workspace berada di cabang `main` pada basis `4988b39`, sesuai dengan paket manual. Paket berisi skrip pengubah `app/components/job_detail.py` dan `app/assets/style.css`. Audit awal memeriksa entry point, 10 halaman, konfigurasi, dependensi, SQLite, importer, pipeline lowongan, hardware, provider, dan suite. `.venv` cocok dengan 24 dari 24 versi terpin. `pip check` dan pemeriksaan sintaks 138 file Python lulus. Salinan proyek lama ditemukan di `voicejob-ai-dynamic-product-discovery/` dan berada di luar entry point maupun suite root.

| Area | Status | Temuan |
|---|---|---|
| Source Code Audit | PASS | Struktur dan entry point diverifikasi. Perbedaan ZIP dicatat. Panduan penerapan di dalam ZIP diperlakukan sebagai referensi. |
| Application Startup | PASS | Server Streamlit di localhost menjawab endpoint health dan Chrome membuka Dashboard. |
| Offline SQLite | PASS | Salinan database lama lolos `integrity_check`. Terbaca 725 lowongan, 25.017 produk, dan hingga 37 entri riwayat serta 121 entri evaluasi dalam kueri yang diuji. Skenario katalog kosong, hilang dan rusak diuji terpisah. |
| Live + SQLite | PASS | Jalur aplikasi lulus dengan provider simulasi. SQLite tetap tampil pada hasil kosong, cache rusak, provider tak terkonfigurasi dan kegagalan total. Timeout dan HTTP 403 meneruskan pencarian ke provider berikutnya. Layanan Live dengan Plaza IT aktual memberi tiga rekomendasi dan dua halaman listing yang diperiksa menjawab HTTP 200. |
| Recommendation | PASS | Tes profil, bukti persyaratan, tingkatan hardware, item tidak memenuhi persyaratan, dan tautan listing lulus. Profil Software Developer menunjukkan Minimum 16 GB RAM/512 GB SSD dan Standard 32 GB/1.024 GB untuk input Software Engineer. Salinan katalog lama memberi satu rekomendasi Network Engineer dan tidak memberi rekomendasi Software Engineer. Ikuti pemeriksaan listing aktual di panduan manual. |
| Product Image | PASS | Chrome menguji gambar valid, HTTP 403, isi gambar rusak, permintaan yang menggantung, URL invalid, dan tanda kedaluwarsa. Placeholder bekerja untuk lima kondisi gagal. |
| Import 25K | PASS | CSV dan XLSX masing-masing mengimpor 25.000 listing unik dengan `Electronics`. Pengulangan mempertahankan jumlah baris, mencatat riwayat, dan menghasilkan backup yang lolos `quick_check`. |
| UI/UX | PASS | Sepuluh halaman lolos navigasi Chrome pada 1.280 dan 390 piksel tanpa overflow horizontal dokumen. Pengujian juga mencakup autentikasi admin, hasil pencarian dan tindakan coba ulang melalui Streamlit AppTest. UAT pengguna tercatat terpisah. |
| Regression | PASS | 350 tes baseline lulus. Hasil akhir 358 tes lulus dari proyek yang diekstrak dari ZIP. Transkripsi Whisper `tiny` dari WAV sintetis juga berhasil. |
| Performance | PASS | Startup, 20 render halaman, kueri katalog, rekomendasi, CSV/XLSX hingga 25.000, RAM/CPU, dan provider lambat diukur. Status berarti pengukuran berhasil dan operasi memenuhi pemeriksaan fungsional. Belum ada SLA atau uji konkurensi produksi. |
| Security | FAIL | `.env` tercatat di Git dan setidaknya satu pengaturan sensitif terisi. Arsip rilis mengecualikan file dan nilai tersebut. Validitas dan penyebaran kredensial perlu diperiksa pemilik. |

## Bug dan perbaikan

| Tingkat | Lokasi | Penyebab dan tindakan |
|---|---|---|
| Critical jika kredensial aktif | `.env`, `.gitignore`, `.dockerignore` | `.env` sudah berada di indeks Git. Aturan ignore sekarang melindungi file env baru dan konteks Docker, dan ZIP menyertakan hanya template tanpa kredensial. Rotasi nilai yang aktif dan penanganan riwayat Git masih menjadi tanggung jawab pemilik. |
| High | `app/components/job_detail.py`, `app/pages/product_catalog.py` | Pemilihan Live sebelumnya menyembunyikan katalog lokal. Kedua halaman sekarang menampilkan SQLite sebelum provider, mempertahankan hasil dan status sumber, serta menampilkan listing yang sama sekali ketika juga tampak di bagian lokal. |
| High | `src/products/live/service.py`, `src/products/live/base.py` | Error cache dapat menghentikan seluruh pengambilan. Timeout per kata kunci menunda sumber berikutnya. Layanan kini meneruskan pencarian saat cache tidak dapat dibaca/ditulis dan melanjutkan ke provider berikutnya setelah timeout. Status sebagian bisa menunjukkan kegagalan sumber meskipun belum ada hasil yang lolos. |
| High | `app/pages/admin_data.py` | Path impor server dapat menunjuk di luar area impor. Path kini harus berada di `import_dir` setelah resolusi. Penanganan file invalid, encoding dan kegagalan database memberikan pesan yang dapat ditindaklanjuti. |
| High | `src/products/live/plazait.py`, `src/scraper/http_client.py` | Pengambilan detail server menerima URL hasil parsing dan mengikuti redirect secara bawaan. Plaza IT kini membatasi URL listing ke host serta jalur produk HTTPS yang sesuai, dan menonaktifkan redirect HTTP pada jalur tersebut. |
| Medium | `app/components/job_detail.py` | `st.image()` tidak memberi placeholder saat permintaan gagal di browser. Komponen gambar memberi fallback pada error atau setelah lima detik. URL yang rusak secara sintaks atau telah kedaluwarsa ditangani sebelum komponen dibuat. |
| Medium | `src/products/service.py`, `src/products/repository.py`, `app/pages/product_catalog.py` | Katalog hilang dan kosong tampil serupa. Tampilan awal juga menyembunyikan produk tanpa kategori saat kueri kosong. Pesan sekarang membedakan keadaan database dan halaman katalog menyertakan produk tanpa kategori pada filter **Semua kategori**. |
| Medium | `src/products/dataset_import.py` | Validasi menerima URL HTTP(S) ke halaman pencarian. Importer sekarang menerapkan aturan URL listing yang sama dengan rekomendasi. Alias `Electronics` sudah ada sebelum patch dan tetap aktif. Kategori lama serta aturan validasi kategori asing dipertahankan. |
| Low | `app/assets/style.css`, `app/main.py`, `app/components/job_detail.py`, `app/pages/product_catalog.py` | Judul grup kosong berulang, status Live kurang jelas, dan hasil pencarian Live hilang saat filter SQLite diubah. Grup kosong dilewati, fokus keyboard diperjelas, caption dapat membungkus URL panjang, dan halaman menyimpan hasil Live untuk kueri aktif. |

Pemeriksaan defensif mencakup parameter SQL pada baca/impor, resolusi direktori input, batas ekstensi dan ukuran unggahan, batas dekompresi XLSX, autentikasi admin, pemisahan kredensial, SSRF di Plaza IT, dan pesan error pada jalur baru. Pemeriksaan ini mencakup source dan perilaku normal dengan fixture uji. Temuan keamanan yang tersisa dicatat di bagian risiko. [OWASP Path Traversal Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Path_Traversal_Prevention_Cheat_Sheet.html) · [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) · [OWASP SSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).

## Impor dan waktu eksekusi

Dataset sintetik terisolasi menggunakan CSV UTF-8 dengan BOM dan XLSX. Keduanya memuat teks aksen dan kategori sumber `Electronics`. Dataset 100 baris mengandung satu duplikat, satu nama kosong, satu harga negatif, satu URL invalid dan satu URL pencarian. Keduanya menulis 95 baris. Dataset skala lain memakai rekaman valid. Preview dibatasi 50 baris untuk tampilan dan mencakup hitungan semua baris. Pengukuran meliputi baca, validasi, pemetaan, penyiapan pemutakhiran, staging, penulisan SQLite dan pelaporan sesuai fase. Waktu adalah detik dinding dan angka berasal dari satu eksekusi masing-masing. Suite dan/atau browser sempat berjalan bersamaan, jadi angka dapat mencakup kontensi host.

| Format | Baris | Tersimpan | Preview (s) | Commit awal (s) | Preview ulang (s) | Commit ulang (s) |
|---|---:|---:|---:|---:|---:|---:|
| CSV | 100 | 95 | 0,152 | 0,060 | 0,074 | 0,056 |
| CSV | 1.000 | 1.000 | 0,803 | 0,204 | 0,801 | 0,225 |
| CSV | 10.000 | 10.000 | 7,659 | 2,022 | 10,032 | 2,409 |
| CSV | 25.000 | 25.000 | 22,648 | 4,828 | 21,837 | 4,386 |
| XLSX | 100 | 95 | 0,118 | 0,060 | 0,098 | 0,071 |
| XLSX | 1.000 | 1.000 | 0,878 | 0,194 | 0,760 | 0,228 |
| XLSX | 10.000 | 10.000 | 9,224 | 1,452 | 9,146 | 1,639 |
| XLSX | 25.000 | 25.000 | 26,111 | 6,261 | 34,404 | 5,694 |

- Impor 25.000 pertama selesai dalam 27,476 detik untuk CSV dan 32,372 detik untuk XLSX, dijumlahkan dari preview dan commit. CPU proses masing-masing 23,687 dan 27,516 detik. Puncak working set pada proses benchmark kumulatif 193,2 MiB setelah CSV dan 195,2 MiB setelah XLSX.
- Median tujuh pencarian katalog di SQLite lama 167 ms. Median tujuh rekomendasi profil Software Engineer dengan katalog lama 529 ms, dengan hasil kosong yang sah. Uji Network Engineer menghasilkan satu kartu dari salinan database.
- Pada run browser dengan pengukuran proses, startup HTTP 4,634 detik. Dashboard dingin 5,690 detik pada lebar 1.280 piksel dan 2,861 detik pada sesi baru lebar 390 piksel. Rentang sembilan halaman berikutnya 0,893–2,025 detik di desktop dan 0,945–1,900 detik di mobile. Angka halaman dihitung hingga judul terlihat. Setelah kedua viewport, gabungan RSS proses Streamlit 188,9 MiB, puncak satu worker 179,6 MiB dan waktu CPU kumulatif 22,5 detik.
- Pada simulasi provider lambat, bagian SQLite terlihat pada 6,109 detik dan status akhir online muncul pada 8,017 detik, dihitung sejak navigasi selesai memuat dokumen dasar. Provider simulasi menunggu dua detik sebelum memunculkan timeout. Provider berikutnya mengembalikan hasil kosong dan UI menampilkan status sebagian.

## Pengujian ulang dan batasan

Baseline `python -m pytest -q -ra` menghasilkan 350 PASS dalam 87,89 detik. Suite fokus akhir menghasilkan 14 PASS dalam 16,52 detik. Proyek yang diekstrak dari ZIP diinisialisasi tanpa env dan database bawaan lalu menghasilkan **358 PASS, 0 FAIL** dalam 66,88 detik. Pemeriksaan ZIP memverifikasi isi seluruh entri dan tidak menemukan database atau nilai kredensial yang diperiksa. Jumlah kelompok pengujian terblokir dan belum dijalankan dicatat terpisah dari hitungan pytest.

Pemeriksaan tambahan mencakup delapan kombinasi format/ukuran impor, tiga keadaan SQLite, pembacaan salinan database lama, 20 render halaman, enam kondisi gambar dan satu skenario provider lambat. Uji Plaza IT awal gagal di proxy dalam 6,297 detik. Uji ulang mendapat tiga listing dari pencarian SSD eksternal dalam 4,104 detik dan semua URL lolos validasi aplikasi. Uji tambahan melalui layanan ranking mengembalikan tiga rekomendasi dalam 4,830 detik. Dua URL listing diperiksa dan menjawab HTTP 200. Kueri SQLite pada pengujian yang sama membaca 35 produk jaringan. Uji suara membaca WAV sintetis 5,1 detik dengan Whisper `tiny` di CPU dan mengembalikan teks dalam 12,44 detik. Uji ini mengukur keberhasilan jalur dekode, muat model, dan transkripsi lokal.

**BLOCKED (2 kelompok)**

1. Feed berizin Tokopedia dan provider berautentikasi. Kredensial uji yang diperlukan tidak tersedia untuk verifikasi produksi.
2. Perekaman mikrofon nyata dan pengujian dengan model default `small`. Uji otomatis menjalankan validasi audio dan uji tambahan menjalankan model `tiny` terhadap WAV sintetis. Lingkungan ini tidak memiliki perangkat mikrofon yang bisa dioperasikan untuk skenario pengguna.

**Belum dijalankan (3 kelompok)**

1. Uji perangkat fisik, Firefox/Safari, zoom, dan navigasi keyboard lengkap. Uji dua viewport Chromium selesai.
2. UAT responden manusia dan pengukuran WER pada rekaman nyata.
3. Pemindaian CVE terhadap dependensi dan uji konkurensi produksi.

## Risiko dan tindak lanjut

- Rotasi kredensial aktif yang pernah berada di `.env` Git. Hapus file itu dari pelacakan dan evaluasi cakupan riwayat bersama pemilik repositori. Nilai kredensial tidak dicetak dan tidak masuk ZIP.
- Verifikasi provider dari lingkungan deployment yang memiliki konektivitas dan izin nyata. Jika feed atau toko memerlukan redirect yang sah, minta URL kanonis dari penyedia. Periksa aturan akses provider sebelum mengaktifkan sumber.
- Aktifkan pembatasan percobaan autentikasi dan pengamanan sesi di depan Admin Data jika deployment dapat diakses publik. Tinjau egress server khususnya untuk URL feed yang ditentukan administrator. Browser pemakai menghubungi host gambar dan dapat menerapkan kebijakan jaringan sendiri.
- Katalog lama memuat 24.939 produk tanpa kategori. Filter **Semua kategori** menunjukkan listing tersebut, tetapi profil tertentu masih dapat kosong. Tambahkan listing relevan dengan spesifikasi terukur melalui preview impor. Data lama tidak diklasifikasi ulang.
- Validasi ukuran besar melalui UI di perangkat tim. Angka impor 25.000 berasal dari fungsi preview dan commit yang juga dipanggil oleh UI. Pengamatan keyboard dan tabel di perangkat fisik serta persetujuan UAT tetap diperlukan. [Panduan uji manual](UJI_MANUAL_PASCAPEMBARUAN.md).

## File yang berubah

| Kelompok | File |
|---|---|
| Antarmuka | `app/main.py`, `app/components/job_detail.py`, `app/pages/product_catalog.py`, `app/pages/admin_data.py`, `app/assets/style.css` |
| Katalog dan provider | `src/products/service.py`, `src/products/repository.py`, `src/products/dataset_import.py`, `src/products/live/base.py`, `src/products/live/service.py`, `src/products/live/plazait.py`, `src/scraper/http_client.py` |
| Konfigurasi | `.gitignore`, `.dockerignore`, `requirements-flexible.txt` |
| Tes | `tests/test_product_ui_modes.py`, `tests/test_live_products.py`, `tests/test_import_admin_ui.py`, `tests/test_job_hardware.py` |
| Dokumentasi | `README.md`, `docs/LIVE_PRODUCT_SOURCES.md`, `docs/AUDIT_AWAL_PASCAPEMBARUAN.md`, `docs/LAPORAN_AUDIT_PASCAPEMBARUAN.md`, `docs/UJI_MANUAL_PASCAPEMBARUAN.md` |

ZIP rilis berisi seluruh proyek aktif, termasuk template dan fixture. Data runtime dan arsip lama dikecualikan. `scripts/make_archive.py` tetap tersedia untuk tugas pengumpulan awal, yang memiliki cakupan berbeda dan dapat menyertakan database. Gunakan ZIP rilis ini untuk distribusi source. Tidak ada migrasi destruktif atau pengiriman ke GitHub selama audit.
