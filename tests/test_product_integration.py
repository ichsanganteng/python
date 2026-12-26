"""Uji alur pemilihan lowongan dan impor menggunakan fixture SQLite terisolasi."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from src.config import load_settings
from src.products.importer import import_snapshot
from src.products.normalization import product_category
from src.products.recommendation import job_needs, recommend_products
from src.products.repository import ProductRepository

PAGES = Path(__file__).resolve().parents[1] / "app" / "pages"


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "scraper.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE products (
            source_id TEXT, source_product_id TEXT, product_name TEXT, marketplace TEXT,
            product_url TEXT, price REAL, currency TEXT, specifications TEXT, scraped_at TEXT
        )""")
        db.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            ("fixture", "1", "Monitor Uji Desain", "Katalog Uji", "https://test.example/monitor?utm_medium=a",
             1500000, "idr", '{"panel":"IPS","color":"99% sRGB","resolusi":"1920 x 1080"}', "2026-12-01"),
            ("fixture", "2", "Laptop Uji Pengembangan", "Katalog Uji", "https://test.example/laptop",
             None, None, None, "2026-12-01"),
            ("fixture", "3", "SSD Uji Penyuntingan", "Katalog Uji", "javascript:alert(1)",
             990000, "IDR", '{"kapasitas":"1 TB","interface":"NVMe"}', "2026-12-01"),
        ])
    return path


@pytest.fixture
def catalog(tmp_path, source, monkeypatch):
    path = tmp_path / "voicejob-products.db"
    import_snapshot(source, path)
    monkeypatch.setenv("VOICEJOB_PRODUCTS_DB_PATH", str(path))
    load_settings.cache_clear()
    yield path
    load_settings.cache_clear()


def test_legacy_import_is_repeatable_and_keeps_source(tmp_path, source):
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            "fixture", "4", "Monitor Uji Salinan", "Katalog Uji", "https://TEST.example/monitor/",
            -1000, "IDR", None, "2026-12-01",
        ))
        db.execute("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            "mock", "5", "Monitor Uji Mock", "MockMarket", "https://mock.invalid/p/1",
            1000, "IDR", None, "2026-12-01",
        ))
    before = source.read_bytes()
    target = tmp_path / "products.db"
    first = import_snapshot(source, target)
    second = import_snapshot(source, target)
    assert (first.read, first.inserted, first.duplicate_url, first.rejected) == (5, 3, 1, 1)
    assert (second.inserted, second.updated, second.unchanged, second.duplicate_url) == (0, 0, 3, 1)
    assert source.read_bytes() == before
    with closing(sqlite3.connect(second.backup)) as backup:
        assert backup.execute("SELECT COUNT(*) FROM products").fetchone() == (3,)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT COUNT(*) FROM products").fetchone() == (3,)
        assert db.execute("SELECT product_url FROM products WHERE category='ssd'").fetchone() == (None,)


def test_import_keeps_newer_data_when_old_snapshot_is_replayed(tmp_path, source):
    target = tmp_path / "products.db"
    import_snapshot(source, target)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE products SET price = 2000000, scraped_at = '2026-12-15' WHERE source_product_id = '1'")
    assert import_snapshot(source, target).updated == 1
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE products SET price = 1500000, scraped_at = '2026-12-01' WHERE source_product_id = '1'")
    assert import_snapshot(source, target).unchanged == 3
    assert ProductRepository(target).for_categories({"monitor"})[0]["price"] == 2000000


def test_import_refuses_the_job_database(source, tmp_repo):
    database = tmp_repo.db_path
    with pytest.raises(ValueError, match="khusus produk"):
        import_snapshot(source, database)
    with closing(sqlite3.connect(database)) as db:
        assert "products" not in {row[0] for row in db.execute("SELECT name FROM sqlite_master")}


