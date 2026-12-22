# LAPORAN PROYEK UAS PJBL — KECERDASAN BUATAN

**VoiceJob AI: Perancangan Intelligent Decision Support System untuk Rekomendasi Lowongan Kerja di Indonesia Berbasis Speech Recognition dan Natural Language Processing (NLP) dengan Integrasi Web Scraping**

Draf Bab 1–5 mengikuti Lampiran B PDF instruksi. Format akhir (A4, Times New Roman 12 pt, spasi 1,5, margin sesuai pedoman skripsi prodi) diterapkan saat konversi ke DOCX/PDF; **margin belum diklaim sesuai pedoman institusi karena pedoman lengkap belum diterima**. Gaya sitasi: IEEE. Bagian yang bergantung pada pengujian yang belum dilakukan ditandai `[PLACEHOLDER]` dan tidak boleh diisi dengan angka karangan.

---

## BAGIAN AWAL

**Halaman Judul** — Judul di atas; Kelompok [XX]; Anggota: [Nama – NIM] × [jumlah sesuai konfirmasi dosen]; Program Studi Teknik Informatika; [Nama Institusi]; [Tahun Akademik].

**Lembar Pembagian Tugas dan Pernyataan Kontribusi** — Tabel peran teknis (Speech Recognition & WER; NLP; Web Scraping & Data Cleaning; Recommendation Engine, Database, UI, UAT & laporan), persentase kontribusi, dan tanda tangan seluruh anggota `[PLACEHOLDER]`.

**Abstrak (≤250 kata)** — Pencari kerja di Indonesia menghadapi informasi lowongan yang tersebar dan proses penyaringan manual yang berulang. Proyek ini merancang VoiceJob AI, purwarupa Intelligent Decision Support System yang menerima perintah suara Bahasa Indonesia, mengekstraksi parameter pencarian dengan NLP berbasis aturan, mengambil lowongan dari portal publik Indonesia yang mengizinkan scraping (Kalibrr, LokerIndonesia), membersihkan dan menyimpannya ke SQLite, lalu memeringkat lowongan dengan TF-IDF, Cosine Similarity, dan Weighted Scoring. Pipeline diimplementasikan secara modular dengan Python 3.11 dan Streamlit. Pengujian NLP pada 75 perintah pengembangan dan 30 perintah holdout menghasilkan intent accuracy 100% dan 96,7% serta F1 entitas 1,000 dan 0,996. Scraper mencapai parsing success rate 100% pada 40 eksekusi dengan 543 lowongan bersih dari 595 record mentah (kelengkapan atribut rata-rata 87,3%). Word Error Rate Speech Recognition `[PLACEHOLDER: hasil WER 30 audio]`, Precision@K rekomendasi `[PLACEHOLDER]`, dan hasil UAT `[PLACEHOLDER: n responden, persentase kelayakan]` dilaporkan pada Bab 4. Hasil menunjukkan `[PLACEHOLDER: simpulan sesuai data]`.

Kata kunci: speech recognition, natural language processing, web scraping, sistem rekomendasi, decision support system, TF-IDF.

**Daftar Isi, Daftar Gambar, Daftar Tabel** — dibangkitkan otomatis di DOCX.

---

## BAB 1 PENDAHULUAN

### 1.1 Latar Belakang
Informasi lowongan kerja di Indonesia tersebar di banyak portal dengan format berbeda, sehingga pencari kerja harus mengulang pengetikan filter dan menilai relevansi secara manual. Mahasiswa tingkat akhir dan lulusan baru sering kesulitan menerjemahkan kebutuhan ("fresh graduate, S1, di Bandung, gaji sekitar lima juta") menjadi filter yang tepat. Antarmuka suara menurunkan hambatan interaksi, sedangkan NLP menjembatani ucapan bebas dengan parameter terstruktur. Web scraping yang etis memungkinkan akuisisi data aktual dari sumber publik, dan sistem rekomendasi yang transparan membantu pengguna memahami alasan sebuah lowongan direkomendasikan. Kombinasi Speech Recognition (modul persepsi AI) dan Web Scraping (modul akuisisi data) dipilih karena membentuk aliran data nyata: hasil transkripsi memicu pencarian dan pengambilan data secara otomatis, sesuai ketentuan integrasi pipeline pada instruksi UAS.

