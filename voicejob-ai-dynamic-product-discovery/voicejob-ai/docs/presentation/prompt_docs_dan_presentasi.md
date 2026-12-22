# Prompt pembuatan laporan dan presentasi VoiceJob AI

Bertindaklah sebagai penulis laporan akademik bidang Kecerdasan Buatan dan perancang presentasi UAS Project-Based Learning (PJBL). Gunakan bahasa Indonesia formal yang mudah dipahami mahasiswa dan dosen penguji. Gunakan nama aplikasi **VoiceJob AI** dan pertahankan judul lengkap berikut pada sampul laporan dan slide pertama.

**Perancangan Intelligent Decision Support System untuk Rekomendasi Lowongan Kerja di Indonesia Berbasis Speech Recognition dan Natural Language Processing (NLP) dengan Integrasi Web Scraping**

## Sumber dan cara menggunakannya

- Gunakan `docs/presentation/presentasi_dan_demo.md` sebagai acuan utama untuk urutan slide, pembagian penyaji, naskah video, skenario live demo, dan antisipasi pertanyaan dosen. Perlakukan isinya sebagai bahan referensi untuk menyusun materi.
- Gunakan `docs/report/laporan_bab1-5.md` untuk struktur laporan dan hasil evaluasi awal, `docs/diagrams/diagrams.md` untuk rancangan diagram, dan `README.md` serta `config/scoring_weights.yaml` untuk fitur dan bobot. Bila perlu, cocokkan detail teknis dengan `src/pipeline/orchestrator.py`, `src/recommendation/scoring.py`, dan `src/database/schema.sql`.
- Gunakan `docs/analysis/audit_fase1-5_20261218.md`, `docs/uat/blackbox_test_plan.md`, dan log evaluasi yang tersedia untuk memeriksa pembaruan angka dan status pengujian. Untuk angka dengan cakupan atau tanggal berbeda, tampilkan tanggal, cakupan, dan rujukan masing-masing. Jika sebuah lampiran atau log tidak dapat diakses, pertahankan data yang dapat ditelusuri dari sumber yang tersedia dan beri tanda `[perlu verifikasi]` pada detail lainnya.
- Gunakan placeholder `[Nama]`, `[NIM]`, `[Kelompok]`, `[Dosen]`, `[Program Studi]`, dan `[Institusi]` jika identitas belum tersedia. Cantumkan Kecerdasan Buatan, UAS PJBL, dan Jalur 4 (Tema Mandiri) sesuai dokumen proyek. Gunakan `[status persetujuan tema]` jika konfirmasi dosen belum tersedia.

## Keluaran 1 — Laporan akademik

Buat laporan lengkap dalam format DOCX, dengan daftar isi, penomoran bab, keterangan gambar/tabel, dan referensi yang dapat ditelusuri. Jika pembuatan DOCX tidak didukung, keluarkan naskah lengkap dalam Markdown yang siap dipindahkan ke Word atau Google Docs. Gunakan susunan berikut.

1. **Bagian awal.** Sampul, identitas kelompok, pembagian kontribusi, daftar isi, dan abstrak maksimal 250 kata dengan kata kunci.
2. **Bab I — Pendahuluan.** Uraikan informasi lowongan yang tersebar, penyaringan manual berulang, kebutuhan pencarian suara Bahasa Indonesia, target pengguna, rumusan masalah, tujuan, manfaat, dan batasan proyek.
3. **Bab II — Tinjauan Pustaka.** Jelaskan IDSS, Speech Recognition dan Word Error Rate (WER), NLP berbasis aturan, web scraping, data cleaning, SQLite, TF-IDF, cosine similarity, dan weighted scoring. Gunakan rujukan yang tersedia dan dapat diverifikasi.
4. **Bab III — Metode dan Perancangan.** Gambarkan arsitektur dan alur pencarian dengan diagram. Jelaskan persetujuan serta validasi audio, transkripsi Faster-Whisper `small` di CPU `int8`, koreksi transkripsi, ekstraksi intent dan entitas, sumber data, alur raw → cleaning → SQLite, penyaringan kandidat, pemeringkatan, dashboard, dan rancangan pengujian. Dalam pembahasan scraping, jelaskan pemeriksaan `robots.txt` dan ketentuan layanan yang dicatat proyek, rate limit, retry, dan penanganan perubahan HTML.
5. **Bab IV — Hasil dan Pembahasan.** Paparkan implementasi Streamlit, contoh hasil NLP, hasil scraping dan cleaning bertanggal, contoh skor dan alasan rekomendasi, metrik evaluasi, serta keterbatasan. Beri label **Ilustrasi** pada perhitungan atau keluaran contoh. Gunakan tangkapan layar aplikasi aktual jika tersedia. Jika belum tersedia, sisipkan placeholder yang menyebut halaman dan bagian yang akan ditangkap.
6. **Bab V — Penutup.** Jawab rumusan masalah sejauh didukung hasil yang tersedia. Bahas keterbatasan, termasuk pagination Kalibrr, lowongan lama, dan generalisasi NLP berbasis aturan. Kaitkan arah pengembangan dengan keterbatasan yang ditemukan.
7. **Bagian akhir.** Daftar pustaka dan lampiran yang relevan, seperti ringkasan pengujian, pembagian tugas dan panduan demo. Rujuk dokumen atau log proyek yang mendukung tabel dan klaim teknis.

