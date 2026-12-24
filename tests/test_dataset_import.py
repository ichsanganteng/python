"""Impor dataset lowongan/produk anggota tim, validasi, optimasi katalog, dan bundel distribusi database."""
from __future__ import annotations

import json
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from src.database.bundle import export_bundle, import_bundle, inspect_bundle
from src.database.job_import import import_jobs
from src.database.maintenance import backup_sqlite, database_report, schema_fingerprint
from src.products.dataset_import import commit_products, import_products, prepare_products
from src.products.importer import import_snapshot
from src.products.optimize import optimize_products_db
from src.products.repository import ProductRepository
from src.utils.datasets import read_tabular

JOB_HEADER = ("job_title,company_name,city,province,job_type,required_skills,salary_min,salary_max,currency,"
              "job_description,qualifications,posted_date,job_url\n")


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


# ------------------------------------------------------------------------------------------ pembaca dataset
def test_read_tabular_formats(tmp_path):
    csv = _write(tmp_path / "a.csv", "Product_Name,Price\n Laptop A ,1000\n,\n")
    assert read_tabular(csv) == [{"product_name": "Laptop A", "price": "1000"}, {"product_name": None, "price": None}]
    js = _write(tmp_path / "b.json", json.dumps({"products": [{"product_name": "B", "price": 5}]}))
    assert read_tabular(js) == [{"product_name": "B", "price": 5}]
    jsonl = _write(tmp_path / "c.jsonl", '{"product_name": "C"}\n\n{"product_name": "D"}\n')
    assert [r["product_name"] for r in read_tabular(jsonl)] == ["C", "D"]
    with pytest.raises(ValueError):
        read_tabular(_write(tmp_path / "d.txt", "x"))
    with pytest.raises(FileNotFoundError):
        read_tabular(tmp_path / "missing.csv")


# ------------------------------------------------------------------------------------------ impor lowongan
def test_import_jobs_dry_run_validates_without_writing(tmp_repo, tmp_path):
    dataset = _write(tmp_path / "jobs.csv", JOB_HEADER +
                     'IT Support,PT A,Bandung,Jawa Barat,Full-time,"Troubleshooting; Mikrotik",5000000,7000000,IDR,Jaringan kantor,S1,2026-12-15,https://portal.test/loker/1\n'
                     "Admin,PT B,Jakarta,DKI Jakarta,Full-time,,,,,,,2026-12-15,bukan-url\n"
                     "Data Analyst,PT C,Surabaya,Jawa Timur,Full-time,SQL,,,,,,31/02/2026x,https://portal.test/loker/3\n")
    report = import_jobs(dataset, source="tim_a", repo=tmp_repo, dry_run=True, report_dir=tmp_path / "logs")
    assert (report.read, report.valid, len(report.invalid), report.cleaned) == (3, 1, 2, 1)
    reasons = " ".join(" ".join(i["reasons"]) for i in report.invalid)
    assert "job_url" in reasons and "posted_date" in reasons
    assert tmp_repo.count_jobs() == 0 and report.backup is None
    assert Path(report.report_path).is_file() and "dryrun" in report.report_path


def test_import_jobs_writes_registers_source_and_keeps_existing(tmp_repo, tmp_path):
    tmp_repo.upsert_jobs([{"job_id": "kalibrr-old", "job_title": "Lama", "source": "kalibrr",
                           "job_url": "https://www.kalibrr.com/c/x/jobs/old", "posted_date": "2026-12-01"}])
    tmp_repo.upsert_jobs([{"job_id": "tim_a-existing", "job_title": "IT Support Lama", "source": "kalibrr",
                           "job_url": "https://portal.test/loker/1", "posted_date": "2026-12-01"}])
    dataset = _write(tmp_path / "jobs.csv", JOB_HEADER +
                     'IT Support Baru,PT A,Bandung,Jawa Barat,Full-time,"Troubleshooting; Mikrotik",5000000,7000000,IDR,Jaringan kantor,S1,2026-12-15,https://portal.test/loker/1\n'
                     "Data Analyst,PT C,Surabaya,Jawa Timur,Full-time,SQL,8000000,,IDR,Dashboard,S1,2026-12-15,https://portal.test/loker/3\n")
    report = import_jobs(dataset, source="tim_a", repo=tmp_repo, dry_run=False, report_dir=tmp_path / "logs",
                         backup_dir=tmp_path / "backups")
    assert (report.inserted, report.updated, report.total_jobs_after) == (1, 1, 3)
    assert Path(report.backup).is_file()
    sources = {s["source_code"] for s in tmp_repo.list_sources()}
    assert "tim_a" in sources and "kalibrr" in sources
    jobs = {j["job_url"]: j for j in tmp_repo.fetch_jobs()}
    assert jobs["https://www.kalibrr.com/c/x/jobs/old"]["job_title"] == "Lama"
    assert jobs["https://portal.test/loker/1"]["job_title"] == "IT Support Baru"
    assert jobs["https://portal.test/loker/3"]["data_mode"] == "offline"
    assert jobs["https://portal.test/loker/3"]["salary_min"] == 8000000
    assert "Mikrotik" in jobs["https://portal.test/loker/1"]["required_skills"]
    with pytest.raises(ValueError):
        import_jobs(dataset, source="Tim A!", repo=tmp_repo, dry_run=True, report_dir=tmp_path / "logs")


