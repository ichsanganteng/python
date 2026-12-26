"""Master lintas profesi, impor, kompatibilitas produk dan pemisahan mode."""
from __future__ import annotations

import csv
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.config import load_settings
from src.database.connection import db_session
from src.database.maintenance import schema_fingerprint, table_counts
from src.database.repository import Repository
from src.database.role_import import FORMATS, commit_master, prepare_master, prepare_master_rows
from src.database.roles import RoleRepository
from src.products.hardware import assess_hardware
from src.products.keywords import generate_product_keywords
from src.products.recommendation import role_needs
from src.products.repository import ProductRepository
from src.products.service import _job_product_needs, recommend_for_job
from src.utils.import_assets import template_csv_bytes, template_xlsx_bytes
from src.utils.datasets import MAX_UPLOAD_BYTES
from tests.test_live_products import FakeProvider, _product, _service

ADMIN = Path(__file__).resolve().parents[1] / "app" / "pages" / "admin_data.py"


@pytest.fixture
def roles(tmp_path, monkeypatch):
    monkeypatch.setenv("VOICEJOB_DB_PATH", str(tmp_path / "voicejob.db"))
    monkeypatch.setenv("VOICEJOB_PRODUCTS_DB_PATH", str(tmp_path / "products.db"))
    load_settings.cache_clear()
    for key in ("backup_dir", "import_dir", "import_logs_dir"):
        load_settings()["paths"][key] = str(tmp_path / key)
    yield RoleRepository()
    load_settings.cache_clear()


def test_network_engineer_search_covers_distinct_supported_devices(roles):
    job = {"job_title": "Network Engineer", "required_skills": ["Routing", "Switching", "VLAN", "MikroTik"],
           "job_description": "Troubleshooting jaringan dan instalasi kabel RJ45."}
    analysis = roles.analyze(job)
    needs = _job_product_needs(job, analysis)
    assert [tier["tier"] for tier in analysis.requirements] == ["MINIMUM", "STANDARD"]
    keywords = {item.keyword for item in generate_product_keywords(job, needs)}
    assert {"laptop ram 16gb ssd", "lan tester rj45", "router mikrotik", "managed switch vlan gigabit",
            "tang crimping rj45"} <= keywords


@pytest.mark.parametrize(("title", "code", "device"), [
    ("IT Support Staff", "it_support", "network_tools"),
    ("Network Engineer", "network_engineer", "console_adapter"),
    ("Senior Software Developer", "software_developer", "monitor"),
    ("Sales Executive", "sales_executive", "smartphone"),
    ("Sales Manager", "sales_manager", "headset"),
    ("Digital Marketer", "digital_marketer", "monitor"),
    ("Accountant", "accountant", "document_scanner"),
    ("HR Staff", "hr_staff", "document_scanner"),
    ("Graphic Designer", "graphic_designer", "pen_tablet"),
    ("Video Editor", "video_editor", "ssd"),
    ("Civil Engineer", "civil_engineer", "monitor"),
    ("Admin Gudang", "warehouse_staff", "barcode_scanner"),
    ("Customer Service", "customer_service", "headset"),
    ("Business Analyst", "business_analyst", "monitor"),
])
def test_profiles_cover_requested_roles(roles, title, code, device):
    analysis = roles.analyze({"job_title": title})
    assert analysis.role["code"] == code
    assert analysis.has_tiers and analysis.skills and analysis.software
    assert {item["tier"] for item in analysis.requirements} == {"MINIMUM", "STANDARD"}
    assert {item.category for item in role_needs(analysis)} >= {device}
    assert all(item["reason"] and item["connectivity"] and item["display"] for item in analysis.requirements)


def test_unambiguous_identification_and_listing_evidence(roles):
    unknown = roles.analyze({"job_title": "Staf aktivitas", "job_description": "Berkoordinasi dengan Sales Executive."})
    assert unknown.status == "unknown" and not unknown.requirements
    assert roles.analyze({"job_title": "Network Engineer / Sales Executive"}).status == "ambiguous"
    found = roles.analyze({"job_title": "Staf aktivitas",
                           "job_description": "Jabatan: Sales Executive\nMenyusun laporan penjualan dengan Excel dan Salesforce.",
                           "required_skills": ["CRM"]})
    assert found.role["code"] == "sales_executive" and found.observed_skills == ("CRM",)
    assert {"Excel", "Salesforce"} <= set(found.observed_software)
    assert len(found.responsibilities) == 2


