"""Optimasi katalog produk SQLite tanpa menghapus data produk.

Langkah (semua setelah backup):
1. Klasifikasi ulang kolom `category` dengan aturan terbaru (config/product_categories.yaml). Baris tidak dihapus;
   produk yang ternyata bukan perangkat kerja (detektor asap, DVR, capture card) menjadi tanpa kategori.
2. Pemadatan `source_record`: JSON lengkap yang menyalin semua kolom diganti JSON ringkas berisi hanya field
   sumber yang tidak ada di kolom tabel (kategori sumber, id sumber, normalized_url, dst.).
3. Pelaporan duplikat identitas/URL (skema sudah menjamin unik: PRIMARY KEY dan canonical_url UNIQUE).
4. Indeks sesuai pola query aktual (kategori; scraped_at untuk halaman katalog).
5. VACUUM (opsional) untuk mengembalikan ruang ke sistem berkas.
Laporan sebelum/sesudah disimpan sebagai JSON; jumlah baris dan himpunan kunci utama harus identik.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import get_path
from src.database.maintenance import backup_sqlite, products_summary
from src.products.categories import load_categories
from src.products.normalization import product_category
from src.utils.time_utils import iso_now

PRODUCT_COLUMNS = {"source_id", "source_product_id", "product_name", "marketplace", "category", "brand", "price",
                   "currency", "description", "specifications", "product_url", "canonical_url", "image_url", "scraped_at",
                   "source_record"}
SOURCE_CATEGORY_KEYS = ("subcategory", "subcategory_id", "category", "category_id")


@dataclass
class OptimizeReport:
    database: str
    dry_run: bool
    started_at: str
    finished_at: str = ""
    backup: str | None = None
    before: dict[str, Any] = field(default_factory=dict)
    after: dict[str, Any] = field(default_factory=dict)
    reclassified: int = 0
    reclassified_transitions: dict[str, int] = field(default_factory=dict)
    compacted_source_records: int = 0
    source_record_bytes_saved: int = 0
    duplicate_identity_groups: int = 0
    duplicate_url_groups: int = 0
    similar_listing_groups: int = 0
    indexes_added: list[str] = field(default_factory=list)
    vacuumed: bool = False
    rows_consistent: bool = True
    report_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


PRESERVED_SOURCE_KEYS = ("category", "subcategory", "category_id", "subcategory_id", "product_id")


def _source_fields(record_json: str | None) -> dict[str, Any]:
    """Field sumber dari source_record; kunci yang sudah dipadatkan (source_<kunci>) dikembalikan ke nama aslinya."""
    try:
        data = json.loads(record_json or "{}")
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    for key in PRESERVED_SOURCE_KEYS:
        if key not in data and f"source_{key}" in data:
            data[key] = data[f"source_{key}"]
    return data


def reclassify(conn: sqlite3.Connection, *, apply: bool) -> tuple[int, dict[str, int]]:
    changed = 0
    transitions: dict[str, int] = {}
    rows = conn.execute("SELECT source_id, source_product_id, product_name, category, source_record FROM products").fetchall()
    updates = []
    config = load_categories()
    for source_id, source_product_id, name, current, record_json in rows:
        fields = _source_fields(record_json)
        category = config.get(current)
        if (category and not category.legacy) or fields.get("mapping_reason"):
            continue
        new_category = product_category(name or "", *(fields.get(key) for key in SOURCE_CATEGORY_KEYS), config=config)
        if new_category != current:
            changed += 1
            key = f"{current or 'tanpa_kategori'} -> {new_category or 'tanpa_kategori'}"
            transitions[key] = transitions.get(key, 0) + 1
            updates.append((new_category, source_id, source_product_id))
    if apply and updates:
        conn.executemany("UPDATE products SET category = ? WHERE source_id = ? AND source_product_id = ?", updates)
    return changed, transitions


def compact_source_records(conn: sqlite3.Connection, *, apply: bool) -> tuple[int, int]:
    """Simpan hanya field sumber yang tidak terwakili kolom tabel. Mengembalikan (baris diubah, byte dihemat)."""
    changed = 0
    saved = 0
    updates = []
    for source_id, source_product_id, record_json in conn.execute(
            "SELECT source_id, source_product_id, source_record FROM products"):
        fields = _source_fields(record_json)
        if not fields:
            continue
        if fields.get("_compact") == 1:
            continue  # sudah ringkas
        compact = {key: value for key, value in fields.items()
                   if key not in PRODUCT_COLUMNS and not key.startswith("source_") and value not in (None, "", [], {})}
        # Kategori/identitas versi sumber tetap disimpan (berbeda dari kolom category VoiceJob) untuk keterlacakan.
        for key in PRESERVED_SOURCE_KEYS:
            if fields.get(key) not in (None, "", [], {}):
                compact[f"source_{key}"] = fields[key]
        compact["_compact"] = 1
        new_json = json.dumps(compact, ensure_ascii=False, sort_keys=True, default=str)
        if new_json != record_json:
            changed += 1
            saved += max(0, len(record_json or "") - len(new_json))
            updates.append((new_json, source_id, source_product_id))
    if apply and updates:
        conn.executemany("UPDATE products SET source_record = ? WHERE source_id = ? AND source_product_id = ?", updates)
    return changed, saved


def duplicate_report(conn: sqlite3.Connection) -> tuple[int, int, int]:
    identity = conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM products GROUP BY source_id, source_product_id HAVING COUNT(*) > 1)").fetchone()[0]
    urls = conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM products WHERE canonical_url IS NOT NULL GROUP BY canonical_url HAVING COUNT(*) > 1)").fetchone()[0]
    similar = conn.execute(
        "SELECT COUNT(*) FROM (SELECT 1 FROM products GROUP BY lower(product_name), lower(marketplace), price HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    return int(identity), int(urls), int(similar)


def ensure_indexes(conn: sqlite3.Connection, *, apply: bool) -> list[str]:
    wanted = {
        "idx_products_category": "CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)",
        "idx_products_scraped_at": "CREATE INDEX IF NOT EXISTS idx_products_scraped_at ON products(scraped_at DESC)",
    }
    existing = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'products'")}
    added = [name for name in wanted if name not in existing]
    if apply:
        for name in added:
            conn.execute(wanted[name])
    return added


def optimize_products_db(db_path: Path | None = None, *, backup_dir: Path | None = None, do_reclassify: bool = True,
                         do_compact: bool = True, do_vacuum: bool = True, dry_run: bool = False,
                         report_dir: Path | None = None) -> OptimizeReport:
    db_path = Path(db_path or get_path("products_database"))
    report = OptimizeReport(database=str(db_path), dry_run=dry_run, started_at=iso_now())
    report.before = products_summary(db_path)
    if not report.before.get("exists"):
        raise FileNotFoundError(f"Database produk tidak ditemukan: {db_path}")
    apply = not dry_run
    if apply:
        report.backup = str(backup_sqlite(db_path, backup_dir, prefix="products_before_optimize"))
    with closing(sqlite3.connect(db_path, timeout=60)) as conn:
        keys_before = set(conn.execute("SELECT source_id, source_product_id FROM products").fetchall())
        conn.execute("BEGIN")
        try:
            if do_reclassify:
                report.reclassified, report.reclassified_transitions = reclassify(conn, apply=apply)
            if do_compact:
                report.compacted_source_records, report.source_record_bytes_saved = compact_source_records(conn, apply=apply)
            report.duplicate_identity_groups, report.duplicate_url_groups, report.similar_listing_groups = duplicate_report(conn)
            report.indexes_added = ensure_indexes(conn, apply=apply)
            keys_after = set(conn.execute("SELECT source_id, source_product_id FROM products").fetchall())
            report.rows_consistent = keys_before == keys_after
            if not report.rows_consistent:
                raise RuntimeError("Jumlah/identitas baris berubah selama optimasi; perubahan dibatalkan.")
            conn.execute("COMMIT" if apply else "ROLLBACK")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        if apply and do_vacuum:
            conn.execute("VACUUM")
            report.vacuumed = True
    report.after = products_summary(db_path)
    report.finished_at = iso_now()
    directory = Path(report_dir) if report_dir else get_path("logs_dir")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"products_optimize_{datetime.now().strftime('%Y%m%d_%H%M%S')}{'_dryrun' if dry_run else ''}.json"
    path.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    report.report_path = str(path)
    return report
