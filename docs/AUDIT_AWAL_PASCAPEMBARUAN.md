# Audit awal VoiceJob AI

Audit sumber sebelum perubahan, terhadap `main` pada commit `4988b39bf45ef750be44d468d8cd58bd411b4125`. `app/main.py` mendaftarkan sepuluh halaman Streamlit. `src/pipeline`, `src/perception`, `src/nlp`, dan `src/scraper` menangani alur pencarian lowongan. Skema SQLite, master jabatan, dan penyimpanan riwayat berada di `src/database`. `src/products` menangani impor, katalog, peringkat perangkat, dan provider. `pytest.ini` membatasi suite ke `tests/` di root. Salinan lama di `voicejob-ai-dynamic-product-discovery/` menduplikasi source dan suite. Python 3.11.9 tersedia dan `pip check` pada `.venv` lulus. Baseline pytest dimulai sebelum perubahan dan hasilnya dicatat dalam laporan akhir.

Paket ZIP berisi skrip pengubah dua file dan panduan penerapan. Blok tampilan SQLite di detail lowongan dan penanda CSS keduanya tidak ada. Paket tidak mencakup halaman Katalog Produk, fallback gambar di browser, dan impor kategori. Database produk dan lowongan tersedia di workspace. Kredensial provider berizin, akses pasar produksi, artefak mikrofon, dan data UAT pengguna tidak dipakai sebagai bukti audit awal.

| Tingkat | Lokasi | Temuan sumber |
|---|---|---|
| Critical, jika nilai aktif | `.env`, `.gitignore` | `.env` tercatat di indeks Git. Penyebaran sebelumnya dan validitas nilai memerlukan pemeriksaan pemilik. |
| High | `app/components/job_detail.py`, `app/pages/product_catalog.py` | Mode Live menghilangkan katalog lokal pada kedua titik masuk. |
| High | `src/products/live/service.py` | Cache SQLite dapat menggagalkan pengambilan provider. Timeout diulang per kata kunci sebelum provider berikutnya mendapat giliran. |
| High | `src/products/dataset_import.py`, `config/product_categories.yaml` | Validasi menolak label kategori luas yang belum terdaftar dalam kondisi tertentu. `Electronics` sudah memiliki alias ke `elektronik`, sehingga kasus ini perlu dibuktikan dengan file campuran dan skala 25.000 baris. |
| High | `app/pages/admin_data.py` | Admin dapat menunjuk path file di luar direktori impor. Pesan beberapa error menampilkan exception mentah. |
| Medium | `app/components/job_detail.py` | Validasi sintaks dan kedaluwarsa URL tidak menolong saat browser menerima respons gagal. |
| Medium | `src/products/service.py`, `app/pages/product_catalog.py` | Detail kegagalan SQLite bocor ke UI. Katalog hilang dan katalog kosong perlu dibedakan. |
| Medium | `scripts/make_archive.py` | Arsip pengumpulan menyertakan database dan mengikuti daftar pengecualian sempit. Perlu aturan berbeda untuk ZIP distribusi source. |
| Low | `app/components/job_detail.py`, `app/assets/style.css`, `README.md` | Judul grup rekomendasi kosong berulang. Fokus keyboard dan pemakaian ruang di layar sempit perlu diperiksa. README mencantumkan jumlah halaman yang tidak konsisten. |

Validasi SQL pada jalur baca utama menggunakan parameter SQLite. Harga, spesifikasi dan kesesuaian perangkat memiliki pengujian yang perlu dijalankan ulang. Data katalog lama perlu dibaca melalui salinan agar audit dapat memeriksa skema dan rekomendasi tanpa mengubah file sumber.