def test_import_rolls_back_all_updates_on_failure(tmp_path, source, monkeypatch):
    from src.products import importer

    target = tmp_path / "products.db"
    import_snapshot(source, target)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE products SET price = 2000000, scraped_at = '2026-12-15'")
    normalize = importer.normalize_product

    def fail_on_second_row(row):
        if row["source_product_id"] == "1":
            raise ValueError("Baris rusak")
        return normalize(row)

    monkeypatch.setattr(importer, "normalize_product", fail_on_second_row)
    with pytest.raises(ValueError, match="Baris rusak"):
        import_snapshot(source, target)
    products = ProductRepository(target).for_categories({"laptop", "monitor", "ssd"})
    assert {p["source_product_id"]: p["price"] for p in products} == {"1": 1500000, "2": None, "3": 990000}


def test_broad_scraper_category_does_not_override_product_identity():
    assert product_category("Monitor eksternal untuk laptop", "computing_devices") == "monitor"
    assert product_category("SSD Laptop 1 TB NVMe", "computing_devices") == "ssd"
    assert product_category("Laptop Uji dengan SSD 512 GB", "computing_devices") == "laptop"
    assert product_category("Keyboard laptop pengganti", "computing_devices") is None


def test_mapping_uses_job_details_and_verified_product_evidence(catalog):
    repository = ProductRepository(catalog)
    design = job_needs({"job_title": "Staf Kreatif", "qualifications": "Adobe Photoshop", "required_skills": []})
    products = recommend_products(design, repository)
    assert products[0].product["category"] == "monitor"
    assert products[0].specification_evidence == ("Panel IPS", "Cakupan warna dicantumkan")
    assert "adobe photoshop" in products[0].match.job_evidence
    programmer = recommend_products(job_needs({"job_title": "Programmer", "required_skills": "[]"}), repository)
    assert programmer[0].product["category"] == "laptop"
    assert programmer[0].specification_evidence == ()
    video = job_needs({"job_title": "Staf Produksi", "job_description": "Mengedit materi dengan DaVinci Resolve"})
    assert {item.product["category"] for item in recommend_products(video, repository)} == {"laptop", "ssd"}
    assert not job_needs({"job_title": "Perawat", "job_description": "Pendampingan pasien"})
    assert {item.category for item in job_needs({"job_title": "IT Support"})} == {"laptop"}
    assert {item.category for item in job_needs({"job_title": "IT Support",
                                                "qualifications": "Konfigurasi router"})} == {"laptop", "network"}


def test_audio_pipeline_can_reach_device_recommendations(tmp_repo, catalog, monkeypatch):
    from src.perception.speech_recognition import SpeechRecognizer
    from src.pipeline.orchestrator import VoiceJobPipeline
    from tests.test_speech import _wav_bytes

    tmp_repo.upsert_jobs([{
        "job_id": "kalibrr-audio", "job_title": "Programmer", "city": "Bandung", "province": "Jawa Barat",
        "source": "kalibrr", "job_url": "https://test.example/audio-job", "posted_date": date.today().isoformat(),
    }], data_mode="offline")

    class WhisperFixture:
        def transcribe(self, audio, *, language, **kwargs):
            assert audio.shape == (16000,)
            assert language == "id"
            segment = SimpleNamespace(start=0.0, end=1.0, text="Cari lowongan Programmer di Bandung",
                                      avg_logprob=-0.1, no_speech_prob=0.01)
            return iter([segment]), SimpleNamespace(language="id", language_probability=1.0)

    import faster_whisper

    monkeypatch.setattr(faster_whisper, "WhisperModel", lambda *args, **kwargs: WhisperFixture())
    audio = _wav_bytes(0.3 * np.sin(2 * np.pi * 440 * np.arange(16000) / 16000))
    pipeline = VoiceJobPipeline(repository=tmp_repo, recognizer=SpeechRecognizer("small"))
    result = pipeline.run(audio_bytes=audio, file_name="programmer.wav", input_mode="voice", data_mode="offline")
    assert result.status == "success" and result.transcription_id
    assert result.nlp.to_parameters()["city"] == "Bandung"
    selected = result.ranking.ranked[0].scored.job
    assert selected["job_id"] == "kalibrr-audio"
    assert recommend_products(job_needs(selected), ProductRepository(catalog))[0].product["category"] == "laptop"