### 1.2 Rumusan Masalah
1. Bagaimana merancang pipeline end-to-end yang mengubah perintah suara Bahasa Indonesia menjadi parameter pencarian lowongan yang terstruktur?
2. Bagaimana mengakuisisi dan membersihkan data lowongan Indonesia dari sumber publik secara etis dan terukur?
3. Bagaimana memeringkat lowongan berdasarkan preferensi pengguna secara transparan dengan TF-IDF, Cosine Similarity, dan Weighted Scoring?
4. Seberapa baik kinerja tiap modul (WER, Precision/Recall/F1, Precision@K, parsing success rate) dan penerimaan pengguna (UAT)?

### 1.3 Batasan Masalah
Lowongan dibatasi pada lokasi Indonesia (perusahaan multinasional diperbolehkan bila posisi di Indonesia atau menerima pekerja remote dari Indonesia). Sumber scraping: Kalibrr Indonesia, LokerIndonesia.com, dan Dealls (robots.txt dan ToS diverifikasi 13 Desember 2026); JobStreet, Glints, Karir.com tidak dipakai karena dilarang robots.txt, Karir Jakarta tidak dipakai karena ToS melarang scraping. Speech Recognition memakai Faster-Whisper pada CPU (model `small` default). NLP berbasis aturan dan kamus; kategori pekerjaan mengikuti data sumber. Pengujian: ≥30 audio rekaman anggota, 75 + 30 perintah NLP, dataset relevansi berlabel manual, ≥20 skenario Black-Box, UAT 5–10 responden di luar kelompok. Skor relevansi adalah dukungan keputusan, bukan probabilitas diterima bekerja.

### 1.4 Tujuan Proyek
Membangun purwarupa VoiceJob AI yang terintegrasi, mengukur kinerja setiap modul dengan metrik standar, dan menguji penerimaan pengguna.

### 1.5 Manfaat Proyek
Praktis: mempercepat pencarian lowongan yang relevan bagi mahasiswa dan pencari kerja. Akademis: contoh penerapan pipeline persepsi AI → NLP → akuisisi data web → IDSS yang terukur dan dapat direproduksi.

---

## BAB 2 TINJAUAN PUSTAKA

### 2.1 Landasan Teori
Ringkas per konsep (kembangkan 1–2 paragraf dengan sitasi IEEE yang diverifikasi anggota):
- **Artificial Intelligence** dan **Intelligent Decision Support System**: sistem yang membantu pengambilan keputusan dengan pemodelan preferensi dan pemeringkatan alternatif; keputusan akhir tetap pada manusia.
- **Speech Recognition** dan **Whisper/Faster-Whisper**: model encoder-decoder Transformer yang dilatih weakly-supervised multibahasa [1]; Faster-Whisper adalah reimplementasi dengan CTranslate2 untuk inferensi CPU yang lebih cepat dan kuantisasi int8 [2].
- **Natural Language Processing**, **Intent Recognition**, **Entity Extraction**: normalisasi teks, tokenisasi, pencocokan kamus/regex untuk intent dan slot (posisi, lokasi, gaji) [3].
- **Web Scraping**: pengambilan data terstruktur dari HTML/JSON publik dengan Requests dan BeautifulSoup; etika robots.txt, rate limiting, dan ToS [4].
- **TF-IDF** dan **Cosine Similarity**: pembobotan term dan kesamaan sudut vektor dokumen untuk pencarian informasi [5].
- **Weighted Scoring** (Simple Additive Weighting): agregasi kriteria ternormalisasi dengan bobot preferensi untuk pemeringkatan alternatif [6].
- **Sistem rekomendasi** berbasis konten; **SQLite**; **Black-Box Testing**; **User Acceptance Testing** dengan skala Likert.

### 2.2 Penelitian / Sistem Terkait
`[PLACEHOLDER: minimal 3–5 referensi jurnal yang diverifikasi anggota (DOI/URL dicek), misalnya tentang job recommendation berbasis TF-IDF/content-based, voice assistant Bahasa Indonesia dengan Whisper, dan web scraping portal lowongan Indonesia. Jangan mengarang nama peneliti, judul, DOI, atau hasil.]`

Tabel perbandingan (isi setelah referensi diverifikasi):

