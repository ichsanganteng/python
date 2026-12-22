# Presentasi, Video Demo, Live Demo, dan Antisipasi Pertanyaan — VoiceJob AI

## A. Outline slide (maksimal 10 slide)

| # | Judul slide | Isi utama | Penyaji |
|---|---|---|---|
| 1 | VoiceJob AI | Judul lengkap, Jalur 4, nama & NIM anggota, mata kuliah, dosen | Semua |
| 2 | Latar belakang & permasalahan | Informasi lowongan tersebar; filter manual berulang; kebutuhan antarmuka suara Bahasa Indonesia; target pengguna | Anggota 1 |
| 3 | Tujuan & solusi | IDSS suara → NLP → scraping → ranking transparan; dukungan keputusan, bukan keputusan | Anggota 1 |
| 4 | Arsitektur end-to-end pipeline | Diagram arsitektur (docs/diagrams), 9 tabel SQLite, tech stack (Python 3.11, Faster-Whisper, scikit-learn, Streamlit) | Anggota 4 |
| 5 | Speech Recognition & NLP | Faster-Whisper small CPU int8 + initial_prompt; validasi audio; 15 parameter; kamus lokasi Indonesia & gaji Rupiah; hasil: holdout intent 96,7%, F1 entitas 0,996; WER `[isi]` | Anggota 1 & 2 |
| 6 | Web Scraping & Data Cleaning | Verifikasi robots.txt/ToS (tabel sumber); adapter Kalibrr & LokerIndonesia; rate limit/retry/deteksi struktur; 595 → 543 bersih; kelengkapan 87,3% | Anggota 3 |
| 7 | Intelligent Decision Support System | Rumus Final Score, bobot 30/25/15/10/10/10 ternormalisasi, unknown = 0,5, kategori relevansi, contoh rincian skor & alasan | Anggota 4 |
| 8 | Implementasi antarmuka & demo | 8 halaman Streamlit, mode live/offline berlabel, alur demo | Anggota 4 |
| 9 | Evaluasi: AI, Black-Box, UAT | Tabel metrik aktual (NLP, scraper, WER `[isi]`, P@K `[isi]`), 29 skenario Black-Box (22 Pass/7 belum), UAT `[isi]` | Anggota 2 & 3 |
| 10 | Kesimpulan & pengembangan selanjutnya | Jawaban rumusan masalah, keterbatasan (pagination Kalibrr, lowongan lama), saran | Semua |

## B. Naskah video demo (3–5 menit, ≥720p, MP4/YouTube Unlisted)

| Waktu | Adegan | Narasi (Bahasa Indonesia) |
|---|---|---|
| 0:00–0:25 | Slide judul + wajah tim (opsional) | "VoiceJob AI adalah Intelligent Decision Support System yang membantu pencari kerja di Indonesia menemukan lowongan lewat perintah suara. Pipeline-nya: Speech Recognition, NLP, Web Scraping, Data Cleaning, SQLite, Recommendation Engine, dan Dashboard." |
| 0:25–0:50 | Dashboard | "Dashboard menampilkan data aktual: total lowongan, sumber, perusahaan, distribusi provinsi, kategori, jenis, dan kisaran gaji. Waktu pembaruan terakhir ditampilkan dalam WIB." |
| 0:50–1:40 | Pencarian Suara: centang persetujuan, rekam "Carikan lowongan Data Analyst di Jakarta dengan skill SQL dan gaji minimal lima juta" | "Setelah persetujuan pemrosesan audio, kami rekam perintah. Faster-Whisper mentranskripsi di CPU dalam beberapa detik. Hasil transkripsi dapat dikoreksi. NLP mengekstraksi posisi Data Analyst, kota Jakarta, skill SQL, gaji minimal Rp5.000.000." |
| 1:40–2:30 | Klik Cari lowongan (mode live) | "Kata kunci dikirim ke adapter Kalibrr dan LokerIndonesia dengan rate limit dan retry. Progress menunjukkan scraping, penyimpanan raw, cleaning, dan SQLite. Tabel status memperlihatkan halaman berhasil, jumlah record, dan waktu respons." |
| 2:30–3:30 | Rekomendasi | "Lowongan diperingkat dengan TF-IDF, cosine similarity, dan weighted scoring. Setiap kartu menampilkan skor, kategori, skill cocok dan belum terpenuhi, informasi yang belum diketahui, alasan, dan tautan ke sumber asli. Rincian skor per kriteria menunjukkan bobot aktif." |
| 3:30–4:00 | Database, Riwayat, Evaluasi | "Database lowongan dapat difilter per provinsi, kota, kategori, gaji, dan diekspor ke CSV. Riwayat pencarian tersimpan. Halaman Evaluasi menjalankan metrik: intent accuracy, F1 entitas, WER, parsing success rate." |
| 4:00–4:30 | UAT + penutup | "Halaman UAT merekam kuesioner Likert responden anonim dan menghitung persentase kelayakan. VoiceJob AI memberikan dukungan keputusan yang transparan; keputusan akhir tetap pada pengguna." |

