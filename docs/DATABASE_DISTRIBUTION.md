# Distribusi Database Antar Anggota Tim

Source code dan database dipisahkan:

- **Git repository** berisi kode, konfigurasi, template dataset, tes, dan dokumentasi. `.gitignore` mengecualikan
  `data/voicejob.db`, `data/products.db*`, `data/cache/`, `data/import/jobs/`, `data/import/products/`, `backups/`,
  `logs/`, `dist/`, dan `.env`.
- **Database** dibagikan sebagai **bundel ZIP** (`scripts/db_bundle.py`) lewat penyimpanan bersama tim (Google Drive,
  OneDrive, flashdisk). Bundel memuat snapshot SQLite yang konsisten + `manifest.json` (checksum SHA-256, skema, jumlah
  baris, versi aplikasi, waktu, catatan).

## Pemisahan penyimpanan

| Jenis | Lokasi | Masuk Git? |
|---|---|---|
| Database lowongan | `data/voicejob.db` | tidak |
| Katalog produk offline | `data/products.db` | tidak |
| Cache produk live (TTL) | `data/cache/live_products_cache.db` | tidak |
| Data mentah scraping lowongan | `data/raw/` | ya (kecil) |
| Data bersih lowongan | `data/cleaned/` | ya (kecil) |
| Dataset dari anggota tim | `data/import/jobs/`, `data/import/products/` | tidak |
| Template dataset | `data/import/templates/` | ya |
| Laporan impor / optimasi | `logs/import/`, `logs/products_optimize_*.json` | tidak |
| Cadangan | `backups/` | tidak |
| Bundel distribusi | `dist/` | tidak |

## Membagikan database (pemilik data)

```powershell
python scripts\db_report.py                               # pastikan jumlah data yang akan dibagikan
python scripts\db_bundle.py export --kind products --note "katalog 20 Des 2026 setelah optimasi"
python scripts\db_bundle.py export --kind jobs
# hasil: dist\voicejob_products_<waktu>.zip dan dist\voicejob_jobs_<waktu>.zip -> unggah ke penyimpanan bersama tim
```

## Menerima database (anggota tim)

```powershell
git clone <url-repo> ; cd voicejob-ai
python -m venv .venv ; .\.venv\Scripts\Activate.ps1 ; python -m pip install -r requirements.txt
python scripts\init_db.py                                 # skema voicejob.db kosong
python scripts\db_bundle.py inspect --bundle E:\share\voicejob_products_20261220_190000.zip
#  -> checksum_ok: true, integrity: ok, schema_compatible: true
python scripts\db_bundle.py import --bundle E:\share\voicejob_products_20261220_190000.zip        # merge (aman)
python scripts\db_bundle.py import --bundle E:\share\voicejob_jobs_20261220_190000.zip
python scripts\db_report.py                               # jumlah produk/lowongan sesuai manifest
```

- `--mode merge` (default): menggabungkan ke database lokal lewat importer resmi (dedup identitas + URL, tidak menimpa
  data yang lebih baru). Database lokal dicadangkan dulu ke `backups/`.
- `--mode replace`: mengganti database lokal dengan isi bundel (setelah backup). Pakai saat memulai dari nol.
- Bundel dengan checksum salah, integritas rusak, atau skema tidak kompatibel **ditolak** (`--force` hanya untuk
  keadaan darurat yang dipahami).

## Versi skema

Kompatibilitas diperiksa dengan membandingkan kolom tabel utama bundel terhadap `database/products.sql` /
`src/database/schema.sql`. Perubahan skema harus melalui: backup → migrasi aman (tambah kolom/indeks, tanpa hapus) →
perbarui file skema → tes (`pytest`) → catat di README. Jangan mengubah database utama secara manual.

## Cadangan

```powershell
python scripts\backup_db.py --keep 10                      # voicejob.db (+ salinan config/)
python -c "from src.database.maintenance import backup_sqlite; from src.config import get_path; print(backup_sqlite(get_path('products_database')))"
python scripts\backup_db.py --restore backups\voicejob_YYYYMMDD_HHMMSS.db
```

Semua skrip impor dan optimasi membuat cadangan otomatis sebelum menulis (`backups/*_before_*.db`).

## Optimasi ukuran katalog (sekali per rilis dataset)

```powershell
python scripts\optimize_products_db.py --dry-run           # lihat dampak
python scripts\optimize_products_db.py                     # backup -> klasifikasi ulang -> padatkan source_record -> indeks -> VACUUM
```

Baris tidak pernah dihapus; laporan sebelum/sesudah ada di `logs/products_optimize_<waktu>.json`.
