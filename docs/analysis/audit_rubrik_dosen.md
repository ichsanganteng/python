# Audit Kepatuhan VoiceJob AI terhadap Rubrik UAS PJBL (PDF v3)

> **Pembaruan 18 Desember 2026:** matriks terbaru (setelah perbaikan bug evaluator WER, kedaluwarsa per hari, input terbaru, ekspor Excel, sumber Karirhub/Remotive, 143 pengujian) ada di `docs/analysis/audit_fase1-5_20261218.md` bagian 10. Dokumen ini dipertahankan sebagai catatan audit 17 Desember.

Tanggal audit: 17 Desember 2026. Semua bukti di bawah diverifikasi ulang pada tanggal ini dengan eksekusi nyata (pytest, skrip evaluasi, pipeline end-to-end, pemeriksaan file). Angka audit lama tidak dipakai tanpa dicek ulang.

Skala status: **Memenuhi** · **Sebagian Memenuhi** · **Belum Memenuhi** · **Belum Terverifikasi**. Prioritas: **Kritis** · **Tinggi** · **Sedang** · **Rendah**.

## 0. Bukti eksekusi yang menjadi dasar audit

| Bukti | Hasil 17 Des 2026 |
|---|---|
| `pytest -q` | **106 passed** (unit, integrasi pipeline, smoke 8 halaman Streamlit, adapter Kalibrr/LokerIndonesia/Dealls/Jooble) |
| Evaluasi NLP dataset pengembangan (75 perintah) | intent accuracy 1,000 · entity F1 (micro) 1,000 · exact match 1,000 |
| Evaluasi NLP dataset holdout (30 perintah, tidak dipakai tuning) | intent accuracy 0,967 · entity P 0,992 / R 1,000 / F1 0,996 · exact match 0,933 |
| Evaluasi scraper (100 eksekusi tercatat di `scraping_logs`, 648 record mentah tersimpan) | parsing success 100% · valid record 98,6% · duplicate (file tersimpan) 0,31% · kelengkapan atribut rata-rata 86,9% · respons rata-rata 360 ms · 0 structure warning · 0 run gagal |
| Database | 637 lowongan unik (Kalibrr 226, LokerIndonesia 320, Dealls 91), 282 aktif, 355 kedaluwarsa; 5 riwayat pencarian; 121 baris `evaluation_results`; 0 responden UAT |
| Pipeline end-to-end offline (teks) | "data analyst Jakarta SQL gaji ≥6 jt": success, 282 kandidat, 321 ms, #1 Data Analyst 93,8% |
| Pipeline end-to-end jalur audio (file WAV → Whisper → NLP → ranking) | success; tahap: speech 3.295 ms, NLP 64 ms, muat data 9 ms, ranking 285 ms. Audio yang dipakai adalah **suara sintetis TTS Windows (voice en-US)**, hanya uji mekanis; **bukan** data WER |
| Transkripsi Whisper `small` pada 2 WAV sintetis | bahasa terdeteksi `id` (prob. 1,0); WER terhadap teks TTS 0,062 dan 0,250 (indikatif, bukan hasil evaluasi resmi) |
| Pemindaian credential di `src/`, `app/`, `config/`, `scripts/` | tidak ada API key/password tertanam |
| Artefak file | ada: README, requirements, .env.example, install/run.bat, raw & cleaned CSV/JSON, laporan kualitas data, SQLite, proposal DOCX, laporan DOCX, template UAT DOCX, rencana Black-Box, naskah presentasi. **Tidak ada**: `Kelompok_XX_Laporan_AI.pdf`, `UAT_Report.pdf`, file audio uji (0), label relevansi (0 baris), repositori Git, video, slide |

## 1. Matriks kepatuhan

### A. Kualitas Teknis Model AI & Web Scraping (35%)

