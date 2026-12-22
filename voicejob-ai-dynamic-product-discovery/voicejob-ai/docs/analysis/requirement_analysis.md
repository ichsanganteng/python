# Analisis Requirement Proyek UAS PJBL — VoiceJob AI

Sumber: `Instruksi_Proyek_UAS_PJBL_AI_Teknik_Informatika-v3.pdf` (8 halaman) dan master requirement kelompok (Indonesia Job Market Only).

## 1. Ketentuan PDF yang mengikat

| No | Ketentuan PDF | Lokasi di PDF | Implementasi VoiceJob AI | Status |
|---|---|---|---|---|
| R01 | Min. 1 modul persepsi AI + 1 modul Web Scraping terintegrasi | Bag. 2 | Speech Recognition (Faster-Whisper) + Web Scraping (Kalibrr, LokerIndonesia). Modul ke-3 (NLP) dan ke-4 (Recommendation/IDSS) terintegrasi fungsional | Completed |
| R02 | Alur data terhubung, bukan skrip terpisah | Bag. 2 | `src/pipeline/orchestrator.py`: suara → teks → parameter NLP → kata kunci scraping → cleaning → SQLite → ranking → UI | Completed |
| R03 | Persistensi data terstruktur + antarmuka aplikasi | Bag. 2 | SQLite 9 tabel, CSV/JSON raw & cleaned, Streamlit 8 halaman | Completed |
| R04 | Kode modular + exception handling (jaringan putus, mikrofon tidak terdeteksi, HTML berubah), tanpa hardcode API key | Bag. 2 | Paket `src/*`, `HttpClient` retry/backoff, `StructureChangedError`, validasi audio, `.env.example` | Completed |
| R05 | Etika data: rate limiting, dataset suara publik/anggota atas persetujuan | Bag. 2 | Rate limit 2 s, robots.txt diverifikasi, checkbox persetujuan audio, audio tidak disimpan | Completed |
| R06 | Jalur 4 Tema Mandiri: disetujui dosen pada tahap proposal | Bag. 3 | Proposal Lampiran A disiapkan (`docs/proposal`) | In Progress (menunggu persetujuan dosen) |
| R07 | Tahap 1–4 dan output tiap tahap | Bag. 4 | Master development plan (`docs/analysis/master_development_plan.md`) | In Progress |
| R08 | Deliverables File Project (source, README, dataset ≤50 MB, UAT_Report.pdf, video 3–5 menit, slide ≤10) | Bag. 5 | README, dataset raw/cleaned, template UAT_Report, outline slide & naskah video | In Progress |
| R09 | Laporan Bab 1–5 format skripsi (PDF & DOCX) | Bag. 5, Lampiran B | Draf `docs/report/laporan_bab1-5.md` dengan placeholder hasil | In Progress |
| R10 | Rubrik: AI & scraping 35%, integrasi/RPL/UAT 25%, laporan/README/video 15%, live demo individu 25% | Bag. 6 | Prioritas pengembangan mengikuti bobot | Completed (acuan) |
| R11 | UAT ≥5–10 responden di luar kelompok dengan bukti valid | Bag. 5–6 | Halaman UAT + instrumen (`docs/uat`) | Not Started (responden nyata belum dikumpulkan) |
| R12 | Black-Box Testing | Bag. 6 | 24 skenario (`docs/uat/blackbox_test_plan.md`); sebagian dieksekusi otomatis via pytest | In Progress |
| R13 | Metrik standar (Precision/Recall, WER) + analisis edge cases | Bag. 1, 6 | `src/evaluation/*`, halaman Evaluasi | In Progress (speech: Belum diuji sampai audio direkam) |
| R14 | Integritas akademik: tidak menyalin proyek utuh, kontribusi Git tiap anggota | Bag. 6 | Kode ditulis khusus; commit atas nama anggota dilakukan oleh anggota sendiri | In Progress |

## 2. Validasi judul terhadap Jalur 4

Jalur 4 (PDF hal. 3): "Kelompok merancang aplikasi orisinal untuk bidang **kesehatan, transportasi, edukasi, atau keamanan siber** yang memenuhi seluruh spesifikasi teknis pada Bagian 2 dan disetujui dosen pengampu pada tahap proposal."

