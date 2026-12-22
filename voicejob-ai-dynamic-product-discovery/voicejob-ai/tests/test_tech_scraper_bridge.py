from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from src.products.tech_scraper_bridge import import_tech_scraper_snapshot
from src.products.repository import ProductRepository


def test_imports_tech_scraper_v4_schema_without_modifying_source(tmp_path):
    source = tmp_path / "scraper.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("""CREATE TABLE products (
            product_id TEXT, product_name TEXT, brand TEXT, model TEXT, category TEXT,
            subcategory TEXT, price REAL, currency TEXT, seller TEXT, source_website TEXT,
            source_type TEXT, product_url TEXT, image_url TEXT, rating REAL,
            review_count INTEGER, sold_count INTEGER, availability TEXT,
            specifications TEXT, scraped_at TEXT
        )""")
        db.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
            ("p1", "Laptop Lenovo ThinkPad", "Lenovo", "T14", "Computing Devices",
             "Laptop", 15000000, "IDR", "Toko A", "tokopedia", "marketplace",
             "https://shop.example/p/1", "https://shop.example/i/1", 4.8, 10, 2,
             "available", '{"RAM":"16 GB"}', "2026-12-01T10:00:00+07:00"),
            ("p2", "Monitor IPS 24 inch", "AOC", "24G2", "Computing Devices",
             "Monitor", 2200000, "IDR", "Toko B", "bhinneka", "retailer",
             "https://shop.example/p/2", None, 4.5, 5, 1,
             "available", '{"Panel":"IPS"}', "2026-12-02T10:00:00+07:00"),
        ])
    before = source.read_bytes()
    target = tmp_path / "voicejob-products.db"
    result = import_tech_scraper_snapshot(source, target)
    assert result.read == 2
    assert result.inserted == 2
    assert source.read_bytes() == before
    products = ProductRepository(target).for_categories({"laptop", "monitor"})
    assert len(products) == 2
    assert {p["category"] for p in products} == {"laptop", "monitor"}


def test_rejects_wrong_source_schema(tmp_path):
    source = tmp_path / "wrong.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("CREATE TABLE products (id INTEGER, title TEXT)")
    with pytest.raises(ValueError, match="Skema products"):
        import_tech_scraper_snapshot(source, tmp_path / "target.db")


def test_end_to_end_selected_job_to_product_recommendation(tmp_path):
    from src.products.recommendation import job_needs, recommend_products

    source = tmp_path / "tech-scraper.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("""CREATE TABLE products (
            product_id TEXT, product_name TEXT, brand TEXT, model TEXT, category TEXT,
            subcategory TEXT, price REAL, currency TEXT, seller TEXT, source_website TEXT,
            source_type TEXT, product_url TEXT, image_url TEXT, rating REAL,
            review_count INTEGER, sold_count INTEGER, availability TEXT,
            specifications TEXT, scraped_at TEXT
        )""")
        db.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
            ("lap-1", "Laptop Lenovo ThinkPad T14", "Lenovo", "T14", "Computer & Laptop",
             "Laptop Business", 15000000, "IDR", "Store A", "retailer-a", "retailer",
             "https://store.example/laptop-t14", None, 4.7, 12, 3, "in_stock",
             '{"RAM":"16 GB","Storage":"512 GB SSD"}', "2026-12-19T10:00:00+07:00"),
            ("mon-1", "Monitor IPS 24 inch Full HD", "AOC", "24G2", "Computer Peripherals",
             "Monitor", 2200000, "IDR", "Store B", "retailer-b", "retailer",
             "https://store.example/monitor-24", None, 4.5, 8, 2, "in_stock",
             '{"Panel":"IPS","Resolution":"Full HD"}', "2026-12-19T10:00:00+07:00"),
        ])
    target = tmp_path / "voicejob-products.db"
    imported = import_tech_scraper_snapshot(source, target)
    assert imported.inserted == 2

    selected_job = {
        "job_title": "Software Engineer",
        "job_description": "Develop applications and maintain software.",
        "qualifications": "Experience with Docker and CI CD.",
        "required_skills": '["Docker", "Git", "CI CD"]',
    }
    needs = job_needs(selected_job)
    recommendations = recommend_products(needs, ProductRepository(target), limit=4)
    assert recommendations
    assert any(item.product["category"] == "laptop" for item in recommendations)