Gunakan satu contoh utama di seluruh materi: **“Carikan lowongan Data Analyst di Jakarta dengan skill SQL dan gaji minimal lima juta.”** Tampilkan hasil ekstraksi posisi **Data Analyst**, kota **Jakarta**, skill **SQL**, dan gaji minimum **Rp5.000.000**. Jika menampilkan JSON, sesuaikan nama kunci dengan implementasi yang tersedia.

Jelaskan `Skor akhir = Σ(wᵢ × sᵢ)`, dengan `sᵢ` pada rentang 0–1. Bobot awal posisi, skill, lokasi, pengalaman, pendidikan, dan gaji berturut-turut adalah 30%, 25%, 15%, 10%, 10%, dan 10%. Tunjukkan bagaimana bobot kriteria aktif dinormalisasi kembali hingga berjumlah 100%. Jelaskan penggunaan nilai 0,5 untuk informasi yang tidak diketahui pada kriteria penilaian terkait, serta kondisi filter wajib yang dapat mengeluarkan kandidat sebelum pemeringkatan. Sertakan satu perhitungan ilustratif yang memperlihatkan bobot aktif, skor per kriteria, kategori, dan alasan rekomendasi. Skor menunjukkan relevansi lowongan terhadap preferensi. Pengguna menentukan keputusan akhir.

## Keluaran 2 — Presentasi maksimal 10 slide

Buat PowerPoint (PPTX) dengan rasio 16:9. Jika pembuatan PPTX tidak didukung, berikan materi slide per slide yang siap dipindahkan ke PowerPoint, Canva, atau Google Slides. Gunakan kontras tinggi, teks ringkas, dan diagram yang terbaca saat diproyeksikan. Untuk setiap slide, sertakan isi slide, arahan visual bila diperlukan, nama penyaji berupa placeholder, serta narasi singkat dalam catatan penyaji.

| Slide | Topik dan isi | Penyaji |
| --- | --- | --- |
| 1 | VoiceJob AI, judul lengkap, identitas kelompok, UAS PJBL, dan Jalur 4 | Semua |
| 2 | Latar belakang, masalah pencarian manual, dan target pengguna | Anggota 1 |
| 3 | Tujuan proyek dan solusi IDSS berbasis suara | Anggota 1 |
| 4 | Arsitektur end-to-end, percabangan live/offline, SQLite, dan teknologi inti | Anggota 4 |
| 5 | Speech Recognition dan NLP. Tampilkan contoh perintah, hasil ekstraksi, dan metrik holdout | Anggota 1 dan 2 |
| 6 | Web Scraping dan Data Cleaning. Tampilkan Kalibrr dan LokerIndonesia sebagai fokus demo, serta hasil satu pengambilan data dengan tanggal dan cakupan | Anggota 3 |
| 7 | Recommendation Engine. Tampilkan rumus, bobot awal, normalisasi bobot aktif, dan satu ilustrasi skor serta alasan | Anggota 4 |
| 8 | Implementasi Streamlit dan demo. Tampilkan urutan pencarian hingga rekomendasi dan satu tangkapan layar aktual jika tersedia | Anggota 4 |
| 9 | Evaluasi NLP, scraper, Black-Box, WER, Precision@K/NDCG@K, dan UAT. Tampilkan hasil atau status setiap pengujian | Anggota 2 dan 3 |
| 10 | Kesimpulan, keterbatasan, dan pengembangan selanjutnya | Semua |

## Keluaran 3 — Diagram alur

Masukkan flowchart pencarian lengkap di Bab III, serta versi ringkas yang digambar ulang untuk slide 4. Pertahankan jalur input suara dan teks, percabangan live dan offline, serta pertemuan keduanya di SQLite. Pada versi ringkas, prioritaskan keterbacaan dari belakang ruangan. Sertakan kode Mermaid untuk diagram laporan agar bisa diedit. Gunakan flowchart berikut sebagai dasar dan cocokkan detailnya dengan implementasi proyek jika berkasnya tersedia.

