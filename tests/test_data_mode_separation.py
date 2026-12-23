"""Mode offline hanya membaca SQLite lokal tanpa jaringan; mode live hanya memanggil provider online."""
from __future__ import annotations

import socket
import sqlite3
from contextlib import closing
from datetime import date

import pytest
import requests

from src.config import load_settings
from src.products.importer import import_snapshot
from src.products.repository import ProductRepository
from src.products.service import recommend_for_job
from tests.test_live_products import FakeProvider, _product, _service

JOB = {"job_title": "Software Engineer", "required_skills": ["Docker"], "job_description": "Membangun API."}


@pytest.fixture
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Permintaan jaringan terdeteksi pada mode offline")

    monkeypatch.setattr(requests.Session, "request", forbidden)
    monkeypatch.setattr(requests, "request", forbidden)
    monkeypatch.setattr(requests, "get", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    source = tmp_path / "scraper.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("CREATE TABLE products (source_id TEXT, source_product_id TEXT, product_name TEXT, marketplace TEXT, "
                   "product_url TEXT, price REAL, currency TEXT, specifications TEXT, scraped_at TEXT)")
        db.execute("INSERT INTO products VALUES ('fixture', '1', 'Laptop Katalog Lokal', 'Katalog Uji', "
                   "'https://katalog.test/laptop', 9000000, 'IDR', '{\"RAM\":\"16 GB\"}', '2026-12-01')")
    path = tmp_path / "products.db"
    import_snapshot(source, path)
    monkeypatch.setenv("VOICEJOB_PRODUCTS_DB_PATH", str(path))
    load_settings.cache_clear()
    yield path
    load_settings.cache_clear()


def test_offline_product_path_reads_local_catalog_without_network(catalog, no_network):
    result = recommend_for_job(JOB, "offline")
    assert result.mode == "offline" and result.status == "success"
    assert [c.name for c in result.cards] == ["Laptop Katalog Lokal"]
    assert result.cards[0].provider == "catalog" and result.provider_rows == []
    assert result.mode_label == "Dataset lokal aktif"


def test_offline_product_path_never_instantiates_live_service(catalog, no_network, monkeypatch):
    import src.products.live.service as live_module

    def boom(*args, **kwargs):
        raise AssertionError("LiveProductService tidak boleh dibuat pada mode offline")

    monkeypatch.setattr(live_module, "LiveProductService", boom)
    assert recommend_for_job(JOB, "offline").status == "success"


def test_live_product_path_does_not_read_offline_catalog(catalog, tmp_path, monkeypatch):
    def forbidden(self, categories):
        raise AssertionError("Katalog offline dibaca pada mode live")

    monkeypatch.setattr(ProductRepository, "for_categories", forbidden)
    provider = FakeProvider(products=[_product("Laptop Live Provider", "https://live.example/laptop")])
    result = recommend_for_job(JOB, "live", live_service=_service(tmp_path, provider))
    assert result.mode == "live" and result.status == "success" and provider.calls > 0
    assert [c.name for c in result.cards] == ["Laptop Live Provider"]
    assert result.cards[0].provider == "fake" and result.provider_rows
    assert result.mode_label == "Pencarian online"


def test_live_failure_is_reported_not_replaced_by_offline_data(catalog, tmp_path):
    failing = FakeProvider("down", status="failed", error="Gangguan jaringan: putus")
    result = recommend_for_job(JOB, "live", live_service=_service(tmp_path, failing))
    assert result.status == "failed" and result.cards == []
    assert result.failed_sources == ["Sumber down"]
    assert "Laptop Katalog Lokal" not in [c.name for c in result.cards]


def test_switching_mode_changes_data_path(catalog, tmp_path):
    provider = FakeProvider(products=[_product("Laptop Live Provider", "https://live.example/laptop")])
    service = _service(tmp_path, provider)
    offline = recommend_for_job(JOB, "offline", live_service=service)
    live = recommend_for_job(JOB, "live", live_service=service)
    assert [c.name for c in offline.cards] == ["Laptop Katalog Lokal"] and provider.calls == 0 or offline.cards[0].provider == "catalog"
    assert [c.name for c in live.cards] == ["Laptop Live Provider"] and provider.calls > 0
    assert offline.search_links and live.search_links, "tautan pencarian tetap tersedia sebagai fitur tambahan"


def _job(i, title):
    return {"job_id": f"kalibrr-{i}", "job_title": title, "company_name": f"PT {i}", "city": "Jakarta", "province": "DKI Jakarta",
            "source": "kalibrr", "job_url": f"https://www.kalibrr.com/c/x/jobs/{i}", "posted_date": date.today().isoformat(),
            "required_skills": ["Python"], "job_description": "Python"}


def test_pipeline_offline_mode_makes_no_network_calls(tmp_repo, no_network):
    from src.pipeline.orchestrator import VoiceJobPipeline

    tmp_repo.upsert_jobs([_job(1, "Programmer")], data_mode="offline")
    result = VoiceJobPipeline(repository=tmp_repo).run(text="Cari lowongan programmer di Jakarta", data_mode="offline")
    assert result.status == "success" and result.live_fetched_count == 0 and result.live_fallback is False
    assert [s.stage for s in result.stages if s.stage in ("web_scraping", "load_offline")] == ["load_offline"]


def test_pipeline_live_mode_calls_online_adapter_and_reports_counts(tmp_repo, monkeypatch):
    from src.pipeline import orchestrator
    from src.scraper.base_scraper import BaseScraper

    calls = []

    class FakeKalibrr(BaseScraper):
        source_code, source_name = "kalibrr", "Kalibrr (uji)"

        def __init__(self, **kwargs):
            super().__init__(client=object(), max_pages=1)

        def fetch_page(self, keyword, page, location=None):
            calls.append((keyword, page))
            return [self.new_record(job_id="kalibrr-live-1", job_title="Programmer Python", company_name="PT Live",
                                    location_raw="Jakarta", job_url="https://www.kalibrr.com/c/live/jobs/1",
                                    posted_date_raw=date.today().isoformat(), job_description_raw="Python")], 1

        def search(self, keyword, location=None, max_pages=None, progress=None):
            self.client = type("Stats", (), {"stats": type("S", (), {"avg_response_ms": 1.0})()})()
            return super().search(keyword, location, max_pages, progress)

    monkeypatch.setitem(orchestrator.ADAPTERS, "kalibrr", FakeKalibrr)
    monkeypatch.setattr(orchestrator, "save_raw", lambda *a, **k: {})
    monkeypatch.setattr(orchestrator, "save_cleaned", lambda *a, **k: {})
    monkeypatch.setattr(orchestrator, "save_quality_report", lambda *a, **k: None)
    result = orchestrator.VoiceJobPipeline(repository=tmp_repo).run(text="Cari lowongan programmer di Jakarta",
                                                                     data_mode="live", sources=["kalibrr"], max_pages=1)
    assert calls, "adapter online harus dipanggil pada mode live"
    assert result.status == "success" and result.live_fetched_count == 1 and result.live_fallback is False
    assert result.ranking.ranked[0].scored.job["job_id"] == "kalibrr-live-1"
    assert result.to_dict()["live_fetched_count"] == 1


def test_pipeline_live_mode_marks_fallback_when_nothing_fetched(tmp_repo, monkeypatch):
    from src.pipeline.orchestrator import VoiceJobPipeline
    from src.scraper.base_scraper import ScrapeResult

    tmp_repo.upsert_jobs([_job(1, "Programmer")])

    def fake_scrape(self, keywords, location, sources, max_pages, progress=None):
        return [], [ScrapeResult(source="kalibrr", search_keyword=keywords[0], status="failed",
                                 error_message="Gangguan jaringan: putus", started_at="t", finished_at="t")]

    monkeypatch.setattr(VoiceJobPipeline, "scrape", fake_scrape)
    result = VoiceJobPipeline(repository=tmp_repo).run(text="Cari programmer di Jakarta", data_mode="live")
    assert result.status == "success" and result.live_fallback is True and result.live_fetched_count == 0
