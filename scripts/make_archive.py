"""Membuat arsip pengumpulan Kelompok_XX_Project_AI.zip sesuai ketentuan PDF.

Mengecualikan: .venv, models (model Whisper ratusan MB), .env (credential), logs/*.log, __pycache__,
.pytest_cache, .git. Menyertakan dataset raw/cleaned, database SQLite, docs, source code, tests.
Memperingatkan bila folder data/test_audio melebihi 50 MB (batas sampel data uji pada PDF).

Contoh: python scripts/make_archive.py --kelompok 03
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {".venv", "models", "__pycache__", ".pytest_cache", ".git", ".idea", ".vscode", "tmp", "backups"}
EXCLUDE_FILES = {".env"}
EXCLUDE_SUFFIXES = {".log", ".pyc", ".db-wal", ".db-shm"}
AUDIO_LIMIT_MB = 50


def should_skip(path: Path) -> bool:
    if any(part in EXCLUDE_DIRS for part in path.relative_to(ROOT).parts):
        return True
    if path.name in EXCLUDE_FILES or path.suffix in EXCLUDE_SUFFIXES:
        return True
    return path.name.startswith("Kelompok_") and path.suffix == ".zip"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kelompok", default="XX", help="Nomor kelompok, misalnya 03")
    parser.add_argument("--output", default=None, help="Folder tujuan (default: folder induk proyek)")
    args = parser.parse_args()
    out_dir = Path(args.output) if args.output else ROOT.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"Kelompok_{args.kelompok}_Project_AI.zip"
    top = f"Kelompok_{args.kelompok}_Project_AI"

    audio_dir = ROOT / "data" / "test_audio"
    audio_mb = sum(p.stat().st_size for p in audio_dir.rglob("*") if p.is_file()) / (1024 * 1024) if audio_dir.exists() else 0
    if audio_mb > AUDIO_LIMIT_MB:
        print(f"[PERINGATAN] data/test_audio = {audio_mb:.1f} MB melebihi batas {AUDIO_LIMIT_MB} MB. "
              "Unggah audio ke Google Drive dan cantumkan tautannya di README/laporan.")

    count = 0
    total = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file() or should_skip(path):
                continue
            arcname = f"{top}/{path.relative_to(ROOT).as_posix()}"
            zf.write(path, arcname)
            count += 1
            total += path.stat().st_size
        # penanda folder kosong yang dibutuhkan aplikasi
        existing = set(zf.namelist())
        for folder in ("models", "logs"):
            name = f"{top}/{folder}/.gitkeep"
            if name not in existing:
                zf.writestr(name, "")
    print(f"Arsip dibuat: {zip_path}")
    print(f"File: {count} | ukuran asli {total / (1024 * 1024):.1f} MB | ukuran zip {zip_path.stat().st_size / (1024 * 1024):.1f} MB")
    print("Dikecualikan: .venv, models/ (model diunduh ulang oleh install.bat), .env, logs/*.log, cache.")
    if not (ROOT / ".git").exists():
        print("[CATATAN] Repositori Git belum ada; PDF meminta tautan GitHub/GitLab dan log kontribusi commit tiap anggota.")
    sys.exit(0)


if __name__ == "__main__":
    main()