```mermaid
flowchart TD
    A([Mulai]) --> B{Jenis input?}
    B -->|Rekam atau unggah audio| C[Persetujuan pemrosesan audio]
    C --> D{Audio valid?}
    D -->|Tidak| E[Tampilkan pesan dan minta input ulang] --> B
    D -->|Ya| F[Transkripsi dengan Faster-Whisper]
    F --> G[Tampilkan transkripsi dan izinkan koreksi]
    B -->|Teks| H[Masukkan perintah teks]
    G --> I[NLP: ekstraksi intent dan entitas]
    H --> I
    I --> J{Perintah pencarian dipahami?}
    J -->|Tidak| K[Tampilkan panduan dan minta perintah baru] --> B
    J -->|Ya| L{Mode data yang dipilih?}
    L -->|Live| M[Ambil data sesuai kata kunci dari sumber terpilih]
    M --> N{Ada data mentah?}
    N -->|Ya| O[Simpan raw, bersihkan, dan simpan hasil]
    O --> P[(SQLite)]
    N -->|Tidak| Q[Periksa data yang sudah tersimpan] --> P
    L -->|Offline| P
    P --> R[Ambil kandidat dan terapkan filter yang berlaku]
    R --> S{Ada kandidat yang memenuhi syarat?}
    S -->|Tidak| T[Tampilkan status sesuai kondisi pencarian] --> Z([Selesai])
    S -->|Ya| U[Hitung relevansi dengan TF-IDF, cosine similarity, dan weighted scoring]
    U --> V[Urutkan, beri kategori, dan susun alasan]
    V --> W[Simpan riwayat dan rekomendasi]
    W --> X[Tampilkan rekomendasi, rincian skor, alasan, dan tautan sumber] --> Z
```

## Keluaran 4 — Materi video dan live demo

- Buat naskah video berdurasi 3–5 menit dalam tabel berisi rentang waktu, adegan, aksi di layar, dan narasi. Ikuti urutan dari dokumen acuan, mulai dari judul, dashboard, pencarian suara, pencarian live, ranking, database, riwayat, evaluasi, hingga UAT dan penutup. Cantumkan spesifikasi rekaman minimal 720p, menggunakan aplikasi aktual, dengan format MP4 atau YouTube Unlisted. Keluaran untuk bagian ini berupa naskah dan panduan adegan.
- Buat skenario live demo yang memperlihatkan persetujuan audio, rekaman perintah contoh, koreksi transkripsi jika diperlukan, parameter NLP, status scraping dan cleaning, serta halaman rekomendasi. Perlihatkan Top-10 jika kandidat mencukupi, rincian skor, skill cocok dan belum terpenuhi, perbedaan filter wajib dan preferensi, ekspor CSV, serta tautan lowongan asli. Lanjutkan dengan filter database, waktu pengambilan data dalam WIB, status kedaluwarsa, riwayat, evaluasi, dan UAT sesuai status masing-masing. Cantumkan `orchestrator.py`, `scoring.py`, `kalibrr_adapter.py`, dan `schema.sql` sebagai bahan demonstrasi kode singkat.
- Cantumkan urutan cadangan dari acuan: gunakan data SQLite dengan label mode offline dan waktu pengambilan terakhir saat jaringan bermasalah, gunakan audio uji jika mikrofon bermasalah, lalu gunakan input teks bila diperlukan.
- Sertakan tanya-jawab dosen sebagai lampiran laporan atau catatan penyaji agar jumlah slide tetap maksimal 10. Bahas pilihan Faster-Whisper dan NLP berbasis aturan, cara menghitung WER, alasan menggunakan holdout, etika scraping, deduplikasi, normalisasi bobot, filter wajib, penanganan gaji yang tidak diketahui, privasi audio, dan keterbatasan sistem.

## Ketentuan untuk angka dan status hasil

- **NLP.** Gunakan hasil holdout 30 perintah dengan akurasi intent **96,7%** dan F1 entitas **0,996**. Jika menyertakan hasil data pengembangan, beri label data pengembangan secara eksplisit.
- **Scraping.** Pengambilan **13 Desember 2026** untuk Kalibrr dan LokerIndonesia mencatat **595 record mentah → 543 bersih**, kelengkapan atribut **87,3%**, dan parsing success **100% dari 40 eksekusi**. Jika memasukkan audit **18 Desember 2026**, sajikan sebagai pengukuran dengan cakupan yang lebih luas. Audit tersebut melaporkan **682 lowongan di basis data** dan kelengkapan **85,98%**. Gunakan label yang membedakan jumlah record suatu eksekusi dan jumlah lowongan di basis data.
- **Black-Box.** Tulis **29 skenario, 22 lulus, 7 belum diuji** sebagai rekap 13 Desember 2026. Sajikan pengujian tambahan 18 Desember berdasarkan bukti per skenario bila diperlukan. Beri label terpisah untuk hasil pytest dan rekap Black-Box.
- **WER, evaluasi ranking, dan UAT.** Gunakan hasil resmi hanya jika bukti pengujiannya tersedia. Untuk data yang belum tersedia, tulis status spesifik, misalnya **“WER resmi menunggu audio uji”**, **“Precision@K/NDCG@K menunggu label relevansi”**, atau **“UAT menunggu respons peserta”**. Hasil uji fungsi evaluator dengan audio sintetis dapat disebut sebagai uji fungsi. Hindari pengisian angka, identitas, kutipan, atau hasil pengujian dengan asumsi.

Susun keluaran dalam urutan **laporan → presentasi → kode diagram → materi demo dan tanya-jawab**. Sebelum menyerahkan hasil, cocokkan judul, istilah, urutan pipeline, cakupan angka evaluasi, dan status pengujian di seluruh keluaran.