# ------------------------------------------------------------------------------------------ impor produk
PRODUCT_HEADER = "product_name,source_product_id,marketplace,category,brand,price,currency,specifications,product_url,image_url,scraped_at\n"


def test_import_products_validation_dedupe_and_safety(tmp_path):
    dataset = _write(tmp_path / "products.csv", PRODUCT_HEADER +
                     'Lenovo ThinkPad E14 Laptop,TP1,Toko A,laptop,Lenovo,"Rp 13.499.000",IDR,"RAM: 16 GB; SSD: 512 GB",https://toko.test/thinkpad,https://toko.test/t.jpg,2026-12-20T10:00:00+07:00\n'
                     "Lenovo ThinkPad E14 Laptop,TP1-dup,Toko A,laptop,Lenovo,13499000,IDR,,https://toko.test/thinkpad?utm_source=x,,\n"
                     "Monitor AOC 24 inch,M1,Toko A,monitor,AOC,2200000,IDR,,ftp://toko.test/monitor,,\n"
                     "Monitor LG 27 inch,M2,Toko A,monitor,LG,gratis,IDR,,https://toko.test/lg,,\n"
                     "Monitor Dell 24 inch,M3,Toko A,drone,Dell,2500000,IDR,,https://toko.test/dell,,\n"
                     "Produk Misterius X1,X1,Toko A,,,1000,IDR,,https://toko.test/x1,,\n")
    dry = import_products(dataset, source="toko_a", target_db=tmp_path / "products.db", dry_run=True, report_dir=tmp_path / "logs")
    assert (dry.read, dry.valid, len(dry.invalid), dry.duplicates_in_file) == (6, 2, 3, 1)
    assert not (tmp_path / "products.db").exists()
    assert dry.predicted_categories == {"laptop": 1, "tanpa_kategori": 1}
    reasons = " ".join(" ".join(i["reasons"]) for i in dry.invalid)
    assert "product_url" in reasons and "price" in reasons and "category 'drone'" in reasons

    first = import_products(dataset, source="toko_a", target_db=tmp_path / "products.db", dry_run=False,
                            report_dir=tmp_path / "logs", backup_dir=tmp_path / "backups")
    assert (first.inserted, first.without_category, first.total_products_after) == (2, 1, 2)
    products = ProductRepository(tmp_path / "products.db").for_categories({"laptop"})
    assert products[0]["price"] == 13499000 and json.loads(products[0]["specifications"])["RAM"] == "16 GB"
    second = import_products(dataset, source="toko_a", target_db=tmp_path / "products.db", dry_run=False,
                             report_dir=tmp_path / "logs", backup_dir=tmp_path / "backups")
    assert (second.inserted, second.unchanged) == (0, 2) and Path(second.backup).is_file()
    with closing(sqlite3.connect(tmp_path / "products.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 2


def test_import_products_json_with_dict_specifications(tmp_path):
    dataset = _write(tmp_path / "p.json", json.dumps({"products": [
        {"product_name": "Samsung Portable SSD T7 1TB", "price": "Rp 1.650.000", "product_url": "https://toko.test/t7",
         "specifications": {"Kapasitas": "1 TB"}, "source_id": "toko_b"}]}))
    report = import_products(dataset, source="default_src", target_db=tmp_path / "p.db", report_dir=tmp_path / "logs",
                             backup_dir=tmp_path / "backups")
    assert report.inserted == 1
    product = ProductRepository(tmp_path / "p.db").for_categories({"ssd"})[0]
    assert product["source_id"] == "toko_b" and product["currency"] == "IDR" and product["price"] == 1650000


def test_legacy_xlsx_preview_and_commit_preserve_original_fields(tmp_path):
    from openpyxl import Workbook

    path = tmp_path / "legacy.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    header = ["product_id", "product_name", "category", "sub_category", "marketplace", "seller", "price",
              "product_url", "keyword", "scraped_at", "session_id", "original_price"]
    sheet.append(header)
    original = "https://www.tokopedia.com/toko/thinkpad?extParam=search"
    listing = ["000012", "Lenovo ThinkPad E14 Laptop", "Electronics", "Computing Devices", "Tokopedia", "Penjual A",
               "Rp 13.499.000", original, "laptop bisnis", "2026-12-20T10:00:00+07:00", "session-a", 14999000]
    sheet.append(listing)
    sheet.append(["000013", *listing[1:7], original.replace("search", "other"), *listing[8:]])
    sheet.append(["000014", *listing[1:6], "gratis", "https://www.tokopedia.com/toko/invalid", *listing[8:]])
    workbook.save(path)

    target = tmp_path / "catalog.db"
    plan = prepare_products(path, target_db=target, source="archive")
    assert (plan.read, plan.will_insert, plan.duplicates_in_file) == (3, 1, 1)
    assert not target.exists()
    assert plan.invalid[0]["row"] == 4 and "price" in plan.invalid[0]["reasons"][0]
    assert plan.issues[0]["row"] == 3 and "baris 2" in plan.issues[0]["reasons"][0]
    assert plan.preview_rows()[0]["predicted_category"] == "elektronik_laptop_business"

    result = commit_products(plan, target_db=target, report_dir=tmp_path, update_existing=False)
    assert (result.status, result.inserted) == ("partial", 1)
    product, = ProductRepository(target).for_categories({"elektronik"})
    assert (product["source_product_id"], product["marketplace"], product["price"], product["product_url"]) == (
        "000012", "Tokopedia", 13499000, original,
    )
    stored = json.loads(product["source_record"])
    assert tuple(stored[key] for key in header if key != "original_price") == tuple(listing[:-1])
    assert int(stored["original_price"]) == 14999000

    conflict = prepare_products(path, target_db=target, source="other")
    assert (conflict.will_insert, conflict.will_update, conflict.url_conflicts) == (0, 0, 1)
    assert conflict.preview_rows()[0]["status"] == "URL milik produk lain"
    result = commit_products(conflict, target_db=target, report_dir=tmp_path, backup_dir=tmp_path, update_existing=False)
    assert (result.inserted, result.duplicate_url, result.total_products_after) == (0, 1, 1)


# ------------------------------------------------------------------------------------------ optimasi katalog
def _legacy_catalog(path: Path) -> Path:
    source = path.parent / "legacy_source.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("CREATE TABLE products (source_id TEXT, source_product_id TEXT, product_name TEXT, marketplace TEXT, "
                   "category TEXT, price REAL, currency TEXT, product_url TEXT, image_url TEXT, scraped_at TEXT, extra TEXT)")
        db.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
            ("tokopedia", "p1", "Aqara Smoke Detector Fire Alarm Monitor", "Toko 1", "Security", 500000, "IDR",
             "https://www.tokopedia.com/toko1/aqara", "https://img.test/1.jpg", "2026-11-30T10:00:00+07:00", "x" * 500),
            ("tokopedia", "p2", "Hikvision DS-3E0310P PoE Switch 8 Port", "Toko 2", "CCTV", 900000, "IDR",
             "https://www.tokopedia.com/toko2/switch", "https://img.test/2.jpg", "2026-11-30T10:00:00+07:00", "y" * 500),
            ("tokopedia", "p3", "Lenovo ThinkPad E14 Laptop", "Toko 3", "Computing", 12000000, "IDR",
             "https://www.tokopedia.com/toko3/thinkpad", "https://img.test/3.jpg", "2026-11-30T10:00:00+07:00", "z" * 500),
        ])
    import_snapshot(source, path)
    with closing(sqlite3.connect(path)) as db, db:  # simulasikan klasifikasi lama yang salah
        db.execute("UPDATE products SET category = 'monitor' WHERE source_product_id = 'p1'")
    return path


