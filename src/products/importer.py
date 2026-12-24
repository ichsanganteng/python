"""Impor atomik snapshot scraper tanpa menulis ke database sumber."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.config import PROJECT_ROOT
from src.products.categories import load_categories
from src.products.classification import map_product_category
from src.products.normalization import normalize_product, product_source_record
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
        source = product_source_record(existing["source_record"])
        source.update({key: value for key, value in product_source_record(product["source_record"]).items()
                       if value not in (None, "")})
        product = {key: existing[key] if value is None else value for key, value in product.items()}
        product["category"] = existing["category"]
        product["source_record"] = json.dumps(source, ensure_ascii=False, sort_keys=True, default=str) if source else existing["source_record"]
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
        return "duplicate_url"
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


def import_snapshot(source: Path, target: Path, backup_dir: Path | None = None, *, update_existing: bool = True,
                    preclassified: bool = False, apply_taxonomy: bool = False) -> ImportResult:
    source, target = source.resolve(), target.resolve()
    if source == target or (target.is_file() and source.is_file() and source.samefile(target)):
        raise ValueError("Database sumber dan tujuan harus berbeda.")
    result = ImportResult()
    config = load_categories()
    with closing(open_readonly(source)) as original:
        columns = {row["name"] for row in original.execute("PRAGMA table_info(products)")}
        if not {"product_name", "source_id"} <= columns:
            raise ValueError("Skema sumber tidak memiliki tabel products dengan product_name dan source_id.")
        normalized_snapshot = {"source_record", "canonical_url", "category"} <= columns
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
                raw = dict(row)
                if apply_taxonomy:
                    mapping = map_product_category(raw, config=config)
                    raw.update(mapped_category=mapping.code, mapping_reason=mapping.reason)
                if normalized_snapshot:
                    raw["mapped_category"] = raw["category"]
                if preclassified or apply_taxonomy or normalized_snapshot:
                    product = normalize_product(raw, preclassified=True)
                else:
                    product = normalize_product(raw)
                if product is None:
                    result.rejected += 1
                    continue
                if normalized_snapshot:
                    product["source_record"] = raw["source_record"]
                result.without_category += product["category"] is None
                status = _upsert(destination, product, update_existing=update_existing)
                setattr(result, status, getattr(result, status) + 1)
            result.total = destination.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    return result