- Kombinasi modul: terpenuhi (Speech Recognition + Web Scraping media online/portal publik, ditambah NLP dan IDSS).
- Spesifikasi teknis Bagian 2: terpenuhi (lihat R01–R05).
- Bidang aplikasi: **rekomendasi lowongan kerja tidak termasuk empat bidang contoh**. Kata "bidang" pada PDF dapat dibaca sebagai contoh, tetapi juga dapat dibaca sebagai pembatasan. **Tindakan: minta persetujuan eksplisit dosen** pada Tahap 1; siapkan argumen bahwa tema mendukung edukasi/karier mahasiswa (persiapan kerja lulusan). Jika ditolak, alternatif terdekat: reposisi sebagai "asisten karier edukatif untuk mahasiswa" tanpa mengubah arsitektur.

## 3. Ketidaksesuaian dalam PDF yang perlu konfirmasi dosen

| Isu | Halaman | Rincian | Tindakan |
|---|---|---|---|
| Jumlah anggota | hal. 1 vs hal. 3 | "PJBL Kelompok (5–8 Mahasiswa per Kelompok)" vs Tahap 1 "Bentuk kelompok (3–4 orang)" | Konfirmasi; proposal memakai placeholder 4 anggota yang mudah ditambah |
| Jadwal | hal. 1, 3 | Semua tanggal masih `[Isi Tanggal …]` | Isi setelah dosen mengumumkan |
| Dosen pengampu & pedoman skripsi | hal. 1, 4 | Nama dosen dan pedoman margin prodi belum tersedia | Jangan klaim margin sesuai pedoman sampai pedoman diterima |
| Gaya sitasi | hal. 4 | IEEE atau APA | Kelompok memilih IEEE secara konsisten |

## 4. Risiko teknis dan persetujuan yang diperlukan

| Risiko / kebutuhan | Tingkat | Mitigasi |
|---|---|---|
| Persetujuan tema Jalur 4 | Tinggi | Ajukan proposal lebih awal; siapkan argumen edukasi/karier |
| Legalitas scraping (ToS Kalibrr memuat klausul anti-scraping pada bagian employer) | Sedang | Volume kecil, rate limit, non-komersial; sertakan analisis `source_feasibility.md`; minta pandangan dosen |
| Pagination Kalibrr tidak tersedia | Sedang | Banyak kata kunci + sumber kedua + akumulasi dataset |
| Akurasi Whisper pada CPU untuk bahasa Indonesia bercampur istilah Inggris | Sedang | Model `small` default, `initial_prompt` domain, opsi `medium`, fitur koreksi transkripsi, evaluasi WER aktual |
| Rekaman audio uji (30 sampel) belum ada | Tinggi (bobot 35%) | Jadwalkan perekaman anggota (4 penutur × kondisi), referensi sudah disiapkan |
| Responden UAT nyata | Tinggi (bobot 25%) | Instrumen siap; rekrut 5–10 responden luar kelompok |
| Ketergantungan internet saat demo | Sedang | Mode offline dengan label waktu data terakhir |
| Perubahan struktur situs sebelum demo | Sedang | Deteksi struktur + fixture test + verifikasi ulang H-1 |

## 5. Kebutuhan fungsional (ringkas)

FR-01 Rekam/unggah audio dan input teks fallback · FR-02 Transkripsi Bahasa Indonesia + koreksi · FR-03 Ekstraksi intent & 15 parameter · FR-04 Scraping dinamis berbasis kata kunci NLP dengan rate limit/retry · FR-05 Penyimpanan raw & cleaned (CSV/JSON/SQLite) · FR-06 Cleaning + laporan kualitas · FR-07 Ranking TF-IDF + cosine + weighted scoring dengan bobot terkonfigurasi · FR-08 Penjelasan skor, skill cocok/belum, info belum diketahui · FR-09 Dashboard distribusi data aktual · FR-10 Filter/sort/pagination/export CSV · FR-11 Riwayat pencarian · FR-12 Halaman evaluasi dan UAT · FR-13 Mode offline berlabel.

## 6. Kebutuhan non-fungsional

NFR-01 Berjalan di CPU Windows 10/11 · NFR-02 Audio tidak disimpan permanen · NFR-03 Parameterized SQL · NFR-04 Logging tanpa data sensitif · NFR-05 Konfigurasi via YAML/.env · NFR-06 Antarmuka Bahasa Indonesia, Rupiah `Rp5.000.000`, tanggal `DD/MM/YYYY`, waktu WIB · NFR-07 Modular & teruji (pytest).
