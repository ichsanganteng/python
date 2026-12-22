"""Pengujian adapter Remotive (API resmi) dengan respons nyata yang dipangkas (18 Des 2026); tanpa jaringan."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.nlp.dictionaries import REMOTE_GLOBAL_COUNTRY
from src.scraper.adapters.remotive_adapter import RemotiveAdapter, parse_remotive_salary
from src.scraper.base_scraper import StructureChangedError
from src.scraper.data_cleaner import clean_records
from src.scraper.http_client import HttpClient

FIXTURE = Path(__file__).parent / "fixtures" / "remotive_sample.json"


class _Resp:
    def __init__(self, payload):
        self._payload = payload
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    a = RemotiveAdapter(client=HttpClient(rate_limit_sec=0, max_retries=1), cache_hours=6,
                        cache_path=tmp_path / "remotive.json")
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    calls = {"n": 0}

    def fake_get(url, params=None):
        calls["n"] += 1
        return _Resp(payload)

    monkeypatch.setattr(a.client, "get", fake_get)
    a._calls = calls
    return a


def test_only_jobs_open_to_indonesia_are_kept(adapter):
    result = adapter.search("*")
    assert result.status == "success" and result.total_available == 3
    assert len(result.records) == 2 and adapter.ineligible_count == 1  # "USA, Canada" dilewati
    r = result.records[0]
    assert r["source"] == "remotive" and r["work_mode_raw"] == "Remote" and r["job_url"].startswith("https://remotive.com/")
    assert r["country_raw"] == "Worldwide" and r["job_type_raw"] == "Full-time"


def test_cache_prevents_repeated_requests(adapter):
    adapter.search("*")
    adapter.search("*")
    assert adapter._calls["n"] == 1 and adapter.served_from_cache is True
    assert adapter.cache_path.exists()


def test_keyword_filter_uses_title_tags_category(adapter):
    assert adapter.search("office assistant").records and not adapter.search("perawat").records


def test_structure_change(adapter, monkeypatch):
    monkeypatch.setattr(adapter.client, "get", lambda url, params=None: _Resp({"unexpected": 1}))
    adapter.cache_path.unlink(missing_ok=True)
    with pytest.raises(StructureChangedError):
        adapter.fetch_page("x", 1)


def test_cleaner_keeps_remote_worldwide_without_fabricating_location(adapter):
    records = adapter.search("*").records
    for r in records:
        r["search_keyword"] = "x"
    cleaned, report = clean_records(records)
    assert report.invalid_count == 0 and report.cleaned_count == 2
    job = cleaned[0]
    assert job["country"] == REMOTE_GLOBAL_COUNTRY and job["city"] is None and job["province"] is None
    assert job["work_mode"] == "Remote" and job["currency"] == "USD" and job["salary_period"] == "year"


@pytest.mark.parametrize("text,expected", [
    ("$170k - $200k", (170_000, 200_000, "year", "USD")),
    ("$35,3k- $52k", (35_300, 52_000, "year", "USD")),
    ("$25/hour", (25, None, "hour", "USD")),
    ("€4,000 per month", (4_000, None, "month", "EUR")),
    ("", (None, None, None, None)),
])
def test_salary_parser(text, expected):
    assert parse_remotive_salary(text) == expected