Rekam dengan OBS/Xbox Game Bar pada resolusi 1280×720 atau lebih; tampilkan aplikasi aktual, bukan mockup.

## C. Skenario live demo UAS (urutan)

1. Tunjukkan Dashboard (data aktual, label mode data).
2. Pencarian Suara: persetujuan → rekam perintah → transkripsi → koreksi (jika perlu) → JSON NLP.
3. Mode live: jalankan scraping dua sumber (tunjukkan status/scraping log) → cleaning → SQLite.
4. Rekomendasi: Top-10, rincian skor, skill cocok/belum, alasan, filter wajib vs preferensi, export CSV, buka tautan asli.
5. Database Lowongan: filter provinsi/kategori, tunjukkan kolom `scraped_at` WIB dan flag kedaluwarsa.
6. Riwayat: tunjukkan pencarian yang baru disimpan dan rekomendasinya.
7. Evaluasi: tampilkan metrik aktual; UAT: rekap responden.
8. Tunjukkan kode singkat: `orchestrator.py` (alur), `scoring.py` (rumus), `kalibrr_adapter.py` (parser), `schema.sql`.

**Rencana cadangan (offline):** sebelum sidang jalankan `scripts/run_scraper.py` dengan koneksi; saat demo pilih "Dataset offline (SQLite)" — label "MODE OFFLINE · data terakhir diambil …" tampil jujur. Siapkan juga satu file audio uji di `data/test_audio` bila mikrofon ruang kelas bermasalah, dan tab Input teks sebagai cadangan terakhir. Model Whisper sudah terunduh di `models/`.

## D. Pertanyaan potensial dosen dan penjelasan teknis

