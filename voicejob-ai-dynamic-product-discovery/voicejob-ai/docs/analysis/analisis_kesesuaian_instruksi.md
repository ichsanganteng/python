# Analisis Kesesuaian Proyek VoiceJob AI dengan Instruksi Proyek UAS PJBL (v3)

Tanggal pemeriksaan: 15 Desember 2026 (diverifikasi ulang terhadap kondisi repositori aktual)
Acuan: `Instruksi_Proyek_UAS_PJBL_AI_Teknik_Informatika-v3.pdf`
Hasil pytest saat pemeriksaan: **106 passed** (unit, integrasi, smoke 8 halaman, adapter Kalibrr/LokerIndonesia/Dealls/Jooble)

## Kesimpulan

Bagian teknis aplikasi sudah memenuhi hampir semua spesifikasi. Yang belum lengkap adalah bukti pengujian dan berkas yang harus dikumpulkan dan **hanya bisa dikerjakan tim secara manual**: rekaman audio uji dan WER, pelabelan relevansi, UAT dengan responden nyata, pengisian placeholder laporan, Git, video demo, serta slide presentasi. Sejak pemeriksaan sebelumnya, beberapa hal sudah dibereskan dari dalam proyek (lihat bagian 2).

## 1. Sudah sesuai

| Ketentuan PDF | Kondisi proyek (aktual 15 Des 2026) |
|---|---|
| Minimal 1 modul persepsi AI + 1 modul web scraping | Speech Recognition (Faster-Whisper) + scraper Kalibrr, LokerIndonesia, Dealls (sitemap + detail), dan Jooble (API resmi, aktif bila API key terisi). NLP dan Recommendation menjadi modul tambahan |
| Modul terhubung lewat aliran data nyata | `src/pipeline/orchestrator.py`: suara → NLP → kata kunci → scraping → cleaning → SQLite → ranking |
| Data disimpan terstruktur dan ditampilkan di antarmuka | SQLite **9 tabel**, **637 lowongan unik (282 aktif)**, CSV/JSON raw dan cleaned, Streamlit 8 halaman |
| Struktur modular `src/perception`, `scraper`, `pipeline`, `app` | Sesuai, lebih rinci |
| Exception handling (jaringan putus, struktur HTML berubah, audio rusak) | Ada dan diuji pytest (BB-02, BB-03, BB-15, BB-17) |
| Tidak ada API key di kode, ada `.env.example` | Sesuai; API key Jooble opsional dibaca dari `.env` |
| Rate limit dan etika scraping | Jeda 2 detik, retry dengan backoff, robots.txt dan ToS setiap kandidat dicek (`docs/analysis/source_feasibility.md`; Glints, Karir Jakarta, JobStreet, Karir.com ditolak) |
| Cleaning dan deduplikasi | Ada, beserta `data/cleaned/data_quality_report.json` |
| README (deskripsi, arsitektur, versi library, instalasi, cara menjalankan) | Lengkap; `install.bat` dan `run.bat` sekali klik; path instalasi sudah generik |
| `requirements.txt` dengan versi | Versi terkunci dan teruji di Python 3.11 dan 3.14 |
| Metrik NLP dan scraper | Hasil aktual di `logs/evaluation_*.json` dan tabel `evaluation_results` |
| Proposal Lampiran A, diagram, rencana Black-Box (29 skenario), instrumen UAT | Ada di `docs/`; proposal dan template UAT_Report juga tersedia dalam DOCX |
| Draf laporan Bab 1–5 | Struktur sesuai Lampiran B; **DOCX sudah dibuat** (`docs/report/Kelompok_XX_Laporan_AI.docx`, A4, Times New Roman 12 pt, spasi 1,5, margin 4-3-3-3 cm) dengan 20 placeholder disorot kuning |

## 2. Belum sesuai atau belum ada

Diurutkan dari yang paling berdampak ke nilai. Kolom terakhir menyebut siapa yang bisa menyelesaikan.

