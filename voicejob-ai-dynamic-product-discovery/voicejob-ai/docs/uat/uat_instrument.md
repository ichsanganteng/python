# Instrumen User Acceptance Testing (UAT) — VoiceJob AI

Target: 5–10 responden **di luar kelompok** (mahasiswa tingkat akhir, fresh graduate, pencari kerja, profesional). Seluruh data responden anonim (kode R01, R02, …). Tidak boleh ada nama, jawaban, tanda tangan, atau skor fiktif. Pengisian dapat dilakukan langsung di halaman **Pengujian UAT** aplikasi (tersimpan ke tabel `uat_responses`) atau lewat form cetak berikut lalu diinput tim.

## A. Template identitas responden (anonim)

| Kode | Kelompok responden | Perangkat/browser | Tanggal (DD/MM/YYYY) | Pendamping (inisial anggota) | Persetujuan data (Ya/Tidak) |
|---|---|---|---|---|---|
| R01 | | | | | |
| R02 | | | | | |
| … | | | | | |

Pernyataan persetujuan yang dibacakan: "Jawaban Anda digunakan untuk evaluasi aplikasi dalam laporan akademik tanpa mencantumkan identitas pribadi. Rekaman suara Anda hanya diproses untuk transkripsi dan tidak disimpan."

## B. Skenario tugas responden (dicatat selesai/tidak + waktu)

| No | Tugas | Selesai (Y/T) | Waktu (detik) | Catatan pengamat |
|---|---|---|---|---|
| T1 | Ucapkan perintah pencarian berisi posisi dan lokasi, contoh "Carikan lowongan admin di Bandung" | | | |
| T2 | Periksa hasil transkripsi dan hasil ekstraksi NLP; koreksi bila ada kesalahan | | | |
| T3 | Jalankan pencarian, buka halaman Rekomendasi, baca alasan 3 lowongan teratas | | | |
| T4 | Gunakan filter (provinsi/mode kerja) lalu export CSV | | | |
| T5 | Buka tautan lowongan asli dari salah satu rekomendasi | | | |

## C. Kuesioner (skala Likert 1–5: 1 Sangat tidak setuju · 2 Tidak setuju · 3 Netral · 4 Setuju · 5 Sangat setuju)

| No | Aspek | Pernyataan | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|---|
| Q1 | Kemudahan penggunaan | Aplikasi mudah digunakan. | | | | | |
| Q2 | Kejelasan antarmuka | Antarmuka dan informasi yang ditampilkan jelas. | | | | | |
| Q3 | Ketepatan pengenalan suara | Pengenalan suara mengubah ucapan saya menjadi teks dengan tepat. | | | | | |
| Q4 | Ketepatan ekstraksi perintah | Aplikasi memahami maksud perintah saya (posisi, lokasi, skill, gaji). | | | | | |
| Q5 | Relevansi rekomendasi | Rekomendasi lowongan relevan dengan kebutuhan saya. | | | | | |
| Q6 | Kecepatan pemrosesan | Kecepatan pemrosesan dapat diterima. | | | | | |
| Q7 | Kelengkapan informasi | Informasi lowongan (perusahaan, lokasi, gaji, skill, alasan) cukup lengkap. | | | | | |
| Q8 | Manfaat aplikasi | Aplikasi bermanfaat untuk membantu mencari pekerjaan. | | | | | |
| Q9 | Kepuasan pengguna | Secara keseluruhan saya puas dengan aplikasi ini. | | | | | |
| Q10 | Keinginan menggunakan kembali | Saya ingin menggunakan aplikasi ini kembali. | | | | | |

Saran / masukan pengguna: ______________________________________________________________

## D. Form rekapitulasi jawaban

| Kode | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | Q7 | Q8 | Q9 | Q10 | Total (maks 50) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R01 | | | | | | | | | | | |
| … | | | | | | | | | | | |
| **Jumlah per aspek** | | | | | | | | | | | |
| **Rata-rata per aspek** | | | | | | | | | | | |

## E. Rumus dan interpretasi

Persentase Kelayakan = Total Skor Aktual / Total Skor Maksimal × 100%, dengan Total Skor Maksimal = 5 × 10 pertanyaan × jumlah responden.

Interpretasi awal (rancangan, selaras dengan kategori skor aplikasi; bukan standar baku): ≥85% Sangat Layak · 70–84% Layak · 55–69% Cukup Layak · <55% Kurang Layak. Halaman UAT aplikasi menghitung otomatis dan menampilkan grafik rata-rata per aspek serta distribusi Likert; export CSV tersedia.

## F. Template tindak lanjut feedback

| No | Saran responden (kode) | Kategori (UI / STT / NLP / rekomendasi / data / performa) | Prioritas | Tindak lanjut | Status | Bukti (commit/tangkapan layar) |
|---|---|---|---|---|---|---|
| 1 | | | | | | |

## G. Template UAT_Report.pdf (struktur)

1. Identitas proyek dan kelompok (tanpa data pribadi responden).
2. Tujuan dan metode UAT (jumlah responden, kriteria, skenario tugas, instrumen Likert).
3. Rekapitulasi Black-Box Testing (`blackbox_test_plan.md`: Test ID, fitur, skenario, input, expected, actual, status).
4. Daftar responden anonim (tabel A) dan bukti pengisian (tangkapan layar halaman UAT / foto form cetak dengan identitas disamarkan).
5. Tabel rekapitulasi (D), perhitungan persentase kelayakan (E), grafik hasil (export dari halaman UAT).
6. Ringkasan saran dan tindak lanjut (F).
7. Kesimpulan penerimaan pengguna dan keterbatasan pengujian.
8. Lampiran: export `rekap_uat_voicejob.csv`.