def test_optimize_products_db_fixes_categories_compacts_and_keeps_rows(tmp_path):
    db_path = _legacy_catalog(tmp_path / "products.db")
    size_before = db_path.stat().st_size
    dry = optimize_products_db(db_path, backup_dir=tmp_path / "backups", dry_run=True, report_dir=tmp_path / "logs")
    assert dry.reclassified == 1 and dry.backup is None and dry.after["by_category"] == dry.before["by_category"]
    report = optimize_products_db(db_path, backup_dir=tmp_path / "backups", report_dir=tmp_path / "logs")
    assert Path(report.backup).is_file() and report.rows_consistent and report.vacuumed
    assert report.before["rows"] == report.after["rows"] == 3
    assert report.after["by_category"] == {"tanpa_kategori": 1, "network": 1, "laptop": 1}
    assert report.reclassified_transitions == {"monitor -> tanpa_kategori": 1}
    assert report.compacted_source_records == 3 and report.after["source_record_bytes"] < report.before["source_record_bytes"]
    assert "idx_products_scraped_at" in report.after["indexes"]
    assert report.source_record_bytes_saved > 0 and report.after["freelist_count"] == 0
    assert size_before > 0
    with closing(sqlite3.connect(db_path)) as db:
        record = json.loads(db.execute("SELECT source_record FROM products WHERE source_product_id = 'p1'").fetchone()[0])
        assert record["extra"].startswith("x") and record["_compact"] == 1 and "product_name" not in record
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with closing(sqlite3.connect(report.backup)) as backup:
        assert backup.execute("SELECT category FROM products WHERE source_product_id = 'p1'").fetchone() == ("monitor",)


