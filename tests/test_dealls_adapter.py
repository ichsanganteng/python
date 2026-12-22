"""Pengujian adapter Dealls dengan fixture HTML nyata (13 Des 2026) dan sitemap tiruan."""
from __future__ import annotations

import pytest

from src.scraper.adapters.dealls_adapter import DeallsAdapter
from src.scraper.base_scraper import StructureChangedError

URLS = [
    "https://dealls.com/loker/data-analyst-92~bithealth",
    "https://dealls.com/loker/finance-data-analyst~akulaku-group",
    "https://dealls.com/loker/senior-data-engineer~pt-x",
    "https://dealls.com/loker/admin-cluster-bekasi-raya~ruangguru",
    "https://dealls.com/loker/sales-manager-jakarta~fit-hub",
]


def test_match_urls_by_keyword_tokens():
    assert DeallsAdapter.match_urls(URLS, "data analyst", 10) == URLS[:2]
    assert DeallsAdapter.match_urls(URLS, "admin", 10) == [URLS[3]]
    assert DeallsAdapter.match_urls(URLS, "data", 10)[:3] == URLS[:3]
    assert DeallsAdapter.match_urls(URLS, "sales", 1) == [URLS[4]]
    assert DeallsAdapter.match_urls(URLS, "", 10) == []


def test_parse_detail_on_real_fixture(fixture_html):
    adapter = DeallsAdapter(client=None)
    rec = adapter.parse_detail_html(fixture_html("dealls_detail.html"),
                                    "https://dealls.com/loker/admin-cluster-bekasi-raya~ruangguru")
    assert rec["source"] == "dealls"
    assert rec["job_title"] == "Admin Cluster - Bekasi Raya"
    assert rec["company_name"] == "Ruangguru"
    assert rec["city_raw"] == "Bekasi" and rec["country_raw"] == "Indonesia"
    assert rec["job_type_raw"] == "Contract" and rec["work_mode_raw"] == "On-site"
    assert "Excel" in rec["required_skills_raw"]
    assert rec["salary_min_raw"] is None  # salaryRange null -> tidak dikarang
    assert rec["posted_date_raw"].startswith("2026-12-11")
    assert rec["job_description_raw"] and rec["qualifications_raw"]


def test_structure_change_detected():
    adapter = DeallsAdapter(client=None)
    with pytest.raises(StructureChangedError):
        adapter.parse_detail_html("<html><body>layout baru</body></html>", "https://dealls.com/loker/x~y")
    with pytest.raises(StructureChangedError):
        adapter.parse_detail_html(
            '<html><script id="__NEXT_DATA__">{"props":{"pageProps":{"dehydratedState":{"queries":[]}}}}</script></html>',
            "https://dealls.com/loker/x~y")


def test_search_uses_sitemap_and_details(monkeypatch, fixture_html):
    adapter = DeallsAdapter(client=None, max_pages=3)
    DeallsAdapter._sitemap_cache = None
    monkeypatch.setattr(adapter, "load_sitemap_urls", lambda: URLS)

    class _Resp:
        def __init__(self, text):
            self.text = text

    calls = []

    class _Client:
        stats = type("S", (), {"avg_response_ms": 100.0})()

        def get(self, url, params=None):
            calls.append(url)
            return _Resp(fixture_html("dealls_detail.html"))

    adapter.client = _Client()
    result = adapter.search("admin")
    assert result.status == "success"
    assert calls == [URLS[3]]  # hanya URL yang cocok kata kunci yang diminta
    assert len(result.records) == 1 and result.records[0]["search_keyword"] == "admin"
    assert result.pages_requested == 1  # tanpa pagination server-side
