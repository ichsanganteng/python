# Panduan Deployment VoiceJob AI

Tanggal: 18 Desember 2026. Dokumen ini merangkum evaluasi platform hosting, rekomendasi, konfigurasi yang sudah disiapkan di repositori, langkah eksekusi, dan checklist verifikasi. **Status saat dokumen ditulis: konfigurasi siap, deployment belum dieksekusi** karena mesin audit tidak memiliki kredensial akun hosting (lihat bagian 6).

## 1. Kebutuhan sumber daya aplikasi (hasil pengukuran 18 Des 2026)

| Komponen | Kebutuhan terukur | Catatan |
|---|---|---|
| RAM proses Streamlit tanpa model | ±240–260 MB | setelah membuka seluruh halaman |
| RAM saat transkripsi Faster-Whisper `small` (CPU, int8) | **puncak 516 MB** (model +300 MB) | `base` 327 MB, `tiny` 270 MB bila perlu |
| CPU saat transkripsi | ±380% (4 thread) selama 3–4 detik per 5–6 detik audio | RTF 0,5–0,8 pada CPU desktop; di 2 vCPU hosting diperkirakan RTF 1,5–2,5 (audio 6 s ≈ 10–15 s) |
| Waktu muat model | 2,5–3,6 detik (pertama kali per proses) | model di-cache `st.cache_resource` |
| Penyimpanan model | 464 MB (`models/`) | diunduh saat build image (Dockerfile) |
| Dependensi Python | ±880 MB terpasang | scipy, pyarrow, ctranslate2, onnxruntime, av, pandas, sklearn |
| Database SQLite | 1,9 MB (682 lowongan) + CSV/JSON 7 MB | tumbuh beberapa MB per ribuan lowongan |
| FFmpeg | **tidak wajib** (dekode via PyAV) | Dockerfile tetap memasang ffmpeg untuk format langka |
| Port / protokol | 1 port HTTP (7860 di Docker), WebSocket Streamlit, HTTPS dari platform | |
| Proses latar | Scraping live berjalan di proses yang sama (20–60 detik per pencarian live dengan rate limit 2 s) | tidak ada worker terpisah |
| Batas waktu eksekusi | Permintaan live scraping sampai ±2 menit; transkripsi ≤ 15 detik | platform dengan timeout HTTP 30 s tidak cocok untuk mode live |

## 2. Evaluasi platform

| Platform | RAM/CPU tier yang relevan | Persistensi SQLite | Biaya | Kecocokan | Catatan |
|---|---|---|---|---|---|
| **Hugging Face Spaces (Docker SDK), CPU basic** | 2 vCPU, 16 GB RAM, 50 GB disk ephemeral | Disk **tidak persisten** (hilang saat restart/rebuild/sleep 48 jam); persistent storage berbayar (±US$5/bulan, 20 GB) **atau** cadangan otomatis ke repo Dataset (sudah diimplementasikan) | Gratis | **Direkomendasikan** | RAM lega untuk Whisper small; build Docker memuat model; tidur setelah 48 jam tanpa pengunjung (cold start ±1 menit) |
| Railway (Hobby) | sampai 8 GB RAM / 8 vCPU per layanan | **Volume persisten** (mount `/app/data`) | US$5 kredit/bulan (pemakaian ±US$3–8) | Alternatif terbaik berbayar | Deploy dari Dockerfile yang sama; tanpa tidur; cocok untuk UAT berhari-hari |
| Fly.io | 1–2 shared vCPU, 1–2 GB RAM | Volume persisten | ±US$5–10/bulan untuk 2 GB RAM | Layak | Mesin bisa auto-stop; konfigurasi fly.toml tambahan |
| Render (Free) | 512 MB RAM | Tidak persisten | Gratis | **Tidak layak** | 512 MB < 516 MB puncak transkripsi; tier 2 GB US$25/bulan |
| Streamlit Community Cloud | ±1 GB RAM bersama | Tidak persisten; repositori GitHub publik | Gratis | **Berisiko** | Puncak 516 MB + Streamlit 250 MB mendekati batas; sering restart; database UAT bisa hilang |
| VPS (mis. 2 vCPU/4 GB) | bebas | Disk lokal persisten | ±US$6–12/bulan | Layak, paling fleksibel | Perlu mengelola sendiri (Docker, Nginx, TLS) |

Alasan tidak memilih platform hanya karena gratis: dua platform gratis (Render Free, Streamlit Cloud) gagal pada syarat RAM atau persistensi. Hugging Face Spaces gratis **memenuhi RAM/CPU**, dan masalah persistensinya diselesaikan dengan modul cadangan ke repo Dataset privat (`src/utils/db_sync.py`), sehingga jawaban UAT dan riwayat tidak hilang saat Space restart.

## 3. Rekomendasi

1. **Utama:** Hugging Face Spaces (Docker, CPU basic gratis) + cadangan database ke repo Dataset privat (`VOICEJOB_HF_DATASET_REPO`). Cocok untuk demo, UAT 5–10 responden, dan tautan publik di laporan.
2. **Bila butuh tanpa tidur / disk persisten tanpa trik:** Railway dengan volume di `/app/data` (Dockerfile yang sama; set `VOICEJOB_DB_PATH=/app/data/voicejob.db`).
3. Jangan memakai Render Free atau Streamlit Community Cloud untuk versi dengan Whisper `small`.