| No | Kekurangan | Rincian dan langkah | Pelaksana |
|---|---|---|---|
| 1 | **Evaluasi WER belum ada** | `data/test_audio/` kosong; WER adalah metrik utama modul persepsi (bobot 35%). Kalimat referensi siap di `data/test_dataset/speech_references.csv`. Rekam 30 audio lalu `python scripts\run_evaluation.py --modules speech` | Tim (perekaman) |
| 2 | **UAT belum dilakukan** | `uat_responses` 0 baris, `UAT_Report.pdf` belum ada. Butuh 5–10 responden di luar kelompok, bukti pengisian, skor kelayakan, tindak lanjut. Form ada di halaman Pengujian UAT; template laporan: `docs/uat/UAT_Report_template.docx` | Tim (responden nyata) |
| 3 | **Evaluasi rekomendasi belum ada** | `relevance_labels.csv` baru header → Precision@K, Recall@K, NDCG@K belum dihitung. Label manual 0/1/2 per pasangan query–job_id, lalu `run_evaluation.py --modules recommendation` | Tim (pelabelan) |
| 4 | **Laporan belum final** | DOCX sudah ada, tetapi 20 placeholder harus diisi: abstrak, Bab 4.2–4.3, Bab 5, Related Works 2.2 (3–5 jurnal terverifikasi), Daftar Pustaka, tangkapan layar, nama/NIM. PDF: buka DOCX di Word → Save as PDF (atau `--pdf` dengan paket docx2pdf). Nama file akhir `Kelompok_XX_Laporan_AI.pdf/.docx` | Tim |
| 5 | **Belum ada repositori Git** | PDF mewajibkan commit Git dan menilai kontribusi individu dari riwayat commit. `git init`, lalu setiap anggota commit modulnya sendiri (jangan commit atas nama orang lain) | Tim |
| 6 | **Video demo dan slide belum ada** | Video 3–5 menit ≥720p, slide ≤10. Naskah dan outline: `docs/presentation/presentasi_dan_demo.md` | Tim |
| 7 | **7 skenario Black-Box "Belum diuji"** | BB-01, BB-05, BB-06, BB-07, BB-24, BB-25, validasi form UAT; semuanya butuh audio nyata atau interaksi browser | Tim |

## 3. Sudah dibereskan pada pemeriksaan ini

| Temuan sebelumnya | Tindakan |
|---|---|
| README langkah 1 memakai path absolut `E:\uts-ai-\UAS AI` | Diganti instruksi generik "masuk ke folder tempat proyek diekstrak" |
| Zip pengumpulan harus mengecualikan `.venv`, `.env`, `models/` | Skrip `scripts/make_archive.py --kelompok XX` membuat `Kelompok_XX_Project_AI.zip` tanpa `.venv`, `models`, `.env`, log, cache; hasil uji: 109 file, 1,9 MB; memperingatkan bila `data/test_audio` > 50 MB |
| Laporan baru Markdown | Skrip `scripts/export_report.py` mengekspor laporan, proposal, dan template UAT ke DOCX format skripsi; placeholder disorot kuning |
| Angka pada analisis sebelumnya tidak cocok (10 tabel, 678 lowongan, 97 pengujian, folder `.venv_old_broken`) | Diverifikasi: 9 tabel, 637 lowongan, 106 pengujian, tidak ada `.venv_old_broken` |

## 4. Perlu diperhatikan

- **Jalur 4:** PDF menyebut bidang kesehatan, transportasi, edukasi, atau keamanan siber. Tema lowongan kerja tidak termasuk, jadi harus ada **persetujuan dosen** di tahap proposal.
- **Jumlah anggota:** PDF menyebut 5–8 orang (hal. 1) dan 3–4 orang (hal. 3). Proposal dan README menulis 4 peran; sesuaikan dengan konfirmasi dosen.
- **Hasil NLP 100% pada dataset pengembangan** bisa dipertanyakan karena dataset itu dipakai untuk menyusun aturan. Tonjolkan hasil holdout (intent accuracy 96,7%, F1 entitas 0,996) sebagai angka utama.
- **Kualitas data scraping:** 355 dari 637 lowongan (56%) kedaluwarsa, hampir semuanya dari LokerIndonesia; kelengkapan `work_mode` 42,5% dan `salary_min` 42,7%. Bahas di analisis edge cases Bab 4.4 dan pakai opsi "sembunyikan kedaluwarsa" saat demo.
- **Margin 4-3-3-3 cm** adalah nilai umum skripsi; ubah dengan `--margin` bila pedoman prodi berbeda. Jangan klaim sesuai pedoman institusi sebelum pedoman diterima.
- **Jooble** hanya aktif setelah tim mendaftar API key gratis dan mengisinya di `.env`; adaptor belum diuji live.

## 5. Urutan pengerjaan yang disarankan

1. Rekam 30 audio, lalu hitung WER.
2. Beri label relevansi, lalu hitung Precision@K dan NDCG@K.
3. Lakukan UAT ke minimal 5 responden di luar kelompok, lalu tindak lanjuti feedback.
4. Jalankan manual 7 skenario Black-Box yang tersisa dan isi kolom Actual result.
5. Isi semua placeholder laporan (hasil uji, related works, daftar pustaka, screenshot, identitas), ekspor ulang dengan `scripts/export_report.py`, simpan PDF dari Word.
6. `git init`, setiap anggota commit modulnya masing-masing, unggah ke GitHub/GitLab.
7. Buat `UAT_Report.pdf`, slide (≤10), video demo (3–5 menit), lalu `python scripts\make_archive.py --kelompok XX`.