def test_migration_preserves_legacy_data_and_runs_once(roles, tmp_path):
    legacy_path = tmp_path / "old.db"
    legacy = Repository(legacy_path)
    legacy.upsert_jobs([{"job_id": "legacy", "job_url": "https://local.test/legacy", "job_title": "Accountant",
                         "source": "kalibrr"}])
    before = schema_fingerprint(legacy_path)
    counts = table_counts(legacy_path)
    migrated = RoleRepository(legacy_path)
    assert all(schema_fingerprint(legacy_path)[table] == columns for table, columns in before.items())
    assert all(table_counts(legacy_path)[table] == total for table, total in counts.items())
    assert [legacy.fetch_jobs()[0]["job_id"], migrated.analyze(legacy.fetch_jobs()[0]).role["code"]] == ["legacy", "accountant"]
    with db_session(legacy_path) as conn:
        backup = Path(conn.execute("SELECT backup_path FROM schema_migrations").fetchone()[0])
        conn.execute("UPDATE job_roles SET active = 0 WHERE code = 'accountant'")
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert schema_fingerprint(backup) == before and table_counts(backup) == counts
    assert RoleRepository(legacy_path).analyze({"job_title": "Accountant"}).status == "unknown"
    counts = table_counts(legacy_path)
    assert (counts["job_categories"], counts["job_roles"], counts["role_device_requirements"]) == (15, 124, 248)
    assert counts["schema_migrations"] == 1


@pytest.mark.parametrize("kind", tuple(FORMATS))
@pytest.mark.parametrize("suffix", ("csv", "xlsx"))
def test_templates_have_importable_headers_and_values(roles, tmp_path, kind, suffix):
    if kind == "job_roles":
        category = prepare_master_rows(roles, "job_categories", "category", [
            {"code": "example_category", "name": "Kategori tes"},
        ])
        assert commit_master(roles, category).inserted == 1
    path = tmp_path / f"template.{suffix}"
    path.write_bytes((template_csv_bytes if suffix == "csv" else template_xlsx_bytes)(kind))
    plan = prepare_master(roles, kind, path)
    assert not plan.issues and len(plan.preview) == 1
    assert commit_master(roles, plan).status == "success"


def _csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_import_validation_update_and_history_persistence(roles, tmp_path):
    path = _csv(tmp_path / "mapping.csv", ["job_title_key", "role_code"], [
        ["Petugas relasi", "sales_executive"], ["petugas RELASI", "account_manager"], ["Lainnya", "no_role"],
    ])
    plan = prepare_master(roles, "job_role_mappings", path)
    assert roles.analyze({"job_title": "Petugas relasi"}).status == "unknown"
    assert plan.issues[0]["baris"] == 4
    assert [row["aksi"] for row in plan.preview] == ["tambah", "duplikat_file"]
    report = commit_master(roles, plan)
    assert (report.inserted, report.duplicate, report.skipped, report.failed, report.status) == (1, 1, 1, 1, "partial")
    assert Path(report.backup).exists() and report.history_id
    update = {"job_title_key": "Petugas relasi", "role_code": "account_manager"}
    for allow in (False, True):
        plan = prepare_master_rows(roles, "job_role_mappings", "edit", [update], update_existing=allow)
        assert commit_master(roles, plan).updated == int(allow)
    repo = Repository(roles.db_path)
    assert repo.delete_import_history() == 3
    code = ("import sys; from pathlib import Path; from src.database.roles import RoleRepository; "
            "print(RoleRepository(Path(sys.argv[1])).analyze({'job_title':'Petugas relasi'}).role['code'])")
    run = subprocess.run([sys.executable, "-c", code, str(roles.db_path)], capture_output=True, text=True, check=True)
    assert run.stdout.strip() == "account_manager"


def test_file_errors_and_tier_consistency(roles, tmp_path):
    kind = "role_device_requirements"
    fmt = FORMATS[kind]
    path = _csv(tmp_path / "empty.csv", fmt.columns, [])
    with pytest.raises(ValueError, match="File kosong"):
        prepare_master(roles, kind, path)
    path = _csv(tmp_path / "missing.csv", ["name"], [["Entry"]])
    with pytest.raises(ValueError, match="Kolom wajib"):
        prepare_master(roles, kind, path)
    with (tmp_path / "large.csv").open("wb") as file:
        file.truncate(MAX_UPLOAD_BYTES + 1)
    with pytest.raises(ValueError, match="Ukuran file"):
        prepare_master(roles, kind, tmp_path / "large.csv")
    example = dict(zip(fmt.columns, fmt.example))
    rows = [dict(example, ram_gb="bad"), dict(example, tier="HIGH"), dict(example, ram_gb=128)]
    plan = prepare_master_rows(roles, kind, "uji", rows, update_existing=True)
    assert len(plan.issues) == 3 and not plan.preview
    unchanged = roles.analyze({"job_title": "Sales Executive"})
    assert unchanged.requirements[0]["ram_gb"] == 8


