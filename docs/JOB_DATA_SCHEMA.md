# Skema Dataset Lowongan (impor anggota tim)

Dokumen ini menjelaskan format file yang diterima `scripts/import_jobs.py` dan bagaimana setiap kolom
dipetakan ke tabel `jobs` di `data/voicejob.db` (skema aktual: `src/database/schema.sql`).

## Format file

| Format | Catatan |
|---|---|
| `.csv` | UTF-8 (BOM diperbolehkan), baris pertama header, pemisah koma, nilai bertanda kutip bila memuat koma. |
| `.json` | Daftar objek, atau objek dengan kunci `jobs` / `data` / `items` / `rows` berisi daftar objek. |
| `.jsonl` | Satu objek JSON per baris. |
| `.xlsx` | Lembar pertama, baris pertama header. |

Nama kolom tidak peka huruf besar/kecil dan spasi di tepi diabaikan. Nilai kosong dianggap tidak ada.

Template siap pakai: `data/import/templates/jobs_template.csv` dan `jobs_template.json`.
Simpan file dataset di `data/import/jobs/` (folder ini tidak masuk Git).

## Kolom

| Kolom | Wajib | Tipe / format | Dipetakan ke | Catatan |
|---|---|---|---|---|
| `job_title` | **ya** | teks ≥ 2 karakter | `jobs.job_title` | HTML dibersihkan. |
| `job_url` | **ya** | URL `http://` atau `https://` | `jobs.job_url` (UNIQUE) | Kunci deduplikasi. URL yang sudah ada akan **diperbarui**, bukan digandakan. |
| `job_id` | tidak | teks | `jobs.job_id` (PK) | Bila kosong: `<source>-<sha1(url)[:16]>`. |
| `company_name` | tidak | teks | `jobs.company_name` | |
| `company_industry` | tidak | teks | `jobs.company_industry` | |
| `category` | tidak | teks | `jobs.category` | Bila kosong, kategori diinferensi dari judul/deskripsi (`infer_category`). |
| `location` | tidak | teks bebas, mis. `Bandung, Jawa Barat` | `jobs.city`, `jobs.province` | Dinormalisasi ke 38 provinsi/kota Indonesia (`location_normalizer`). |
| `city` / `province` | tidak | teks | `jobs.city` / `jobs.province` | Dipakai bila `location` kosong atau tidak dikenali. |
| `country` | tidak | teks | `jobs.country` | Default `Indonesia`. Lokasi di luar Indonesia **ditolak** cleaner (kecuali remote global). |
| `job_type` | tidak | `Full-time`, `Part-time`, `Internship`, `Freelance`, `Contract`, `Temporary` (variasi dinormalisasi) | `jobs.job_type` | |
| `work_mode` | tidak | `Remote`, `Hybrid`, `On-site` | `jobs.work_mode` | Juga diinferensi dari teks. |
| `education_level` | tidak | `SMA`, `SMK`, `D3`, `D4`, `S1`, `S2`, `S3` | `jobs.education_level` | |
| `experience_level` | tidak | `Fresh graduate`, `Entry level`, `Junior`, `Mid level`, `Senior`, `Manager` | `jobs.experience_level` | |
| `years_of_experience` | tidak | angka | `jobs.years_of_experience` | Negatif ditolak. |
| `required_skills` | tidak | teks dipisah `;` `,` `\|`, atau array JSON | `jobs.required_skills` (JSON array) | Skill tambahan juga diekstrak dari deskripsi/kualifikasi. |
| `salary_min` / `salary_max` | tidak | angka Rupiah per periode, atau teks (`Rp 5.000.000`, `5 juta`) | `jobs.salary_min` / `jobs.salary_max` | Diparse `salary_parser`; negatif ditolak. |
| `salary_period` | tidak | `month`, `year`, `day`, `hour` | `jobs.salary_period` | Default `month` bila gaji ada. |
| `currency` | tidak | kode 3 huruf | `jobs.currency` | Default `IDR`. |
| `job_description` | tidak | teks (HTML dibersihkan) | `jobs.job_description` | Dipakai analisis kebutuhan produk. |
| `qualifications` | tidak | teks | `jobs.qualifications` | Dipakai analisis kebutuhan produk. |
| `benefits` | tidak | teks | `jobs.benefits` | |
| `posted_date` | tidak | `YYYY-MM-DD` (format lain yang dikenali `parse_date` diterima) | `jobs.posted_date` | Format tidak dikenali → baris ditolak. |
| `expired_date` | tidak | `YYYY-MM-DD` | `jobs.expired_date` | Lewat tanggal → ditandai kedaluwarsa (tidak dihapus). |
| `source` | tidak | kode huruf kecil | `jobs.source` (FK `job_sources`) | Default dari argumen `--source`. Sumber baru didaftarkan otomatis ke `job_sources`. |
| `search_keyword` | tidak | teks | `jobs.search_keyword` | Default `import`. |
| `scraped_at` | tidak | ISO 8601 | `jobs.scraped_at` | Default waktu impor. |

Kolom yang tidak dikenal diabaikan. Kolom `data_mode` selalu diisi `offline` untuk data impor.

## Proses cleaning dan normalisasi

Importer memakai `clean_records()` yang sama dengan scraper (`src/scraper/data_cleaner.py`):

1. Validasi judul dan URL; pembersihan HTML dan spasi.
2. Normalisasi lokasi Indonesia (provinsi/kota, alias seperti Jaksel/Jogja), filter lokasi luar negeri.
3. Parsing gaji (angka/teks/rentang), periode, mata uang.
4. Normalisasi jenis kerja, mode kerja, pendidikan, pengalaman, tahun pengalaman.
5. Ekstraksi skill dari kolom skill + deskripsi + kualifikasi (kamus skill).
6. Penandaan kedaluwarsa (`expired_date` lewat atau posting > 180 hari).
7. Deduplikasi dalam file berdasarkan URL dan fingerprint (judul + perusahaan + kota).

## Perintah

```powershell
# validasi saja (tidak menulis apa pun; laporan di logs\import\jobs_import_<waktu>_dryrun.json)
python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a --dry-run

# impor (backup otomatis ke backups\voicejob_before_import_<waktu>.db)
python scripts\import_jobs.py --file data\import\jobs\lowongan_tim_a.csv --source tim_a

# periksa hasil
python scripts\db_report.py
```

Laporan impor memuat: baris dibaca, lolos validasi, ditolak validasi (dengan alasan per baris), ditolak cleaner,
duplikat, baris bersih, ditambahkan, diperbarui, total di database, lokasi backup, dan kelengkapan kolom (%).