| # | Kriteria rubrik | Status | Bukti | Kekurangan | Tindakan | Prioritas |
|---|---|---|---|---|---|---|
| A1 | Metrik kuantitatif Speech Recognition (WER) | **Belum Memenuhi** | Modul `src/perception/speech_recognition.py` berjalan (uji sintetis di atas); evaluator `src/evaluation/speech_eval.py` siap; referensi 30 kalimat di `data/test_dataset/speech_references.csv` | Folder `data/test_audio/` kosong → WER resmi belum ada | Rekam 30 audio anggota (normal, noise, cepat, lambat, istilah Inggris, pendek, panjang) lalu `python scripts\run_evaluation.py --modules speech` | **Kritis** |
| A2 | Metrik kuantitatif NLP (Accuracy, Precision/Recall/F1) | **Memenuhi** | `src/evaluation/nlp_eval.py`; hasil dev 100%, holdout 96,7% / F1 0,996; tersimpan di `evaluation_results` dan `logs/evaluation_nlp_*.json` | Dataset dev dipakai untuk menyusun aturan (hasil 100% bukan generalisasi); ground truth perlu diverifikasi anggota | Laporkan holdout sebagai angka utama; anggota memeriksa 105 baris ground truth | Sedang |
| A3 | Evaluasi rekomendasi dengan ground truth valid (Precision@K, Recall@K, NDCG@K vs baseline) | **Belum Memenuhi** | Evaluator `src/evaluation/recommendation_eval.py` siap; `relevance_queries.csv` berisi 5 query | `relevance_labels.csv` kosong | Dua anggota melabeli relevansi 0/1/2 untuk ±20 lowongan per query, lalu `run_evaluation.py --modules recommendation` | **Kritis** |
| A4 | Kualitas scraping: parsing bersih, anti-duplikasi, rate limit, validitas | **Memenuhi** | `HttpClient` (jeda 2 s, timeout 20 s, retry 3 backoff), `data_cleaner.py` (dedup URL + fingerprint, validasi URL, filter Indonesia), hasil parsing 100% / valid 98,6% | Kelengkapan `work_mode` 42,5% dan `salary_min` 42,7% (keterbatasan sumber); 355/637 kedaluwarsa (LokerIndonesia lama) | Bahas sebagai edge case di Bab 4.4; default UI menyembunyikan kedaluwarsa | Sedang |
| A5 | Etika akuisisi data (robots.txt, ToS) | **Memenuhi** | `docs/analysis/source_feasibility.md`: 11 kandidat diperiksa; JobStreet, Karir.com, Glints, Karir Jakarta ditolak; Jooble hanya via API resmi | — | Verifikasi ulang H-1 demo | Rendah |
| A6 | Analisis edge cases dan kegagalan | **Sebagian Memenuhi** | Pytest mencakup audio kosong/rusak/hening, jaringan putus (retry→failed), 403 tanpa bypass, HTML berubah, duplikat, tanpa gaji, luar Indonesia; temuan nyata 17 Des: kueri "admin" salah peringkat → diperbaiki (lihat bagian 4) | Edge case noise audio dan aksen belum ada (butuh audio) | Lengkapi setelah WER | Tinggi |
| A7 | Tidak mengarang hasil | **Memenuhi** | Semua angka berasal dari eksekusi; status "Belum diuji" dipakai di UI dan dokumen | — | — | — |

### B. Integrasi Aplikasi, Rekayasa Perangkat Lunak & UAT (25%)

| # | Kriteria rubrik | Status | Bukti | Kekurangan | Tindakan | Prioritas |
|---|---|---|---|---|---|---|
| B1 | Pipeline end-to-end suara → rekomendasi | **Memenuhi** | `src/pipeline/orchestrator.py`; uji jalur audio dan teks 17 Des (lihat bagian 0); `tests/test_pipeline.py` | — | — | — |
| B2 | Modularitas kode | **Memenuhi** | `src/{perception,nlp,scraper,recommendation,pipeline,database,evaluation,utils}`, `app/{pages,components}`; 3 adapter + 1 API adapter dengan kelas dasar bersama | — | — | — |
| B3 | Exception handling (jaringan, mikrofon/audio, HTML berubah) | **Memenuhi** | `ScraperNetworkError`, `ScraperBlockedError`, `StructureChangedError`, `AudioValidationError`; pipeline tidak crash (`test_pipeline_live_mode_network_failure_falls_back_to_db`) | Mikrofon ditolak browser belum diuji manual (BB-05) | Uji manual di browser | Sedang |
| B4 | Kestabilan aplikasi / UI informatif | **Memenuhi** | 9 smoke test AppTest lolos; 8 halaman; filter, sorting, pagination, export CSV; label mode offline | Filter/export belum diuji manual di browser (BB-24, BB-25) | Uji manual, tangkapan layar | Sedang |
| B5 | Black-Box Testing | **Sebagian Memenuhi** | `docs/uat/blackbox_test_plan.md`: 29 skenario, 22 Pass (otomatis/eksekusi nyata), 7 Belum diuji | 7 skenario butuh audio nyata/browser | Eksekusi manual, isi Actual result | Tinggi |
| B6 | UAT ≥5 responden luar kelompok, bukti, skor, tindak lanjut | **Belum Memenuhi** | Instrumen `docs/uat/uat_instrument.md`; halaman "Pengujian UAT" menghitung persentase kelayakan dan grafik; template `UAT_Report_template.docx` | 0 responden | Jadwalkan sesi UAT 5–10 responden; isi form di aplikasi; ekspor rekap; tulis tindak lanjut | **Kritis** |
| B7 | Penyimpanan terstruktur | **Memenuhi** | SQLite 9 tabel (PK/FK/unique/index, parameterized query) + CSV/JSON raw & cleaned | — | — | — |