def test_master_transaction_rolls_back_all_writes(roles):
    with db_session(roles.db_path) as conn:
        conn.execute("""CREATE TRIGGER fail_test BEFORE INSERT ON job_categories WHEN NEW.code = 'reject_me'
                        BEGIN SELECT RAISE(ABORT, 'rollback test'); END""")
    plan = prepare_master_rows(roles, "job_categories", "test", [
        {"code": "first", "name": "First"}, {"code": "reject_me", "name": "Reject"},
    ])
    report = commit_master(roles, plan)
    assert (report.status, report.inserted, report.failed) == ("failed", 0, 2)
    assert report.issues[-1]["baris"] == 3 and Path(report.backup).exists()
    assert len(roles.master_rows("job_categories")) == 15
    assert Repository(roles.db_path).fetch_import_history()[0]["status"] == "failed"


def test_product_capacity_uses_cpu_score_and_requires_dedicated_gpu(roles):
    tiers = roles.analyze({"job_title": "Video Editor"}).requirements
    product = {"product_name": "Laptop RTX 4060 Core i5",
               "specifications": "RAM: 32 GB\nSSD: 1 TB\nVRAM: 8 GB\nLayar Full HD IPS\nUSB 3.2\nHDMI\nFactory calibrated display"}
    assert assess_hardware(product, tiers).rank == 0
    product["specifications"] += "\nCinebench R23 Multi: 13000"
    assert assess_hardware(product, tiers).rank == 2
    from_description = {
        "product_name": product["product_name"],
        "description": "RAM: 32 GB; SSD: 1 TB; VRAM: 8 GB; Layar: Full HD IPS, factory calibrated; "
                       "Port: USB 3.2 dan HDMI; Cinebench R23 Multi: 13000",
    }
    assert assess_hardware(from_description, tiers).level == "Standard"
    assert assess_hardware({**product, "specifications": product["specifications"].replace("Full HD", "1280x720")}, tiers).rank == -1
    without_ports = {**product, "specifications": product["specifications"].replace("USB 3.2\nHDMI\n", "")}
    assert assess_hardware(without_ports, tiers).level == "Partial Match"
    minimum = {**product, "specifications": product["specifications"].replace("32 GB", "16 GB")}
    assert assess_hardware(minimum, tiers).level == "Minimum"
    variant = {**product, "specifications": product["specifications"].replace("32 GB", "32 GB/64 GB")}
    assert assess_hardware(variant, tiers).level == "Partial Match"
    product["product_name"] = "Laptop Core i7"
    assert assess_hardware(product, tiers).rank == 0
    product["specifications"] = product["specifications"].replace("32 GB", "8 GB")
    assert assess_hardware(product, tiers).rank == -1
    product["specifications"] = "RAM Up to 32 GB\nSSD: 1 TB\nR23 Multi: 19000"
    assert assess_hardware(product, tiers).rank == 0


