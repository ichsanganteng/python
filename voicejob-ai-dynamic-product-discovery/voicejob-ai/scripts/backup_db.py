"""Backup dan pemulihan database SQLite VoiceJob AI (API backup SQLite: konsisten walau aplikasi sedang berjalan).

Contoh:
    python scripts/backup_db.py                       # backups/voicejob_YYYYMMDD_HHMMSS.db (+ salinan config/)
    python scripts/backup_db.py --keep 10             # simpan 10 backup terbaru, hapus yang lebih lama
    python scripts/backup_db.py --restore backups/voicejob_20261218_130000.db
Pemulihan selalu membuat backup database aktif terlebih dahulu; tidak ada data yang dihapus tanpa salinan.
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import PROJECT_ROOT, get_path  # noqa: E402

BACKUP_DIR = PROJECT_ROOT / "backups"


def backup(db_path: Path, out_dir: Path = BACKUP_DIR, with_config: bool = True) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = out_dir / f"{db_path.stem}_{stamp}.db"
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(target))
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    if with_config:
        cfg_dir = out_dir / f"config_{stamp}"
        shutil.copytree(PROJECT_ROOT / "config", cfg_dir, dirs_exist_ok=True)
        env = PROJECT_ROOT / ".env.example"
        if env.exists():
            shutil.copy2(env, cfg_dir / ".env.example")
    return target


def prune(out_dir: Path, keep: int) -> list[Path]:
    files = sorted(out_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = []
    for old in files[keep:]:
        old.unlink()
        removed.append(old)
        cfg = out_dir / ("config_" + old.stem.split("_", 1)[1])
        if cfg.exists():
            shutil.rmtree(cfg, ignore_errors=True)
    return removed


def restore(source: Path, db_path: Path) -> Path:
    if not source.exists():
        raise FileNotFoundError(source)
    check = sqlite3.connect(str(source))
    ok = check.execute("PRAGMA integrity_check").fetchone()[0]
    check.close()
    if ok != "ok":
        raise RuntimeError(f"Backup rusak (integrity_check = {ok}); pemulihan dibatalkan.")
    safety = backup(db_path) if db_path.exists() else None
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(db_path))
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    print(f"Database dipulihkan dari {source}" + (f" (salinan sebelum pemulihan: {safety})" if safety else ""))
    return db_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Backup / restore SQLite VoiceJob AI")
    parser.add_argument("--keep", type=int, default=None, help="Jumlah backup terbaru yang disimpan")
    parser.add_argument("--restore", default=None, help="Path file backup .db yang dipulihkan")
    parser.add_argument("--out", default=None, help="Folder tujuan backup (default: backups/)")
    args = parser.parse_args()
    db_path = get_path("database")
    out_dir = Path(args.out) if args.out else BACKUP_DIR
    if args.restore:
        restore(Path(args.restore), db_path)
        return
    if not db_path.exists():
        print(f"Database belum ada: {db_path}")
        return
    target = backup(db_path, out_dir)
    print(f"Backup dibuat: {target} ({target.stat().st_size / 1024:.0f} KB)")
    if args.keep:
        removed = prune(out_dir, args.keep)
        if removed:
            print("Backup lama dihapus:", ", ".join(p.name for p in removed))


if __name__ == "__main__":
    main()