### C. Laporan Format Skripsi, README & Video Demo (15%)

| # | Kriteria rubrik | Status | Bukti | Kekurangan | Tindakan | Prioritas |
|---|---|---|---|---|---|---|
| C1 | README: deskripsi, arsitektur, versi Python & library, instalasi, perintah | **Memenuhi** | `README.md`; `install.bat` diuji di Python 3.11 dan 3.14; `requirements.txt` terpin | Nama anggota masih placeholder | Isi tabel kontribusi | Rendah |
| C2 | Dataset raw & cleaned CSV/JSON | **Memenuhi** | `data/raw/jobs_raw.{csv,json}`, `data/cleaned/jobs_cleaned.{csv,json}`, `data_quality_report.json` | — | — | — |
| C3 | Dataset uji audio ≤50 MB / tautan Drive | **Belum Memenuhi** | `scripts/make_archive.py` memperingatkan bila >50 MB | Belum ada audio | Sama dengan A1 | **Kritis** |
| C4 | Laporan Bab 1–5 sesuai Lampiran B, PDF + DOCX | **Sebagian Memenuhi** | `docs/report/laporan_bab1-5.md` → `Kelompok_XX_Laporan_AI.docx` (A4, TNR 12, spasi 1,5, margin 4-3-3-3) | 20 placeholder (identitas, abstrak, 3–5 jurnal, hasil WER/P@K/UAT, screenshot, Bab 5, pustaka, log commit); PDF belum dibuat; margin pedoman prodi belum dikonfirmasi | Isi placeholder → `export_report.py` → Save as PDF di Word | Tinggi |
| C5 | Video demo 3–5 menit ≥720p | **Belum Memenuhi** | Naskah `docs/presentation/presentasi_dan_demo.md` bagian B | Belum direkam | Rekam setelah UAT dan WER agar angka di video benar | Tinggi |
| C6 | Slide ≤10 | **Belum Memenuhi** | Outline bagian A dokumen yang sama | Belum dibuat | Buat dari outline | Tinggi |
| C7 | UAT_Report.pdf | **Belum Memenuhi** | Template DOCX | Menunggu UAT | Isi setelah B6 | **Kritis** |

### D. Live Demo & Penguasaan Individu (25%)

| # | Kriteria rubrik | Status | Bukti | Kekurangan | Tindakan | Prioritas |
|---|---|---|---|---|---|---|
| D1 | Demo berjalan mulus | **Sebagian Memenuhi** | Mode offline berlabel, model Whisper ter-cache, `run.bat`; skenario demo bagian C | Belum ada gladi bersih di perangkat/ruang demo; mikrofon ruangan belum diuji | Gladi bersih H-1 dengan skenario cadangan (audio file + mode offline) | Tinggi |
| D2 | Setiap anggota menjelaskan arsitektur, kode, metrik, UAT | **Belum Terverifikasi** | Daftar 20 pertanyaan dosen dengan jawaban teknis (bagian D) | Belum ada bukti latihan; pembagian modul per anggota belum final | Sesi latihan tanya-jawab; setiap anggota mempresentasikan modulnya | Tinggi |
| D3 | Kontribusi individu (riwayat Git, lembar kontribusi) | **Belum Memenuhi** | `.gitignore` siap | Belum ada repositori; semua file belum punya riwayat commit | `git init` oleh ketua; tiap anggota commit modulnya dari akun sendiri; lampirkan `git shortlog -sne` | **Kritis** |

