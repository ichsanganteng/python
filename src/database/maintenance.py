"""Pemeliharaan SQLite: cadangan konsisten (API backup), sidik jari skema, dan laporan ukuran/jumlah data."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT, get_path


def backup_sqlite(db_path: Path, out_dir: Path | None = None, prefix: str | None = None) -> Path:
    """Salin database dengan API backup SQLite (aman walau aplikasi berjalan) dan periksa integritasnya."""
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(f"Database tidak ditemukan: {db_path}")
    out_dir = Path(out_dir or get_path("backup_dir"))
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = out_dir / f"{prefix or db_path.stem}_{stamp}.db"
    counter = 1
    while True:
        try:
            target.open("xb").close()
            break
        except FileExistsError:
            counter += 1
            target = out_dir / f"{prefix or db_path.stem}_{stamp}_{counter}.db"
    try:
        with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as source, \
                closing(sqlite3.connect(target)) as snapshot:
            source.backup(snapshot)
            if snapshot.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError(f"Cadangan gagal diperiksa: {target}")
    except (OSError, sqlite3.Error):
        target.unlink(missing_ok=True)
        raise
    return target


def schema_fingerprint(db_path: Path) -> dict[str, list[str]]:
    """Peta tabel -> daftar kolom (urut) untuk memeriksa kompatibilitas skema antar anggota tim."""
    with closing(sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: [str(r[1]) for r in conn.execute(f"PRAGMA table_info({t})")] for t in tables}


def table_counts(db_path: Path) -> dict[str, int]:
    with closing(sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}


def _size(path: Path) -> int:
    return path.stat().st_size if path.is_file() else 0


def products_summary(db_path: Path) -> dict[str, Any]:
    if not Path(db_path).is_file():
        return {"exists": False, "path": str(db_path)}
    with closing(sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        total = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        by_category = {str(r[0]): int(r[1]) for r in conn.execute(
            "SELECT COALESCE(category, 'tanpa_kategori'), COUNT(*) FROM products GROUP BY category ORDER BY COUNT(*) DESC")}
        by_source = {str(r[0]): int(r[1]) for r in conn.execute(
            "SELECT source_id, COUNT(*) FROM products GROUP BY source_id ORDER BY COUNT(*) DESC")}
        last = conn.execute("SELECT MIN(scraped_at), MAX(scraped_at) FROM products").fetchone()
        nulls = {col: int(conn.execute(f"SELECT COUNT(*) FROM products WHERE {col} IS NULL").fetchone()[0])
                 for col in ("price", "image_url", "description", "specifications", "category")}
        source_record_bytes = int(conn.execute("SELECT COALESCE(SUM(LENGTH(source_record)), 0) FROM products").fetchone()[0])
        page_size = conn.execute("PRAGMA page_size").fetchone()[0]
        page_count = conn.execute("PRAGMA page_count").fetchone()[0]
        freelist = conn.execute("PRAGMA freelist_count").fetchone()[0]
        indexes = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'products'")]
    return {"exists": True, "path": str(db_path), "size_bytes": _size(Path(db_path)), "rows": int(total),
            "by_category": by_category, "by_source": by_source, "scraped_at_min": last[0], "scraped_at_max": last[1],
            "null_counts": nulls, "source_record_bytes": source_record_bytes,
            "page_size": page_size, "page_count": page_count, "freelist_count": freelist, "indexes": indexes}


def jobs_summary(db_path: Path) -> dict[str, Any]:
    if not Path(db_path).is_file():
        return {"exists": False, "path": str(db_path)}
    counts = table_counts(db_path)
    with closing(sqlite3.connect(f"file:{Path(db_path).resolve().as_posix()}?mode=ro", uri=True)) as conn:
        by_source = {str(r[0]): int(r[1]) for r in conn.execute("SELECT source, COUNT(*) FROM jobs GROUP BY source")} \
            if "jobs" in counts else {}
        by_mode = {str(r[0]): int(r[1]) for r in conn.execute("SELECT data_mode, COUNT(*) FROM jobs GROUP BY data_mode")} \
            if "jobs" in counts else {}
        last = conn.execute("SELECT MAX(scraped_at) FROM jobs").fetchone()[0] if "jobs" in counts else None
    return {"exists": True, "path": str(db_path), "size_bytes": _size(Path(db_path)), "tables": counts,
            "jobs_by_source": by_source, "jobs_by_data_mode": by_mode, "last_scraped_at": last}


def database_report() -> dict[str, Any]:
    """Ringkasan kedua database, cache live, folder impor, dan cadangan (untuk scripts/db_report.py)."""
    products_db = get_path("products_database")
    jobs_db = get_path("database")
    backup_dir = get_path("backup_dir")
    cache_path = get_path("live_cache_dir") / "live_products_cache.db"
    import_dir = get_path("import_dir")
    backups = sorted(backup_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)[:10]
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "project_root": str(PROJECT_ROOT),
        "jobs_database": jobs_summary(jobs_db),
        "products_database": products_summary(products_db),
        "live_cache": {"path": str(cache_path), "exists": cache_path.is_file(), "size_bytes": _size(cache_path)},
        "import_dir": {"path": str(import_dir),
                       "jobs_files": sorted(p.name for p in (import_dir / "jobs").glob("*") if p.is_file() and not p.name.startswith(".")),
                       "products_files": sorted(p.name for p in (import_dir / "products").glob("*") if p.is_file() and not p.name.startswith("."))},
        "backups": [{"file": p.name, "size_bytes": p.stat().st_size,
                     "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")} for p in backups],
    }