## 4. Konfigurasi yang sudah disiapkan di repositori

| Berkas | Fungsi |
|---|---|
| `Dockerfile` | Image `python:3.11-slim`, ffmpeg + libgomp, user non-root (UID 1000, syarat HF Spaces), pasang `requirements.txt`, **unduh model Whisper small saat build**, `init_db`, healthcheck `/_stcore/health`, port 7860, `CMD` memulihkan DB dari Hub (bila diaktifkan) lalu `streamlit run` |
| `.dockerignore` | Mengecualikan `.venv`, `models/*`, `.env`, `backups/`, cache, `.docx`, `.zip` |
| `.streamlit/config.toml` | headless, batas unggah 25 MB (sesuai batas audio), tanpa telemetry |
| `src/utils/db_sync.py` + `scripts/db_sync.py` | Pemulihan DB saat start dan unggah cadangan (debounce 20 s) setelah jawaban UAT / scraping ke repo Dataset privat; no-op tanpa env |
| `scripts/deploy_hf_space.py` | Satu perintah: buat Space, unggah proyek (tanpa venv/model/.env), set secret cadangan DB |
| `scripts/backup_db.py` | Backup/restore SQLite lokal (API backup, konsisten saat aplikasi berjalan) |
| `.env.example` | Variabel `VOICEJOB_HF_DATASET_REPO`, `HF_TOKEN` (kosong = nonaktif) |

Variabel lingkungan yang dipakai di hosting: `VOICEJOB_DB_PATH`, `VOICEJOB_WHISPER_MODEL` (`small`; ganti `base` bila CPU hosting lambat), `VOICEJOB_JOOBLE_API_KEY` (opsional), `VOICEJOB_HF_DATASET_REPO` + `HF_TOKEN` (cadangan DB), `PORT`.

## 5. Langkah eksekusi (Hugging Face Spaces)

```powershell
# 0. Di laptop pengembang, dari root proyek, venv aktif
python -m pytest -q                                   # harus lolos
python scripts\backup_db.py --keep 10                 # backup database & config lokal

# 1. Login Hugging Face (token dengan izin write): https://huggingface.co/settings/tokens
hf auth login

# 2. Deploy (ganti <user>). --dataset mengaktifkan cadangan database otomatis ke repo Dataset privat.
python scripts\deploy_hf_space.py --space <user>/voicejob-ai --dataset <user>/voicejob-db

# 3. Pantau build (±5–10 menit: instal dependensi + unduh model 460 MB) di
#    https://huggingface.co/spaces/<user>/voicejob-ai  -> tab "Logs"
# 4. Unggah database awal ke repo Dataset agar Space memakai dataset lokal yang sudah terisi:
$env:VOICEJOB_HF_DATASET_REPO="<user>/voicejob-db"; $env:HF_TOKEN="<token>"; python scripts\db_sync.py upload
#    lalu Restart Space (Settings -> Factory reboot tidak perlu; cukup Restart) agar CMD memulihkan DB.
```

Railway: *New Project → Deploy from GitHub repo* (repositori berisi Dockerfile) → tambahkan Volume mount `/app/data` → Variables: `VOICEJOB_DB_PATH=/app/data/voicejob.db` → Generate Domain. Model diunduh saat build.

## 6. Status eksekusi 18 Des 2026

- `hf auth whoami` pada mesin audit: **Not logged in**; tidak ada `docker`, `gh`, `flyctl`, `railway`. Karena itu **deployment ke URL publik belum dieksekusi** dan tidak diklaim berhasil.
- Yang sudah diverifikasi lokal: aplikasi berjalan (143 pengujian lolos, AppTest 8 halaman), `.streamlit/config.toml` dibaca Streamlit, skrip `backup_db.py` dan `db_sync.py status` berjalan, `deploy_hf_space.py` berhenti dengan pesan jelas bila belum login.
- Yang **belum** diverifikasi: build `Dockerfile` (tidak ada Docker di mesin), waktu cold start di Space, RTF transkripsi pada 2 vCPU.

## 7. Checklist verifikasi setelah deploy (wajib sebelum menyatakan berhasil)

| # | Uji di URL publik | Cara | Lolos bila |
|---|---|---|---|
| 1 | Dashboard terbuka | buka URL | metrik total lowongan tampil (bukan 0) |
| 2 | Unggah audio WAV 5–10 detik | halaman Pencarian Suara → Unggah → tombol 1 | transkripsi tampil, waktu proses tercatat |
| 3 | Rekam mikrofon | izinkan mikrofon (HTTPS) → tombol 1 | transkripsi tampil |
| 4 | Pencarian offline | tombol 2 mode offline | status success, rekomendasi tampil |
| 5 | Pencarian live | mode live, 1–2 sumber | log scraping berstatus success/partial, tanpa crash |
| 6 | Filter rekomendasi & database | ubah filter | jumlah berubah konsisten |
| 7 | Ekspor | Download CSV & Excel di 6 halaman | file terunduh, Excel terbuka tanpa perbaikan |
| 8 | Halaman Evaluasi | jalankan evaluasi NLP & scraper | metrik tampil, tersimpan di riwayat |
| 9 | Formulir UAT | isi 1 responden uji (lalu hapus) | tersimpan; setelah **Restart Space** jawaban masih ada (persistensi) |
| 10 | Persistensi | Settings → Restart | riwayat pencarian & UAT tetap ada (cadangan Dataset bekerja) |