## 2. Daftar temuan dengan bukti teknis

| No | Temuan | Bukti | Dampak |
|---|---|---|---|
| T1 | Peringkat salah untuk kueri posisi yang dinormalkan kamus ("admin" → "Staff Administrasi") | Sebelum perbaikan: #1 "Accounting Staff Intern" 56,8%, lima teratas semuanya lowongan "... Staff", padahal 21 lowongan aktif berjudul "Admin" | Relevansi rekomendasi (A3, A6). **Diperbaiki** 17 Des (bagian 4) |
| T2 | WER belum dapat dihitung | `data/test_audio/` kosong | A1, C3 kritis |
| T3 | Label relevansi kosong | `relevance_labels.csv` 0 baris | A3 kritis |
| T4 | UAT belum dilakukan | `uat_responses` 0 baris | B6, C7 kritis |
| T5 | Tidak ada repositori Git | `.git` tidak ada | D3 kritis |
| T6 | 355 dari 637 lowongan kedaluwarsa | `jobs.is_expired`; 318 dari LokerIndonesia | Jika tidak disembunyikan, rekomendasi berisi lowongan lama; sudah ada opsi default menyembunyikan |
| T7 | Kelengkapan gaji 42,7% dan mode kerja 42,5% | `data_quality_report.json` | Skor gaji sering memakai nilai netral 0,5 (ditandai "belum diketahui") |
| T8 | Hasil NLP 100% pada dataset pengembangan | dev set dipakai saat menyusun aturan | Harus dijelaskan di laporan; holdout 96,7% adalah angka yang jujur |
| T9 | Dua kesalahan NLP pada holdout | "Apa saja fitur aplikasi ini?" → `unknown` (harusnya `help`); "dosen akuntansi" memunculkan skill Akuntansi | Edge case untuk Bab 4.4; tidak di-tuning agar holdout tetap murni |
| T10 | Kata kunci Indonesia (perawat, driver, kasir, barista) tidak menghasilkan apa pun di Dealls | slug Dealls berbahasa Inggris | Volume Dealls terbatas; opsi: terjemahkan kata kunci sebelum dikirim |
| T11 | Jooble belum diuji live | butuh API key tim | Status adapter "belum diuji live"; jangan diklaim berfungsi |
| T12 | PDF laporan dan UAT_Report belum ada | tidak ada file `.pdf` di `docs/` | C4, C7 |

## 3. Daftar perbaikan berdasarkan prioritas

| Prioritas | Tindakan | Pelaksana | Estimasi |
|---|---|---|---|
| Kritis | Rekam 30 audio uji + jalankan WER | 2 anggota, 1 sesi | 2–3 jam |
| Kritis | Label relevansi (5 query × ±20 lowongan) + jalankan P@K/NDCG | 2 anggota | 2 jam |
| Kritis | UAT 5–10 responden + rekap + tindak lanjut + UAT_Report.pdf | Semua | 1–2 hari |
| Kritis | Git: init, commit per anggota, push, lampirkan log | Semua | 1 jam + berkelanjutan |
| Tinggi | 7 Black-Box manual + tangkapan layar | 1 anggota | 1 jam |
| Tinggi | Isi 20 placeholder laporan, 3–5 jurnal terverifikasi, ekspor PDF | 2 anggota | 1 hari |
| Tinggi | Slide ≤10 dan video 3–5 menit | 1–2 anggota | 1 hari |
| Tinggi | Gladi bersih demo + latihan tanya-jawab per modul | Semua | 2 jam |
| Sedang | Uji manual mikrofon ditolak, filter, export | 1 anggota | 30 menit |
| Sedang | Konfirmasi dosen: jumlah anggota, tema Jalur 4, margin pedoman | Ketua | — |
| Rendah | Isi nama anggota di README/proposal/about | Ketua | 15 menit |

## 4. Hasil pengujian sebelum dan sesudah perbaikan (17 Des 2026)