@pytest.mark.parametrize("role,expected", [
    ("Graphic Designer", "Monitor Uji Desain"),
    ("Programmer", "Laptop Uji Pengembangan"),
])
def test_text_search_and_job_selection(role, expected, tmp_repo, catalog, monkeypatch):
    from app.components import state

    tmp_repo.upsert_jobs([{
        "job_id": "kalibrr-job",
        "job_title": role,
        "company_name": "PT Uji Lowongan",
        "city": "Bandung",
        "province": "Jawa Barat",
        "source": "kalibrr",
        "job_url": "https://test.example/job",
        "job_description": "Teks deskripsi lowongan uji.",
        "qualifications": "Kualifikasi lowongan uji.",
        "posted_date": date.today().isoformat(),
        "required_skills": ["Figma"] if role == "Graphic Designer" else [],
    }], data_mode="offline")
    monkeypatch.setattr(state, "get_repo", lambda: tmp_repo)
    search = AppTest.from_file(str(PAGES / "voice_search.py"))
    search.session_state["voice_input_tab"] = "⌨️ Input teks"
    search.run()
    search.text_area[0].set_value(f"Cari lowongan {role} di Bandung")
    next(button for button in search.button if "Cari lowongan" in button.label).click().run()
    assert not search.exception, [error.value for error in search.exception]
    result = search.session_state["pipeline_result"]
    assert result.status == "success"
    assert result.nlp.to_parameters()["city"] == "Bandung"
    assert result.nlp.to_parameters()["job_title"]
    assert result.ranking.ranked[0].scored.job["job_title"] == role
    page = AppTest.from_file(str(PAGES / "recommendations.py"))
    page.session_state["pipeline_result"] = result
    page.run()
    assert not page.exception, [error.value for error in page.exception]
    assert not any("Rekomendasi Produk" in item.value for item in page.subheader)
    picker = next(item for item in page.selectbox if item.label.startswith("Pilih lowongan"))
    picker.select("kalibrr-job").run()
    assert not page.exception, [error.value for error in page.exception]
    text_items = [item.value for item in page.text]
    assert "Teks deskripsi lowongan uji." in text_items
    assert "Kualifikasi lowongan uji." in text_items
    assert [item for item in text_items if item in ("Monitor Uji Desain", "Laptop Uji Pengembangan")][0] == expected
    assert any("Harga tidak tersedia" in item for item in text_items)
    assert any("Spesifikasi listing tidak tersedia" in item.value for item in page.caption)
    links = {link.proto.url for link in page.get("link_button") if link.proto.label == "Buka listing asli"}
    assert links == {"https://test.example/laptop", "https://test.example/monitor?utm_medium=a"}


@pytest.mark.parametrize(("title", "message"), [
    ("Programmer", "Katalog tidak memiliki produk"),
    ("Petugas Kebersihan", "untuk kebutuhan pada lowongan ini"),
])
def test_job_detail_remains_available_with_empty_catalog(title, message, source, catalog):
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("DELETE FROM products")
    empty = catalog.with_name("empty.db")
    import_snapshot(source, empty)
    assert ProductRepository(empty).for_categories({"laptop"}) == []
    load_settings()["paths"]["products_database"] = str(empty)
    page = AppTest.from_string(
        f'from app.components.job_detail import show_job_detail\nshow_job_detail({{"job_title": {title!r}}})'
    ).run()
    assert not page.exception, [error.value for error in page.exception]
    assert title in [item.value for item in page.text]
    assert any(message in banner.value for banner in page.info)
    assert not any(link.proto.label == "Buka listing asli" for link in page.get("link_button"))
