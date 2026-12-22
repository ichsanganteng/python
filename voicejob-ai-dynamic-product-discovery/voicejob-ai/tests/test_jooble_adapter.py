"""Pengujian adapter Jooble (API resmi) dengan respons tiruan; tidak melakukan permintaan jaringan."""
from __future__ import annotations

import pytest

from src.scraper.adapters.jooble_adapter import JoobleAdapter, _parse_salary_text
from src.scraper.base_scraper import StructureChangedError
from src.scraper.http_client import HttpClient, ScraperBlockedError

SAMPLE = {
    "totalCount": 2,
    "jobs": [
        {"title": "DevOps Engineer", "location": "Kota Yogyakarta, DI Yogyakarta", "snippet": "Jaga uptime & keamanan aplikasi",
         "salary": "Rp 8.000.000 - Rp 12.000.000", "source": "jobleads.com", "type": "Full-time",
         "link": "https://id.jooble.org/desc/123", "company": "PT Contoh", "updated": "2026-12-14T00:00:00", "id": 123},
        {"title": "Admin", "location": "Jakarta", "snippet": "", "salary": "", "source": "", "type": "",
         "link": "https://id.jooble.org/desc/124", "company": "", "updated": "2026-12-13", "id": 124},
        {"title": "", "link": ""},  # tidak valid -> dilewati
    ],
}


def test_skipped_without_api_key(monkeypatch):
    monkeypatch.delenv("VOICEJOB_JOOBLE_API_KEY", raising=False)
    adapter = JoobleAdapter(client=HttpClient(rate_limit_sec=0, max_retries=1))
    result = adapter.search("programmer")
    assert result.status == "skipped" and "API key" in result.error_message and result.records == []


def test_parse_response_to_records(monkeypatch):
    adapter = JoobleAdapter(client=HttpClient(rate_limit_sec=0, max_retries=1), api_key="dummy")
    monkeypatch.setattr(adapter, "_post", lambda payload: SAMPLE)
    result = adapter.search("devops", location="Yogyakarta", max_pages=1)
    assert result.status == "success" and result.total_available == 2
    assert len(result.records) == 2
    r = result.records[0]
    assert r["source"] == "jooble" and r["job_id"] == "jooble-123"
    assert r["job_title"] == "DevOps Engineer" and r["company_name"] == "PT Contoh"
    assert r["city_raw"] == "Kota Yogyakarta" and r["country_raw"] == "Indonesia"
    assert (r["salary_min_raw"], r["salary_max_raw"], r["currency_raw"]) == (8_000_000, 12_000_000, "IDR")
    assert r["job_type_raw"] == "Full-time"
    r2 = result.records[1]
    assert r2["company_name"] is None and r2["salary_min_raw"] is None and r2["job_type_raw"] is None


def test_structure_change_detected(monkeypatch):
    adapter = JoobleAdapter(client=HttpClient(rate_limit_sec=0, max_retries=1), api_key="dummy")
    monkeypatch.setattr(adapter, "_post", lambda payload: {"unexpected": True})
    with pytest.raises(StructureChangedError):
        adapter.fetch_page("x", 1)


def test_blocked_response_not_retried(monkeypatch):
    adapter = JoobleAdapter(client=HttpClient(rate_limit_sec=0, max_retries=3), api_key="dummy")
    calls = {"n": 0}

    class _Resp:
        status_code = 403
        text = "<html>Just a moment...</html>"

    def fake_post(url, json=None, timeout=None, headers=None):
        calls["n"] += 1
        return _Resp()

    monkeypatch.setattr(adapter.client.session, "post", fake_post)
    with pytest.raises(ScraperBlockedError):
        adapter._post({"keywords": "x"})
    assert calls["n"] == 1
    result = adapter.search("x")
    assert result.status == "failed" and "menolak" in result.error_message


@pytest.mark.parametrize("text,expected", [
    ("Rp 5.000.000 - Rp 8.000.000", (5_000_000, 8_000_000, "IDR")),
    ("IDR 7000000", (7_000_000, None, "IDR")),
    ("$ 1,500", (1_500, None, "USD")),
    ("", (None, None, None)),
    ("Negotiable", (None, None, None)),
])
def test_parse_salary_text(text, expected):
    assert _parse_salary_text(text) == expected