Perbaikan T1 (file `src/recommendation/scoring.py`, `src/recommendation/similarity.py`, `src/nlp/entity_extractor.py`): query judul kini memakai judul kanonik **dan** frasa asli pengguna; kata jabatan generik (staff, officer, specialist, senior, junior) diabaikan saat menghitung overlap judul bila ada kata lain; frasa asli ikut dikirim sebagai kata kunci scraping.

| Kueri | Sebelum (#1, skor) | Sesudah (#1–#3, skor) |
|---|---|---|
| "Cari kerja admin di Jabodetabek lulusan SMA" | Accounting Staff Intern, 56,8% (lima teratas semua "... Staff") | HRGA Admin / Finance Admin / Admin Cetta Korean, 86,8% |
| "Carikan lowongan data analyst di Jakarta dengan SQL gaji minimal 6 juta" | Data Analyst, 93,8% | Data Analyst, 93,8% (tidak berubah) |
| "Carikan lowongan accounting staff di Jakarta untuk lulusan S1 gaji minimal 5 juta" | Accounting Staff, 92,3% | Senior Accounting 95,4%, Accounting Staff 92,3% (urutan 1–2 bertukar karena "staff" tidak lagi dihitung; keduanya relevan) |
| "Cari pekerjaan IT support di Surabaya fresh graduate" | IT Support Project Base Jakarta, 72,7% | IT Support Project Base Jakarta, 72,7% (tidak berubah; tidak ada IT Support aktif di Surabaya pada dataset) |
| pytest | 106 passed | 106 passed |
| NLP dev / holdout | 1,000 / 0,967 | 1,000 / 0,967 (tidak berubah) |

Tidak ada refactoring besar; arsitektur dan fitur yang sudah berjalan dipertahankan. Tidak ada data yang dihapus.

## 5. Dokumen dan artefak yang masih kurang

1. 30 file audio uji di `data/test_audio/` + hasil WER.
2. `data/test_dataset/relevance_labels.csv` terisi + hasil Precision@K/NDCG@K.
3. Jawaban UAT ≥5 responden (tabel `uat_responses`) + `docs/uat/UAT_Report.pdf` (bukti pengisian, skor kelayakan, tindak lanjut).
4. `docs/report/Kelompok_XX_Laporan_AI.pdf` dan DOCX final tanpa placeholder (identitas, abstrak, 3–5 jurnal IEEE, hasil Bab 4, Bab 5, pustaka, screenshot, log commit).
5. Repositori GitHub/GitLab dengan commit tiap anggota + tautan di laporan.
6. Video demo MP4/YouTube Unlisted 3–5 menit ≥720p.
7. Slide presentasi ≤10.
8. Proposal PDF dengan nama/NIM dan persetujuan dosen.
9. `Kelompok_XX_Project_AI.zip` (dibuat terakhir dengan `scripts/make_archive.py`).

## 6. Checklist kesiapan pengumpulan dan live demo

| ✓ | Item | Status 17 Des |
|---|---|---|
| ☑ | Aplikasi berjalan via `run.bat`, 8 halaman, 106 pengujian lolos | Siap |
| ☑ | Dataset raw/cleaned + SQLite 637 lowongan | Siap |
| ☑ | Metrik NLP dan scraper tercatat | Siap |
| ☑ | README, requirements, .env.example, install.bat | Siap |
| ☑ | Draf laporan DOCX, proposal DOCX, template UAT DOCX, rencana Black-Box, naskah video/slide, daftar pertanyaan dosen | Siap (draf) |
| ☐ | WER 30 audio | Belum |
| ☐ | Precision@K dengan label manual | Belum |
| ☐ | UAT ≥5 responden + UAT_Report.pdf | Belum |
| ☐ | Git repo + commit per anggota | Belum |
| ☐ | Laporan PDF/DOCX final tanpa placeholder | Belum |
| ☐ | Video demo dan slide | Belum |
| ☐ | Gladi bersih demo (mikrofon ruangan, internet, mode offline cadangan) | Belum |
| ☐ | Konfirmasi dosen: anggota 3–4 vs 5–8, tema Jalur 4, margin pedoman | Belum |
| ☐ | Zip pengumpulan | Belum (skrip siap) |