def test_recommendation_reads_imported_catalog_and_separates_live(roles, tmp_path, monkeypatch):
    from src.products.dataset_import import import_products

    dataset = _csv(tmp_path / "products.csv", ["product_name", "product_url", "specifications"], [
        ["Laptop Low RAM", "https://store.test/low", "RAM: 4 GB; SSD: 256 GB; R23 Multi: 7000"],
        ["Laptop Verified", "https://store.test/verified", "RAM: 16 GB; SSD: 512 GB; R23 Multi: 7000; Layar 14 inci Full HD; Wi-Fi; USB-C"],
        ["Laptop Minimum", "https://store.test/minimum", "RAM: 8 GB; SSD: 256 GB; R23 Multi: 4500; Layar 14 inci Full HD; Wi-Fi; USB-C"],
        ["Smartphone Google Pixel", "https://store.test/phone", ""],
        ["Router jaringan kantor", "https://store.test/router", ""],
    ])
    assert import_products(dataset, source="fixture").inserted == 5
    job = {"job_title": "Sales Executive"}
    offline = recommend_for_job(job, "offline")
    cards = {card.name: card for card in offline.cards}
    assert set(cards) == {"Laptop Verified", "Laptop Minimum", "Smartphone Google Pixel"}
    assert cards["Laptop Verified"].match_level == "Standard"
    assert cards["Laptop Minimum"].match_level == "Minimum"
    assert cards["Smartphone Google Pixel"].match_level == "Partial Match"
    assert "Laptop Low RAM" in dict(offline.rejected)
    page = AppTest.from_string(
        'from app.components.job_detail import show_job_detail\nshow_job_detail({"job_title": "Sales Executive"})'
    ).run()
    assert not page.exception
    assert {"#### Minimum · 1", "#### Standard · 1", "#### Alternatif dan Partial Match · 1"} <= {
        entry.value for entry in page.markdown
    }

    def forbid_catalog(*args):
        raise AssertionError("Live membuka katalog offline")

    monkeypatch.setattr(ProductRepository, "for_categories", forbid_catalog)
    provider = FakeProvider(products=[
        _product("Laptop Standar Live", "https://online.test/standard",
                 specifications="RAM: 16 GB; SSD: 512 GB; R23 Multi: 7000; Layar 14 inci Full HD; Wi-Fi; USB-C"),
        _product("Laptop Minimum Live", "https://online.test/minimum",
                 specifications="RAM: 8 GB; SSD: 256 GB; R23 Multi: 4500; Layar 14 inci Full HD; Wi-Fi; USB-C"),
        _product("Laptop Stok Kosong Live", "https://online.test/unavailable", availability="out_of_stock"),
        _product("Laptop Search Live", "https://online.test/search?q=laptop"),
    ])
    live = recommend_for_job(job, "live", live_service=_service(tmp_path, provider))
    assert {card.product_url: card.match_level for card in live.cards} == {
        "https://online.test/standard": "Standard", "https://online.test/minimum": "Minimum",
    }
    assert "Laptop Stok Kosong Live" in dict(live.rejected)
    assert "Laptop Search Live" in dict(live.rejected)
    with closing(sqlite3.connect(tmp_path / "products.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 5


def test_uncategorized_catalog_finds_verified_match_beyond_recent_rows(roles, tmp_path):
    from src.products.dataset_import import import_products

    rows = [[f"Laptop Tanpa Spesifikasi {i}", f"https://store.test/{i}", "", "2026-12-21"]
            for i in range(40)]
    original = "https://store.test/verified?utm_source=archive"
    rows += [
        ["Laptop Verified Core i5-1235U", original,
         "RAM: DDR4 16 GB; Storage: 512 GB M.2 NVMe; Cinebench R23 multi-core: 7,000; "
         "Display: 14 inch Full HD; Wi-Fi; USB-C", "2026-12-20"],
        ["Meja Laptop Lipat", "https://store.test/accessory", "", "2026-12-21"],
    ]
    dataset = _csv(tmp_path / "legacy.csv", ["product_name", "product_url", "specifications", "scraped_at"], rows)
    assert import_products(dataset, source="archive").inserted == len(rows)
    with closing(sqlite3.connect(tmp_path / "products.db")) as conn, conn:
        conn.execute("UPDATE products SET category = NULL")

    result = recommend_for_job({"job_title": "Sales Executive"}, "offline")
    assert [(card.match_level, card.product_url) for card in result.cards] == [("Standard", original)]


def test_listing_gpu_model_and_memory_must_be_linked(roles):
    tiers = roles.analyze({"job_title": "Video Editor"}).requirements
    specs = "RAM: DDR5 32GB; Storage: 1 TB M.2 NVMe; Cinebench R23 multi-core: 13,000; Full HD IPS; USB 3.2; HDMI; Factory calibrated"
    product = {"product_name": "Laptop Gaming", "specifications": specs + "; GPU: NVIDIA RTX 4060 8 GB GDDR6"}
    assert assess_hardware(product, tiers).level == "Standard"
    product["specifications"] = specs + "; GPU: NVIDIA RTX 4060 32 GB RAM"
    assert assess_hardware(product, tiers).level == "Partial Match"


def test_ui_master_preview_commit_and_fail_closed(roles, tmp_path, monkeypatch):
    from app.components import state

    monkeypatch.setattr(state, "get_repo", lambda: Repository(roles.db_path))
    monkeypatch.setitem(load_settings()["paths"], "import_dir", str(tmp_path))
    monkeypatch.setenv("VOICEJOB_ADMIN_PASSWORD", "")
    page = AppTest.from_file(str(ADMIN)).run()
    assert not page.exception and not page.get("file_uploader") and not page.get("download_button")
    monkeypatch.setenv("VOICEJOB_ADMIN_PASSWORD", "test-admin-only")
    page.run()
    page.text_input(key="admin_password_input").set_value("test-admin-only").run()
    path = _csv(tmp_path / "master.csv", ["code", "name"], [["new_category", "Kategori baru"]])
    page.text_input(key="job_categories_path").set_value(str(path))
    page.button(key="job_categories_preview").click().run()
    assert not page.exception and page.button(key="job_categories_master_commit").disabled
    assert len(roles.master_rows("job_categories")) == 15
    page.checkbox(key="job_categories_master_confirm").check().run()
    page.button(key="job_categories_master_commit").click().run()
    assert not page.exception and len(roles.master_rows("job_categories")) == 16