# ------------------------------------------------------------------------------------------ bundel distribusi
def test_bundle_export_inspect_import_merge_and_replace(tmp_path, tmp_repo):
    db_path = _legacy_catalog(tmp_path / "products.db")
    bundle = export_bundle("products", tmp_path / "dist", db_path, note="uji")
    info = inspect_bundle(bundle)
    assert info["checksum_ok"] and info["integrity"] == "ok" and info["schema_compatible"]
    assert info["manifest"]["tables"] == {"products": 3} and info["manifest"]["note"] == "uji"
    merged = import_bundle(bundle, mode="merge", target_db=tmp_path / "merged.db", backup_dir=tmp_path / "backups")
    assert merged["inserted"] == 3 and merged["tables"] == {"products": 3}
    again = import_bundle(bundle, mode="merge", target_db=tmp_path / "merged.db", backup_dir=tmp_path / "backups")
    assert again["inserted"] == 0 and again["unchanged"] == 3 and Path(again["backup"]).is_file()
    replaced = import_bundle(bundle, mode="replace", target_db=tmp_path / "replaced.db", backup_dir=tmp_path / "backups")
    assert replaced["tables"] == {"products": 3}
    assert schema_fingerprint(tmp_path / "replaced.db")["products"] == schema_fingerprint(db_path)["products"]

    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle) as src, zipfile.ZipFile(tampered, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename.endswith(".db"):
                data = data + b"\x00"
            dst.writestr(item, data)
    with pytest.raises(ValueError, match="Checksum"):
        import_bundle(tampered, target_db=tmp_path / "x.db", backup_dir=tmp_path / "backups")

    tmp_repo.upsert_jobs([{"job_id": "kalibrr-1", "job_title": "Programmer", "source": "kalibrr",
                           "job_url": "https://www.kalibrr.com/c/x/jobs/1", "posted_date": "2026-12-01"}])
    jobs_bundle = export_bundle("jobs", tmp_path / "dist", tmp_repo.db_path)
    result = import_bundle(jobs_bundle, mode="merge", target_db=tmp_path / "jobs_merged.db", backup_dir=tmp_path / "backups")
    assert result["inserted"] == 1 and result["tables"]["jobs"] == 1 and result["tables"]["job_sources"] >= 6


def test_backup_and_database_report(tmp_path, tmp_repo):
    backup = backup_sqlite(tmp_repo.db_path, tmp_path / "backups", prefix="uji")
    assert backup.is_file() and backup.name.startswith("uji_")
    report = database_report()
    assert {"jobs_database", "products_database", "live_cache", "import_dir", "backups"} <= set(report)