| Pertanyaan | Penjelasan singkat (setiap anggota harus bisa menjawab) |
|---|---|
| Mengapa Faster-Whisper, bukan Google Speech API? | Berjalan lokal di CPU tanpa kredensial dan kuota, mendukung bahasa Indonesia, dapat dievaluasi WER secara reproducible; CTranslate2 int8 membuatnya cukup cepat. |
| Bagaimana istilah teknis Inggris dikenali? | `initial_prompt` berisi istilah domain; NLP melindungi token C++, C#, .NET, CI/CD, Node.js dari normalisasi; evaluasi kondisi `english_terms`. |
| Apa itu WER dan bagaimana dihitung? | (S + D + I) / N kata referensi, dihitung JiWER dengan normalisasi huruf kecil dan tanda baca; referensi diverifikasi manual. |
| Mengapa NLP rule-based, bukan model ML? | Dataset perintah kecil, kebutuhan transparan dan dapat dikoreksi anggota; hasil holdout F1 0,996. Kelemahan: generalisasi terbatas; saran: model ML bila data bertambah. |
| Apa beda dataset pengembangan dan holdout? | Pengembangan dipakai menyusun aturan (hasil 100% tidak mewakili generalisasi); holdout tidak dipakai saat tuning sehingga mencerminkan kinerja sebenarnya (intent 96,7%). |
| Bagaimana memastikan scraping legal/etis? | robots.txt diverifikasi per jalur, ToS dibaca, tidak ada bypass CAPTCHA/login, rate limit 2 s, retry terbatas, User-Agent akademik, hanya atribut publik; sumber yang melarang (JobStreet, Glints, Karir.com) tidak dipakai. |
| Mengapa tidak ada pagination Kalibrr? | Halaman berikutnya dimuat klien lewat API yang dilarang robots; diuji 8 varian URL dan semuanya mengembalikan offset 0. Volume didapat dari banyak kata kunci. |
| Bagaimana deteksi perubahan struktur HTML? | Parser melempar `StructureChangedError` bila elemen kunci (`__NEXT_DATA__`, JSON-LD JobPosting, `h3.job-card-title`) hilang; log `structure_warning`; fixture HTML nyata di tests. |
| Bagaimana deduplikasi lintas sumber? | Unique `job_url` + fingerprint SHA-1 dari judul+perusahaan+kota ternormalisasi. |
| Jelaskan rumus skor dan normalisasi bobot. | Final = Σ wᵢ·sᵢ, sᵢ ∈ [0,1]; bobot awal 30/25/15/10/10/10%; hanya kriteria yang disebut pengguna aktif dan bobotnya dinormalisasi agar total 1. |
| Mengapa data tidak diketahui diberi 0,5? | Agar tidak memberi skor penuh tanpa bukti tetapi juga tidak menghukum lowongan yang hanya tidak mencantumkan gaji; nilai terkonfigurasi dan ditampilkan sebagai "belum diketahui" dengan indikator kelengkapan. |
| Apa beda filter wajib dan preferensi? | Filter wajib mengeliminasi kandidat (lokasi/gaji/jenis/mode) sebelum ranking; preferensi hanya memengaruhi skor. Filter kelayakan Indonesia dan kedaluwarsa selalu diterapkan lebih dulu. |
| Bagaimana TF-IDF dipakai? | Dokumen lowongan = judul (bobot ×3) + skill + kualifikasi + deskripsi; query = posisi + skill + kata kunci; cosine similarity scikit-learn; dibandingkan baseline TF-IDF murni lewat `baseline_rank`. |
| Bagaimana Precision@K dihitung? | Dari label relevansi manual (0/1/2) per query; P@K = relevan di top-K / K; NDCG memakai gain bertingkat. Status saat ini: menunggu pelabelan. |
| Apakah skor = peluang diterima? | Tidak; skor relevansi terhadap preferensi, bukan probabilitas diterima. Sistem hanya mendukung keputusan. |
| Bagaimana privasi audio? | Audio diproses di memori/berkas sementara lalu dihapus; hanya teks disimpan; checkbox persetujuan; tidak ada data pribadi pencari kerja. |
| Mengapa SQLite? | Ringan, tanpa server, cukup untuk purwarupa; skema 9 tabel dengan FK/unique/index; query terparameterisasi. |
| Bagaimana session state mencegah proses ulang? | Hasil pipeline disimpan di `st.session_state["pipeline_result"]`; model dan repository di `st.cache_resource`; halaman lain membaca hasil tanpa scraping ulang. |
| Edge case apa yang gagal? | Contoh: "Apa saja fitur aplikasi ini?" terdeteksi `unknown` (kamus help belum mencakup); "dosen akuntansi" memunculkan skill Akuntansi; lowongan tanpa gaji dapat mengalahkan lowongan lengkap karena bobot lokasi; WER noise `[isi]`. |
| Bagaimana kontribusi tiap anggota dibuktikan? | Riwayat commit Git per anggota, lembar kontribusi, dan pembagian modul di README/proposal. |
