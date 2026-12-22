"""Impor atomik snapshot scraper tanpa menulis ke database sumber."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.config import PROJECT_ROOT
from src.products.normalization import normalize_product
from src.products.repository import open_readonly

SCHEMA = PROJECT_ROOT / "database" / "products.sql"


@dataclass
class ImportResult:
    read: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicate_url: int = 0
    rejected: int = 0
    without_category: int = 0
    skipped_existing: int = 0
    backup: Path | None = None
    total: int = 0


def _backup(target: Path, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"{target.stem}-{timestamp}-{uuid4().hex[:8]}.db"
    with closing(open_readonly(target)) as original, closing(sqlite3.connect(path)) as snapshot:
        original.backup(snapshot)
        if snapshot.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError(f"Cadangan produk gagal diperiksa: {path}")
    return path


def _upsert(connection: sqlite3.Connection, product: dict, *, update_existing: bool = True) -> str:
    identity = product["source_id"], product["source_product_id"]
    existing = connection.execute(
        "SELECT * FROM products WHERE source_id = ? AND source_product_id = ?", identity
    ).fetchone()
    if existing:
        if not update_existing:
            return "skipped_existing"
        if all(existing[column] == value for column, value in product.items()):
            return "unchanged"
        old_time = existing["scraped_at"]
        new_time = product["scraped_at"]
        if _timestamp(new_time) < _timestamp(old_time):
            return "unchanged"
    owner = connection.execute(
        "SELECT source_id, source_product_id FROM products WHERE canonical_url = ?",
        (product["canonical_url"],),
    ).fetchone()
    if owner and tuple(owner) != identity:
        return "duplicate_url" if update_existing else "skipped_existing"
    columns = tuple(product)
    placeholders = ", ".join(f":{column}" for column in columns)
    assignments = ", ".join(f"{column} = excluded.{column}" for column in columns[2:])
    connection.execute(
        f"""INSERT INTO products ({', '.join(columns)}) VALUES ({placeholders})
            ON CONFLICT(source_id, source_product_id) DO UPDATE SET {assignments}""",
        product,
    )
    return "updated" if existing else "inserted"


def _timestamp(value: str | None) -> datetime:
    if value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.min.replace(tzinfo=timezone.utc)


def import_snapshot(source: Path, target: Path, backup_dir: Path | None = None, *, update_existing: bool = True) -> ImportResult:
    source, target = source.resolve(), target.resolve()
    if source == target or (target.is_file() and source.is_file() and source.samefile(target)):
        raise ValueError("Database sumber dan tujuan harus berbeda.")
    result = ImportResult()
    with closing(open_readonly(source)) as original:
        columns = {row["name"] for row in original.execute("PRAGMA table_info(products)")}
        if not {"product_name", "source_id"} <= columns:
            raise ValueError("Skema sumber tidak memiliki tabel products dengan product_name dan source_id.")
        rows = original.execute("SELECT * FROM products ORDER BY source_id, product_name")
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(target, timeout=30)) as destination, destination:
            destination.row_factory = sqlite3.Row
            destination.execute("BEGIN IMMEDIATE")
            tables = {row[0] for row in destination.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if tables - {"products"}:
                raise ValueError("Database tujuan harus khusus produk VoiceJob AI.")
            if tables:
                result.backup = _backup(target, backup_dir or target.parent / "backups")
            destination.execute(SCHEMA.read_text(encoding="utf-8"))
            destination.execute("CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)")
            for row in rows:
                result.read += 1
                product = normalize_product(dict(row))
                if product is None:
                    result.rejected += 1
                    continue
                result.without_category += product["category"] is None
                status = _upsert(destination, product, update_existing=update_existing)
                setattr(result, status, getattr(result, status) + 1)
            result.total = destination.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    return result