| Penelitian | Input | Sumber data | Metode rekomendasi | Evaluasi | Perbedaan dengan VoiceJob AI |
|---|---|---|---|---|---|
| [1] … | | | | | |
| VoiceJob AI (proyek ini) | Suara Bahasa Indonesia + teks | Scraping Kalibrr & LokerIndonesia | TF-IDF + cosine + weighted scoring, bobot adaptif | WER, P/R/F1, P@K, UAT | Integrasi end-to-end suara → scraping → IDSS dengan penjelasan skor |

Daftar pustaka sementara (verifikasi sebelum dipakai): [1] A. Radford dkk., "Robust Speech Recognition via Large-Scale Weak Supervision," 2022/2023. [2] Dokumentasi faster-whisper dan CTranslate2 (GitHub). [3] D. Jurafsky dan J. H. Martin, *Speech and Language Processing*. [4] R. Mitchell, *Web Scraping with Python*. [5] C. D. Manning, P. Raghavan, H. Schütze, *Introduction to Information Retrieval*. [6] literatur SAW/MCDM. `[PLACEHOLDER: lengkapi edisi, penerbit, tahun, DOI]`.

---

## BAB 3 METODE PENELITIAN / PENGEMBANGAN SISTEM

### 3.1 Kerangka Kerja / Alur Pengembangan
Pengembangan mengikuti empat milestone PDF: (1) analisis requirement, validasi Jalur 4, verifikasi sumber, desain; (2) implementasi modul secara modular (database, speech, NLP, scraper, cleaner, recommendation); (3) integrasi orkestrator, dashboard, evaluasi metrik, Black-Box, UAT; (4) finalisasi dokumentasi dan demo. Pengujian otomatis (pytest, 93 kasus) dijalankan pada setiap perubahan.

### 3.2 Arsitektur dan Desain Sistem
Arsitektur (Gambar 3.1, `docs/diagrams/diagrams.md`): Input (mikrofon/unggah/teks) → `SpeechRecognizer` → `process_command` (NLP) → `VoiceJobPipeline` memilih mode live (adapter scraper → `clean_records` → `save_raw/save_cleaned` → `Repository.upsert_jobs`) atau offline (`Repository.fetch_jobs`) → `rank_jobs` → Streamlit. Database SQLite 9 tabel (ERD Gambar 3.6): `job_sources`, `jobs`, `speech_transcriptions`, `nlp_results`, `search_history`, `job_recommendations`, `scraping_logs`, `evaluation_results`, `uat_responses`. Antarmuka 8 halaman berbahasa Indonesia dengan format Rp, DD/MM/YYYY, WIB.

Desain NLP: normalisasi (istilah teknis terlindungi) → intent (skor sinyal kata kerja, kata benda pekerjaan, judul posisi) → entitas (kamus sinonim posisi/skill, referensi 38 provinsi dan kota/kabupaten, parser gaji Rupiah, pendidikan, pengalaman, jenis dan mode kerja) → JSON parameter dengan `missing_fields`.

Desain rekomendasi: skor posisi = maks(kecocokan judul eksak, overlap token judul × 0,9, 0,6·cosine judul + 0,4·cosine dokumen); skor skill = proporsi skill pengguna yang ditemukan; skor lokasi bertingkat (kota 1,0; Jabodetabek 0,85; provinsi 0,7; remote 1,0); skor pengalaman dan pendidikan ordinal; skor gaji rasio terhadap gaji minimum pengguna setelah konversi ke bulanan IDR. Final Score = Σ wᵢ·sᵢ dengan bobot awal 30/25/15/10/10/10% yang dinormalisasi ulang pada kriteria aktif; data tidak diketahui bernilai 0,5 dan ditandai.

### 3.3 Kebutuhan Data dan Definisi Metrik Model
Sumber dan kelayakan: Tabel 3.1 (`docs/analysis/source_feasibility.md`). Cleaning: dedup URL dan fingerprint (judul+perusahaan+kota), pembersihan HTML, normalisasi lokasi/jenis/mode/pendidikan/pengalaman/gaji, validasi URL, filter Indonesia, flag kedaluwarsa (>180 hari atau lewat batas lamaran). Rate limit 2 s, timeout 20 s, retry 3 dengan backoff 2ⁿ.

