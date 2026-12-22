"""Bridge read-only dari SQLite Tech Scraper V4.x ke format snapshot VoiceJob AI.

Bridge ini tidak mengubah database sumber. Ia membuat snapshot sementara dengan
kolom kompatibel importer VoiceJob AI, lalu menyerahkannya ke import_snapshot().
"""
from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Any

from src.products.importer import ImportResult, import_snapshot

_REQUIRED = {"product_name", "source_website"}
_SELECT = (
    "product_id", "product_name", "brand", "model", "category", "subcategory",
    "price", "currency", "seller", "source_website", "source_type", "product_url",
    "image_url", "rating", "review_count", "sold_count", "availability",
    "specifications", "scraped_at", "description", "seller_name", "marketplace", "keyword_used", "attributes",
)


def _source_columns(connection: sqlite3.Connection) -> set[str]:
    return {str(row[1]) for row in connection.execute("PRAGMA table_info(products)")}


def _map_row(row: dict[str, Any]) -> dict[str, Any] | None:
    name = str(row.get("product_name") or "").strip()
    source = str(row.get("source_website") or "").strip()
    if not name or not source:
        return None
    product_id = str(row.get("product_id") or "").strip()
    url = str(row.get("product_url") or "").strip()
    # Identitas stabil lintas snapshot: ID asli jika ada, URL sebagai fallback.
    source_product_id = product_id or url
    if not source_product_id:
        return None
    return {
        "source_id": source.casefold(),
        "source_product_id": source_product_id,
        "product_name": name,
        "marketplace": str(row.get("marketplace") or source).strip(),
        "category": row.get("category"),
        "subcategory": row.get("subcategory"),
        "brand": row.get("brand"),
        "price": row.get("price"),
        "currency": row.get("currency"),
        "description": row.get("description"),
        "specifications": row.get("specifications"),
        "product_url": url or None,
        "normalized_url": None,
        "image_url": row.get("image_url"),
        "scraped_at": row.get("scraped_at"),
        "seller_name": row.get("seller_name") or row.get("seller"),
        "keyword_used": row.get("keyword_used"),
        "attributes": row.get("attributes"),
        "product_id": product_id or None,
    }


def import_tech_scraper_snapshot(
    source_db: Path,
    target_db: Path,
    *,
    backup_dir: Path | None = None,
) -> ImportResult:
    """Impor tabel products Tech Scraper V4.x secara aman ke katalog VoiceJob AI."""
    source_db, target_db = Path(source_db).resolve(), Path(target_db).resolve()
    if not source_db.is_file():
        raise FileNotFoundError(f"Database scraper tidak ditemukan: {source_db}")
    if source_db == target_db:
        raise ValueError("Database sumber dan tujuan tidak boleh sama.")

    with closing(sqlite3.connect(source_db.as_uri() + "?mode=ro", uri=True)) as source:
        source.row_factory = sqlite3.Row
        columns = _source_columns(source)
        missing = _REQUIRED - columns
        if missing:
            raise ValueError(f"Skema products Tech Scraper tidak lengkap: {sorted(missing)}")
        available = [column for column in _SELECT if column in columns]
        rows = source.execute(f"SELECT {', '.join(available)} FROM products")

        # Snapshot schema perantara mengikuti kontrak importer VoiceJob AI.
        with tempfile.TemporaryDirectory(prefix="voicejob-tech-scraper-") as temp_dir:
            snapshot = Path(temp_dir) / "products_snapshot.db"
            with closing(sqlite3.connect(snapshot)) as staging:
                staging.execute("""
                    CREATE TABLE products (
                        source_id TEXT, source_product_id TEXT, product_name TEXT,
                        marketplace TEXT, category TEXT, subcategory TEXT, brand TEXT, price REAL,
                        currency TEXT, description TEXT, specifications TEXT,
                        product_url TEXT, normalized_url TEXT, image_url TEXT, scraped_at TEXT,
                        seller_name TEXT, keyword_used TEXT, attributes TEXT, product_id TEXT
                    )
                """)
                batch = []
                for raw in rows:
                    mapped = _map_row(dict(raw))
                    if mapped:
                        batch.append(tuple(mapped.values()))
                staging.executemany(
                    "INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch
                )
                staging.commit()
            return import_snapshot(snapshot, target_db, backup_dir=backup_dir, apply_taxonomy=True)
