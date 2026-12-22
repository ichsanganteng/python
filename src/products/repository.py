"""Akses produk lokal terpisah dari SQLite lowongan."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path


def open_readonly(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    connection.row_factory = sqlite3.Row
    return connection


class ProductRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def for_categories(self, categories: set[str]) -> list[dict]:
        if not categories or not self.path.is_file():
            return []
        placeholders = ",".join("?" for _ in categories)
        with closing(open_readonly(self.path)) as connection:
            rows = connection.execute(
                f"""SELECT source_id, source_product_id, product_name, marketplace, category, brand, price, currency,
                           description, specifications, product_url, image_url, scraped_at
                    FROM products WHERE category IN ({placeholders})""",
                sorted(categories),
            )
            return [dict(row) for row in rows]