Metrik: WER = (S + D + I) / N × 100%; Accuracy, Precision = TP/(TP+FP), Recall = TP/(TP+FN), F1 = 2PR/(P+R) untuk intent (macro) dan entitas (micro); Precision@K, Recall@K, NDCG@K; parsing success rate, valid record rate, duplicate rate, data completeness, average response time.

### 3.4 Rancangan Pengujian Aplikasi dan UAT
Black-Box: 29 skenario (`docs/uat/blackbox_test_plan.md`) mencakup suara normal/kosong/rusak, mikrofon tidak tersedia, transkripsi Indonesia/istilah teknis, ekstraksi posisi/lokasi/skill/gaji, scraping berhasil/gagal/koneksi putus/HTML berubah, duplikat, tanpa gaji, database, ranking, filter, export CSV, offline. UAT: 5–10 responden luar kelompok, 5 tugas, kuesioner Likert 1–5 (10 aspek), ID anonim, Persentase Kelayakan = Total Skor Aktual / Total Skor Maksimal × 100% (`docs/uat/uat_instrument.md`).

---

## BAB 4 HASIL DAN PEMBAHASAN

### 4.1 Implementasi Sistem
Lingkungan: Windows 11 Pro, Python 3.11.9, CPU (tanpa GPU), Faster-Whisper 1.2.1, scikit-learn 1.9.1, Streamlit 1.68.0 (lengkap di `requirements.txt`). Modul inti: `src/perception`, `src/nlp`, `src/scraper`, `src/recommendation`, `src/pipeline`, `src/database`, `src/evaluation`; antarmuka `app/`. Tangkapan layar `[PLACEHOLDER: 8 halaman aplikasi yang berjalan]`.

### 4.2 Hasil Pengujian dan Evaluasi Model AI
**Speech Recognition (WER):** `[PLACEHOLDER — Belum diuji. Isi tabel per kondisi (normal, noise, cepat, lambat, istilah Inggris, pendek, panjang) dari halaman Evaluasi/run_evaluation.py setelah 30 audio direkam.]`

**NLP (eksekusi 13 Desember 2026):**

| Dataset | n | Intent Accuracy | Intent F1 (macro) | Entity Precision (micro) | Entity Recall (micro) | Entity F1 (micro) | Exact match perintah |
|---|---|---|---|---|---|---|---|
| Pengembangan (`nlp_test_commands.csv`) | 75 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| Holdout (`nlp_test_commands_holdout.csv`) | 30 | 0,967 | 0,667* | 0,992 | 1,000 | 0,996 | 0,933 |

*Macro-F1 holdout rendah karena satu kesalahan pada kelas langka (`help` diprediksi `unknown` untuk "Apa saja fitur aplikasi ini?"); kesalahan lain: skill "Akuntansi" terdeteksi pada "dosen akuntansi". Dataset pengembangan dipakai untuk menyusun aturan sehingga hasil 100% tidak mencerminkan generalisasi; dataset holdout tidak dipakai untuk tuning.

**Recommendation Engine:** `[PLACEHOLDER — Belum diuji. Isi Precision@5/10, Recall@K, NDCG@K untuk Weighted Scoring vs baseline TF-IDF setelah relevance_labels.csv dilabeli manual.]` Waktu ranking pada 225 kandidat aktif: 460–536 ms per query (eksekusi 13 Desember 2026).

**Web Scraping (eksekusi 13 Desember 2026, 20 kata kunci × 2 sumber):**

| Metrik | Nilai |
|---|---|
| Eksekusi / halaman diminta / berhasil | 40 / 40 / 40 |
| Parsing success rate | 100% |
| Record mentah (saat eksekusi) → valid → duplikat → tidak valid → bersih | 595 → 586 → 43 → 9 (lokasi luar Indonesia) → 543 |
| Valid record rate / duplicate rate (saat eksekusi) | 98,5% / 7,2% |
| Lowongan bersih aktif (tidak kedaluwarsa) | 225 (Kalibrr 223, LokerIndonesia 2); 318 lowongan LokerIndonesia ditandai kedaluwarsa |
| Kelengkapan atribut rata-rata | 87,3% (gaji 42,7%, mode kerja 42,5%, tanggal kedaluwarsa 41,1%; atribut lain ≥95,8%) |
| Rata-rata waktu respons | Kalibrr 490 ms, LokerIndonesia 296 ms |
| Tambahan Dealls (13 Des 2026, 20 kata kunci via sitemap) | 92 record mentah → 91 bersih (1 duplikat), 37 kedaluwarsa, 37 mencantumkan gaji; 7 kata kunci berbahasa Indonesia (perawat, driver, kasir, barista, hrd, operator produksi, ui ux designer) tanpa hasil karena slug Dealls berbahasa Inggris; total database menjadi 637 lowongan unik (282 aktif) |

