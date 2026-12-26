"""Akses produk lokal terpisah dari SQLite lowongan."""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path

from src.products.categories import load_categories, padded, words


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
        config = load_categories()
        categories = set().union(*(config.descendants(code) or {code} for code in categories))
        placeholders = ",".join("?" for _ in categories)
        with closing(open_readonly(self.path)) as connection:
            rows = connection.execute(
                f"""SELECT source_id, source_product_id, product_name, marketplace, category, brand, price, currency,
                           description, specifications, product_url, image_url, scraped_at, source_record
                    FROM products WHERE category IN ({placeholders})""",
                sorted(categories),
            )
            return [dict(row) for row in rows]

    def uncategorized_for_recommendation(self, categories: set[str]) -> list[dict]:
        """Find candidates with function terms in titles when a normalized category is absent."""
        config = load_categories()
        terms = {words(term) for code in categories if (category := config.get(code)) for term in category.name_terms}
        if not terms or not self.path.is_file():
            return []
        pattern = re.compile(r" (?:%s)(?= )" % "|".join(re.escape(term) for term in sorted(terms) if term))
        known_codes = tuple(config.categories)
        products = []
        with closing(open_readonly(self.path)) as connection:
            rows = connection.execute(f"""
                SELECT source_id, source_product_id, product_name, marketplace, category, brand, price, currency,
                       description, specifications, product_url, image_url, scraped_at, source_record
                FROM products WHERE category IS NULL OR category NOT IN ({','.join('?' for _ in known_codes)})
            """, known_codes)
            for row in rows:
                if pattern.search(padded(row["product_name"])):
                    products.append(dict(row))
        return products

    def search(self, category: str | None = None, query: str = "", *, limit: int = 100,
               include_uncategorized: bool = False, match_all_words: bool = False) -> list[dict]:
        if not self.path.is_file():
            return []
        filters = []
        params = []
        if category is not None:
            codes = sorted(load_categories().descendants(category) or {category})
            filters.append(f"category IN ({','.join('?' for _ in codes)})")
            params.extend(codes)
        if query.strip():
            terms = query.split() if match_all_words else [query.strip()]
            filters.extend(["instr(lower(product_name || ' ' || coalesce(brand, '')), lower(?)) > 0"] * len(terms))
            params.extend(terms)
        elif category is None and not include_uncategorized:
            filters.append("category IS NOT NULL")
        where = "WHERE " + " AND ".join(filters) if filters else ""
        with closing(open_readonly(self.path)) as connection:
            rows = connection.execute(
                f"""SELECT product_name, brand, category, price, currency, marketplace, scraped_at, product_url
                    FROM products {where}
                    ORDER BY scraped_at DESC, source_id, source_product_id LIMIT ?""",
                (*params, limit),
            )
            return [dict(row) for row in rows]

    def category_counts(self) -> dict[str | None, int]:
        if not self.path.is_file():
            return {}
        with closing(open_readonly(self.path)) as connection:
            return dict(connection.execute("SELECT category, COUNT(*) FROM products GROUP BY category"))

    def unmapped_sources(self) -> list[dict]:
        if not self.path.is_file():
            return []
        with closing(open_readonly(self.path)) as connection:
            rows = connection.execute("""
                WITH records AS (
                    SELECT CASE WHEN json_valid(source_record) THEN source_record ELSE '{}' END AS record
                    FROM products WHERE category IS NULL
                ), labels AS (
                    SELECT COALESCE(json_extract(record, '$.source_category'), json_extract(record, '$.category'),
                                    json_extract(record, '$.category_id'), '') AS source_category,
                           COALESCE(json_extract(record, '$.source_subcategory'), json_extract(record, '$.subcategory'),
                                    json_extract(record, '$.subcategory_id'), '') AS source_subcategory
                    FROM records
                )
                SELECT source_category, source_subcategory, COUNT(*) AS rows
                FROM labels WHERE source_category <> '' OR source_subcategory <> ''
                GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2
            """)
            return [dict(row) for row in rows]

    def category_stats(self) -> list[dict]:
        config = load_categories()
        counts = self.category_counts()
        return [
            {"Kategori": config.path_label(code), "Kode": code, "Induk": category.parent or "",
             "Produk langsung": counts.get(code, 0),
             "Produk dalam hierarki": sum(counts.get(child, 0) for child in config.descendants(code)),
             "Status": "Lama / dilindungi" if category.legacy else "Aktif" if config.is_active(code) else "Nonaktif"}
            for code, category in config.categories.items()
        ] + [
            {"Kategori": config.label(code), "Kode": code or "", "Induk": "", "Produk langsung": count,
             "Produk dalam hierarki": count, "Status": "Tersimpan"}
            for code, count in counts.items() if code not in config.categories
        ]
