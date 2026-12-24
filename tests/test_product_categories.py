"""Kategori produk berbasis konfigurasi, pemetaan kebutuhan dinamis, dan validasi fungsi produk."""
from __future__ import annotations

import pytest

from src.products.categories import category_label, load_categories
from src.products.normalization import currency_from_text, parse_price_range, parse_price_text, product_category
from src.products.recommendation import job_needs, load_rules, validate_product_for_category


@pytest.mark.parametrize("name,expected", [
    ("Lenovo ThinkPad E14 Gen 5 i5 16GB", "laptop"),
    ("Monitor eksternal untuk laptop", "monitor"),
    ("Mijia Smart Smoke Detector Bluetooth mesh compatible Fire Alarm Monitor", None),
    ("Tuya WIFI PTZ Camera 1080P HD Indoor Baby Monitor", None),
    ("Biometric Fingerprint RFID Card Access Control Monitor", None),
    ("USB Video Audio Capture Perekam Video dan Suara TV CCTV DVR LAPTOP", None),
    ("DVR HILOOK 8CH SSD 8 CHANNEL DVR-E08G-B", None),
    ("Samsung SSD External T7 Portable USB 3.2", "ssd"),
    ("Hikvision DS-3E0310P-E/M 8+2 Gigabit PoE Switch Hub IP Camera CCTV", "network"),
    ("Access Control Touchless Door Exit Switch", None),
    ("Paket CCTV 4 IP Camera Dengan Switch POE", None),
    ("TP-Link TL-SG108E 8-Port Gigabit Easy Smart Switch", "network"),
    ("TP-Link UE300C USB Type-C to RJ45 Gigabit Ethernet Network Adapter", "network"),
    ("Vention KEF LAN Kabel Tester Manual RJ45+RJ11 Network Ethernet", "network_tools"),
    ("Vention KEA Multi-Function Tang Crimping Tool", "network_tools"),
    ("Dell PowerEdge T150 Tower Server Xeon", "server"),
    ("Fingerspot Mesin Absensi Wajah Fingerprint Wifi Access Door Web Server", None),
    ("Synology DS223j NAS 2-Bay", "nas"),
    ("Seagate IronWolf 4TB NAS HDD", None),
    ("APC Back-UPS 650VA BX650MI-MS", "ups"),
    ("Logitech MX Keys Mini Wireless Keyboard", "keyboard"),
    ("Keyboard laptop pengganti", None),
    ("Keychron K2 Gateron Brown Switch Mechanical Keyboard", "keyboard"),
    ("Gateron Brown Switch Set for Mechanical Keyboard", None),
    ("Wacom One Pen Tablet Small CTC4110WL", "pen_tablet"),
    ("Fortinet FortiGate 40F Firewall", "firewall"),
    ("QCSMART ZigBee Human Motion PIR Sensor Tuya Security Gateway", None),
    ("Nintendo Switch OLED", None),
])
def test_product_category_rejects_lookalikes(name, expected):
    assert product_category(name) == expected


def test_source_category_alias_only_for_non_network():
    assert product_category("Acer Generic Model 123", "laptop") == "laptop"
    assert product_category("Generic Model 123", "network") is None
    assert product_category("Generic Model 123", "Komputer & Laptop/Laptop/Bisnis") is None  # path penuh bukan alias


def test_config_is_the_single_source_of_truth():
    config = load_categories()
    assert {"laptop", "monitor", "ssd", "network", "network_tools", "server", "nas", "ups", "keyboard", "pen_tablet",
            "firewall"} <= set(config.categories)
    assert category_label("network_tools") == "Peralatan instalasi jaringan"
    for rule in load_rules():
        assert set(rule["categories"]) <= set(config.categories), rule["need"]


def test_job_needs_uses_description_and_skills_not_only_title():
    operational = job_needs({"job_title": "Staf Operasional",
                             "job_description": "Memelihara jaringan kantor, konfigurasi router mikrotik, crimping kabel LAN."})
    assert {"network", "network_tools"} <= {n.category for n in operational}
    sysadmin = job_needs({"job_title": "System Administrator", "required_skills": ["VMware", "Linux Server"],
                          "qualifications": "Mengelola backup ke NAS dan UPS data center."})
    assert {"server", "nas", "ups"} <= {n.category for n in sysadmin}
    security = job_needs({"job_title": "Cyber Security Analyst", "job_description": "Mengelola firewall dan network security."})
    assert "firewall" in {n.category for n in security}
    designer = job_needs({"job_title": "Illustrator", "required_skills": ["Procreate", "Photoshop"]})
    assert "pen_tablet" in {n.category for n in designer}
    assert job_needs({"job_title": "Perawat", "job_description": "Pendampingan pasien"}) == []
    # kebutuhan dari judul saja tidak memaksakan kategori yang butuh bukti tambahan
    assert {n.category for n in job_needs({"job_title": "IT Support"})} == {"laptop"}


def test_evidence_raises_priority():
    bare = {n.category: n.priority for n in job_needs({"job_title": "Data Analyst"})}
    rich = {n.category: n.priority for n in job_needs({"job_title": "Data Analyst", "required_skills": ["SQL", "Power BI"],
                                                        "job_description": "Membangun dashboard dan analisis data."})}
    assert rich["laptop"] > bare["laptop"]


@pytest.mark.parametrize("product,category,job_text,ok", [
    ({"product_name": "Aqara Smoke Detector Fire Alarm Monitor"}, "monitor", " desain grafis ", False),
    ({"product_name": "USB Video Capture Card CCTV DVR LAPTOP"}, "laptop", " programmer ", False),
    ({"product_name": "Hikvision PoE Switch Hub IP Camera CCTV"}, "network", " network engineer vlan ", False),
    ({"product_name": "Dahua Cloud Managed Gigabit Switch PoE CCTV"}, "network", " network engineer vlan ", True),
    ({"product_name": "Hikvision PoE Switch Hub IP Camera CCTV"}, "network", " teknisi cctv instalasi kamera ", True),
    ({"product_name": "Lenovo ThinkPad E14 Laptop"}, "laptop", " programmer ", True),
    ({"product_name": "Vention LAN Tester RJ45"}, "network_tools", " it support ", True),
    ({"product_name": "Vention LAN Tester RJ45"}, "laptop", " it support ", False),
    ({"product_name": "Charger Laptop Lenovo 65W"}, "laptop", " programmer ", False),
])
def test_validate_product_for_category(product, category, job_text, ok):
    assert validate_product_for_category(product, category, job_text)[0] is ok


def test_price_and_currency_parsing():
    assert parse_price_text("Rp 3.950.000 - Rp 7.600.000") == 3950000
    assert parse_price_range("Rp 3.950.000 - Rp 7.600.000") == (3950000, 7600000)
    assert parse_price_text("Rp1.500.000,00") == 1500000
    assert parse_price_text("$199.99") == 199.99
    assert parse_price_text("gratis") is None
    assert parse_price_text(-5) is None
    assert currency_from_text("Rp 1.000") == "IDR" and currency_from_text("$12") == "USD" and currency_from_text("x") is None