Grafik distribusi provinsi/kategori `[PLACEHOLDER: ekspor dari Dashboard]`.

### 4.3 Hasil Pengujian Fungsional dan UAT
Black-Box: 22 skenario Pass (otomatis via pytest dan eksekusi scraper nyata), 7 Belum diuji (membutuhkan audio nyata dan interaksi browser) — Tabel 4.x dari `blackbox_test_plan.md`. UAT: `[PLACEHOLDER — Belum diuji: n responden, tabel skor, persentase kelayakan, grafik, tindak lanjut]`.

### 4.4 Pembahasan dan Analisis Edge Cases
- Bahasa campuran dan singkatan (Jaksel, Tangsel, Jogja, WFH/WFO) tertangani oleh kamus; kota di luar kamus tetap disimpan (tidak dibatasi kota besar).
- Gaji dalam kata dan angka, rentang, Rp, USD (tidak dikonversi), UMR (basis, bukan nominal) tertangani; periode tidak disebut diasumsikan bulanan dan ditandai.
- Lowongan tanpa gaji: skor netral 0,5 dan label "belum diketahui"; contoh nyata: query "accounting staff Jakarta S1 gaji minimal 5 juta" menempatkan dua lowongan tanpa gaji di peringkat 1–2 (92,3%) di atas lowongan dengan data lengkap di Cilegon (76,9%) karena bobot lokasi; perilaku ini transparan di rincian skor dan menjadi bahan evaluasi bobot.
- Lowongan kedaluwarsa: 318 dari 320 lowongan LokerIndonesia berumur >180 hari; opsi menyembunyikan default aktif.
- Duplikat lintas sumber ditangani fingerprint; duplikat lintas kata kunci (URL sama) 7,2% saat eksekusi.
- Lowongan luar negeri: 9 record ditolak cleaner (lokasi di luar Indonesia).
- Perubahan struktur HTML dan gangguan jaringan diuji dengan fixture dan simulasi (retry 3×, status partial/failed, fallback ke SQLite). Temuan nyata: pola URL pencarian Kalibrr yang salah pada iterasi pertama tidak memfilter kata kunci; diperbaiki setelah verifikasi `pageProps.filters.text`.
- Noise audio: `[PLACEHOLDER: analisis WER kondisi background_noise]`.

---

## BAB 5 PENUTUP

### 5.1 Kesimpulan
`[PLACEHOLDER: jawab rumusan masalah 1–4 berdasarkan data aktual Bab 4 setelah WER, Precision@K, dan UAT tersedia. Jangan menyimpulkan hasil yang belum diuji.]` Yang sudah dapat disimpulkan: pipeline end-to-end berjalan terintegrasi (93 pengujian otomatis lolos), NLP mencapai F1 entitas 0,996 pada holdout, dan scraper etis mencapai parsing success 100% dengan 543 lowongan bersih.

### 5.2 Saran
Pagination Kalibrr lewat API tidak diakses (robots); tambah sumber yang mengizinkan (Karirhub Kemnaker daftar terbaru, Loker.id) untuk volume; perluas kamus posisi/skill; evaluasi bobot dengan dataset relevansi lebih besar; uji model Whisper `medium` bila perangkat memadai; pertimbangkan model NLP berbasis pembelajaran bila dataset perintah bertambah.

---

## BAGIAN AKHIR
**Daftar Pustaka** (IEEE, verifikasi) `[PLACEHOLDER]`. **Lampiran:** tautan repositori GitHub `[PLACEHOLDER]`, tautan video demo `[PLACEHOLDER]`, bukti kuesioner UAT `[PLACEHOLDER]`, log kontribusi Git tiap anggota `[PLACEHOLDER]`, tabel Black-Box lengkap, laporan kualitas data (`data/cleaned/data_quality_report.json`), hasil evaluasi (`logs/evaluation_*.json`).
