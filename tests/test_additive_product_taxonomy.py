"""Regresi taxonomy untuk impor, rekomendasi, provider live, dan administrasi."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pytest

from src.database.roles import RoleAnalysis
from src.products.categories import load_categories, save_category, save_source_alias
from src.products.classification import map_product_category
from src.products.dataset_import import commit_products, import_products, prepare_products
from src.products.live.base import BaseProductProvider, LiveProduct
from src.products.live.cache import LiveProductCache
from src.products.live.service import LiveProductService
from src.products.recommendation import NeedMatch, recommend_products
from src.products.repository import ProductRepository
from src.products.service import recommend_offline


def test_registry_preserves_legacy_and_defines_every_new_level():
    config = load_categories()
    legacy = {code for code, category in config.categories.items() if category.legacy}
    assert legacy == set("""laptop monitor ssd network network_tools server nas ups keyboard pen_tablet firewall
                           desktop console_adapter headset smartphone powerbank security_key barcode_scanner label_printer
                           receipt_printer document_scanner webcam""".split())
    expected = {"otomotif": (2, 6), "elektronik": (5, 13), "security_surveillance": (4, 13)}
    for root, (group_count, leaf_count) in expected.items():
        descendants = config.descendants(root) - {root}
        assert len(descendants) == group_count + leaf_count
        assert sum(len(config.path(code)) == 2 for code in descendants) == group_count
        assert sum(len(config.path(code)) == 3 for code in descendants) == leaf_count
    assert len(config.categories) == 68
    assert config.path("security_networking") == ("security_surveillance", "security_network_cyber", "security_networking")


@pytest.mark.parametrize(("source", "name", "expected"), [
    ("Electronics", "Laptop Lenovo ThinkPad E14", "elektronik_laptop_business"),
    ("Electronics", "ASUS ROG Gaming Laptop", "elektronik_laptop_gaming"),
    ("Electronics", "Samsung Galaxy Smartphone", "elektronik_smartphone"),
    ("Electronics", "Nokia 3310", "elektronik_handphone"),
    ("Electronics", "External NVMe SSD", "elektronik_storage_device"),
    ("Electronics", "TTArtisan Mirrorless Camera Lens Compatible for Fuji", "elektronik_camera_photography"),
    ("Electronics", "Tas Kamera Selempang DSLR Mirrorless", None),
    ("Electronics", "Tripod Camera for DSLR Mirrorless Handphone", None),
    ("Electronics", "Canon EF Z-Mount Camera Lens Compatible for Mirrorless", "elektronik_camera_photography"),
    ("Electronics", "Motherboard Dell Latitude E7240 Core i5", None),
    ("Electronics", "ASUS ROG GR70 Mini PC - AMD Ryzen 9", "desktop"),
    ("Electronics", "Intel Core i5 Desktop Processor LGA 1700", "elektronik_cpu"),
    ("Electronics", "Kingston Fury RAM DDR5 32 GB", "elektronik_ram"),
    ("Electronics", "ASUS GeForce RTX 4060 Graphics Card", "elektronik_gpu"),
    ("Electronics", "VENTION Kabel Power CPU untuk Rice Cooker", None),
    ("Electronics", "Meja Laptop Lipat Serbaguna", None),
    ("Electronics", "LED Dimmer DIMM Smart Light", None),
    ("Electronics", "Air Conditioner Cleaner", None),
    ("Computer & Laptop", "Lenovo ThinkPad E14 Laptop", "elektronik_laptop_business"),
    ("Mini PC", "HP EliteDesk Mini PC", "desktop"),
    ("Networking Equipment", "TP-Link Managed Gigabit Switch PoE", "network"),
    ("Router & Access Point", "TP-Link Managed Gigabit Switch PoE", "security_networking"),
    ("Electronics", "Powerbank 170W for iPhone dan Laptop", "powerbank"),
    ("Electronics", "Board Printer Canon G3010 Mainboard", None),
    ("Telecomm", "Handy Talky", None),
    ("Telecomm", "Network Switch", "security_networking"),
    ("Security & Surveillance", "Thermal Camera", "security_thermal_camera"),
    ("Security & Surveillance", "Network Firewall", "security_network_firewall"),
    ("Security & Surveillance", "Smart Door Lock", "security_electronic_lock"),
    ("Security & Surveillance", "RFID Reader for Warehouse Inventory", None),
    ("Security & Surveillance", "RFID Reader", "security_rfid"),
    ("Security & Surveillance", "Fire Alarm", "security_fire_detection"),
    ("Automotive", "Electric Vehicle Charger", "otomotif_kendaraan_listrik"),
    ("Automotive", "Transmission Gearbox", "otomotif_sistem_transmisi"),
])
def test_mapping_requires_function(source, name, expected):
    assert map_product_category({"category": source, "product_name": name}).code == expected


def test_mapping_can_use_metadata_but_keyword_alone_is_insufficient():
    assert map_product_category({"product_name": "Laptop AX12", "category": "Electronics",
                                 "subcategory": "Laptop Business"}).code == "elektronik_laptop_business"
    assert map_product_category({"product_name": "Model HS1", "category": "Electronics",
                                 "attributes": {"product_type": "smart plug"}}).code == "elektronik_smart_home_iot"
    assert map_product_category({"product_name": "Model HS1", "category": "Electronics",
                                 "subcategory": "Smart Home & IoT", "keyword_used": "smart plug"}).code is None


def test_import_preview_preserves_source_and_stored_legacy_category(tmp_path):
    def record(product_id, product_name, **fields):
        return {"product_id": product_id, "product_name": product_name, "product_url": f"https://store.test/{product_id}",
                "price": 1500000, "currency": "IDR", "marketplace": "Marketplace A", **fields}

    dataset = tmp_path / "products.json"
    db = tmp_path / "products.db"
    logs = tmp_path / "logs"
    dataset.write_text(json.dumps([record("existing", "Laptop ThinkPad lama", category="laptop")]), encoding="utf-8")
    import_products(dataset, source="team", target_db=db, report_dir=logs)
    original = db.read_bytes()
    dataset.write_text(json.dumps([
        record("existing", "Laptop Lenovo ThinkPad", category="Electronics", subcategory="Laptop Business"),
        record("new", "CCTV Camera", category="Security & Surveillance", subcategory="CCTV",
               seller_name="Seller A", brand="Brand A", keyword_used="kamera pengawas"),
        record("radio", "Handy Talky", category="Telecomm", subcategory="Radio"),
        record("unknown", "Produk Misterius", category="Other Source"),
        record("negative", "External SSD", category="Electronics", price="-1000"),
        record("new", "CCTV Camera duplicate", category="Security", product_url="https://store.test/duplicate"),
    ]), encoding="utf-8")

    plan = prepare_products(dataset, source="team", target_db=db)
    assert (plan.valid, len(plan.invalid), plan.unmapped, plan.duplicates_in_file) == (3, 2, 1, 1)
    assert db.read_bytes() == original
    assert plan.preview_rows()[0]["predicted_category"] == "elektronik_laptop_business"
    assert plan.preview_rows()[0]["stored_category"] == "laptop"
    assert plan.preview_rows(unmapped_only=True)[0]["source_category"] == "Telecomm"
    assert "Radio komunikasi" in plan.preview_rows(unmapped_only=True)[0]["mapping_reason"]
    assert {row["source_category"] for row in plan.unmapped_rows()} == {"Other Source", "Telecomm"}

    report = commit_products(plan, target_db=db, report_dir=logs, backup_dir=tmp_path / "backup")
    assert (report.inserted, report.updated, report.without_category) == (2, 1, 1)
    repo = ProductRepository(db)
    assert [row["product_name"] for row in repo.search("laptop")] == ["Laptop Lenovo ThinkPad"]
    result, = repo.for_categories({"security_visual_monitoring"})
    raw = json.loads(result["source_record"])
    assert (raw["category"], raw["subcategory"], raw["seller_name"], raw["keyword_used"]) == (
        "Security & Surveillance", "CCTV", "Seller A", "kamera pengawas",
    )
    assert (result["source_product_id"], result["marketplace"], result["brand"]) == ("new", "Marketplace A", "Brand A")
    assert repo.unmapped_sources() == [{"source_category": "Telecomm", "source_subcategory": "Radio", "rows": 1}]
    assert recommend_offline({"job_title": "Teknisi CCTV"}, repository=repo,
                             analysis=RoleAnalysis("unavailable")).cards[0].category == "security_cctv"
    parent = NeedMatch("Pengawasan", "security_surveillance", (), 25, "", ())
    assert recommend_products([parent], repo)[0].product["category"] == "security_cctv"
    legacy = NeedMatch("Komputer kerja", "laptop", (), 25, "", ())
    assert recommend_products([legacy], repo)[0].product["category"] == "laptop"


def test_admin_changes_only_taxonomy_and_protects_legacy(tmp_path, monkeypatch):
    sidecar = tmp_path / "test.taxonomy.db"
    monkeypatch.setattr("src.products.categories._taxonomy_db", lambda: sidecar)
    with pytest.raises(ValueError, match="dilindungi"):
        save_category("laptop", label="Label lain", parent=None, active=False, terms=())
    save_category("elektronik_radio", label="Radio Komunikasi", parent="elektronik_perangkat_bergerak",
                  active=True, terms=("handy talky",), create=True)
    save_source_alias("Radio Vendor", "elektronik_radio")
    row = {"category": "Radio Vendor", "product_name": "Handy Talky"}
    assert map_product_category(row).code == "elektronik_radio"
    with pytest.raises(ValueError, match="Induk"):
        save_category("elektronik_perangkat_bergerak", label="Perangkat Bergerak", parent="elektronik_radio",
                      active=True, terms=())
    save_category("elektronik_perangkat_bergerak", label="Perangkat Bergerak", parent="elektronik", active=False, terms=())
    assert not load_categories().is_active("elektronik_radio")
    assert map_product_category(row).code is None
    save_source_alias("Radio Vendor", None)
    assert not load_categories().known_source("Radio Vendor")
    with closing(sqlite3.connect(sidecar)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM product_taxonomy").fetchone()[0] == 1


def test_deleted_alias_override_restores_builtin_electronics(tmp_path, monkeypatch):
    sidecar = tmp_path / "test.taxonomy.db"
    monkeypatch.setattr("src.products.categories._taxonomy_db", lambda: sidecar)
    with closing(sqlite3.connect(sidecar)) as db, db:
        db.execute("CREATE TABLE product_taxonomy (id INTEGER PRIMARY KEY, overrides TEXT NOT NULL)")
        db.execute("INSERT INTO product_taxonomy VALUES (1, ?)", ('{"aliases": {"electronics": null}}',))
    plan_path = tmp_path / "electronics.csv"
    plan_path.write_text("product_name,category,product_url\nLaptop Lenovo ThinkPad E14,Electronics,https://store.test/p1\n",
                         encoding="utf-8")
    plan = prepare_products(plan_path, source="archive", target_db=tmp_path / "products.db")
    assert plan.valid == 1 and not plan.invalid
    assert plan.predicted_categories == {"elektronik_laptop_business": 1}
    save_source_alias("Electronics", "elektronik_komputasi_personal")
    assert load_categories().source_code("Electronics") == "elektronik_komputasi_personal"
    save_source_alias("Electronics", None)
    assert load_categories().source_code("Electronics") == "elektronik"


def test_live_provider_applies_taxonomy_before_ranking(tmp_path):
    class Provider(BaseProductProvider):
        code = "fixture"
        name = "Fixture"

        def search(self, keyword, category, *, limit=10):
            items = [
                LiveProduct(self.code, self.name, self.name, name, f"https://store.test/{index}", category=category)
                for index, name in enumerate(("Network Switch", "Smart Door Lock", "Nintendo Switch"))
            ]
            return self.result(keyword, category, products=items)

    provider = Provider()
    need = NeedMatch("Jaringan", "security_network_cyber", (), 25, "", (), keywords_en=("network switch",))
    service = LiveProductService(providers=[provider], cache=LiveProductCache(tmp_path / "live.db"))
    result = service.recommend({}, [need])
    assert result.status == "success"
    recommendation, = result.recommendations
    assert recommendation.product["category"] == "security_networking"
    assert len(result.rejected) == 2
