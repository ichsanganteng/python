"""Pengujian adapter Karirhub Kemnaker dengan fixture HTML nyata (18 Des 2026); tanpa permintaan jaringan."""
from __future__ import annotations

from datetime import date

import pytest

from src.scraper.adapters.karirhub_adapter import (
    KarirhubAdapter,
    parse_salary_text,
    relative_to_date,
    split_location,
)
from src.scraper.base_scraper import StructureChangedError
from src.scraper.data_cleaner import clean_records
from src.scraper.http_client import HttpClient


def test_listing_parser_on_real_fixture(fixture_html):
    adapter = KarirhubAdapter(client=None, fetch_details=False)
    cards = adapter.parse_listing_html(fixture_html("karirhub_listing.html"))
    assert len(cards) == 18
    c = cards[0]
    assert c["job_id"].startswith("karirhub-") and len(c["job_id"]) == len("karirhub-") + 36
    assert c["job_url"].startswith("https://karirhub.kemnaker.go.id/lowongan-dalam-negeri/lowongan/")
    assert c["job_title"] and c["company_name"] and c["expired_date_raw"] and c["country_raw"] == "Indonesia"
    assert any(x["salary_min_raw"] for x in cards)  # sebagian kartu mencantumkan kisaran gaji
    assert len({x["job_url"] for x in cards}) == 18


def test_detail_parser_on_real_fixtures(fixture_html):
    adapter = KarirhubAdapter(client=None, fetch_details=False)
    d = adapter.parse_detail_html(fixture_html("karirhub_detail.html"), "https://x")
    assert d["job_title"] == "Analis ERP" and d["company_name"] == "Pt Intikom Berlian Mustika"
    assert d["category_raw"] == "TI, Systems Analyst" and d["job_type_raw"] == "Contract"
    assert (d["salary_min_raw"], d["salary_max_raw"], d["currency_raw"]) == (12_000_000, 13_000_000, "IDR")
    assert d["education_level_raw"] == "Sarjana" and d["years_of_experience_raw"] == "3 Tahun"
    assert d["expired_date_raw"] == "17 Apr 2027" and "Business" in d["job_description_raw"]
    d2 = adapter.parse_detail_html(fixture_html("karirhub_detail_backend.html"), "https://y")
    assert d2["city_raw"] == "Jakarta Pusat" and d2["province_raw"] == "DKI Jakarta"
    assert d2["salary_min_raw"] is None  # "Dirahasiakan" tidak dikarang
    assert d2["years_of_experience_raw"] is None  # "Tidak ditentukan"
    assert d2["company_industry"] == "IT & Telecommunication" and d2["qualifications_raw"]


def test_structure_change_detection():
    adapter = KarirhubAdapter(client=None, fetch_details=False)
    with pytest.raises(StructureChangedError):
        adapter.parse_listing_html("<html><body><p>layout baru</p></body></html>")
    with pytest.raises(StructureChangedError):
        adapter.parse_detail_html("<html><body><div>tanpa judul</div></body></html>")


def test_records_clean_into_schema(fixture_html):
    adapter = KarirhubAdapter(client=None, fetch_details=False)
    cards = adapter.parse_listing_html(fixture_html("karirhub_listing.html"))
    rec = adapter.new_record(**cards[0])
    rec.update(adapter.parse_detail_html(fixture_html("karirhub_detail_backend.html")))
    rec["search_keyword"] = "backend"
    cleaned, report = clean_records([rec])
    assert report.cleaned_count == 1 and report.invalid_count == 0
    job = cleaned[0]
    assert job["source"] == "karirhub" and job["city"] == "Jakarta Pusat" and job["province"] == "DKI Jakarta"
    assert job["education_level"] == "S1" and job["job_type"] == "Contract" and job["expired_date"] == "2027-02-16"
    assert job["salary_min"] is None and job["is_expired"] is False and "Java" in job["required_skills"]


def test_title_matching_and_match_all():
    m = KarirhubAdapter.title_matches
    assert m("Backend Developer", "backend developer") and m("Backend Developer", "developer")
    assert m("Staff Admin Gudang", "admin") and not m("Backend Developer", "data analyst")
    assert m("Apa saja", "*") and not m("", "admin")


def test_helpers():
    assert parse_salary_text("Rp\xa019\xa0jt-Rp\xa020\xa0jt") == (19_000_000, 20_000_000)
    assert parse_salary_text("Rp 4.500.000") == (4_500_000, None)
    assert parse_salary_text("Dirahasiakan") == (None, None)
    today = date(2026, 12, 18)
    assert relative_to_date("sekitar 2 jam yang lalu", today) == "2026-12-18"
    assert relative_to_date("3 hari yang lalu", today) == "2026-12-15"
    assert relative_to_date("tanpa info", today) is None
    assert split_location("Kota Adm. Jakarta Pusat, DKI Jakarta") == ("Jakarta Pusat", "DKI Jakarta")
    assert split_location("Kabupaten Sleman, DI Yogyakarta") == ("Sleman", "DI Yogyakarta")
    assert split_location("Indonesia") == (None, None)


def test_pagination_continues_when_page_has_no_matching_title(fixture_html, monkeypatch):
    listing = fixture_html("karirhub_listing.html")
    adapter = KarirhubAdapter(client=HttpClient(rate_limit_sec=0, max_retries=1), max_pages=3, fetch_details=False)
    pages = []

    class _Resp:
        def __init__(self, text):
            self.text = text

    def fake_get(url, params=None):
        pages.append(params["page"])
        return _Resp(listing if params["page"] < 3 else "<html><body><h1>Lowongan</h1><p>lowongan-dalam-negeri</p></body></html>")

    monkeypatch.setattr(adapter.client, "get", fake_get)
    result = adapter.search("posisi yang tidak ada", max_pages=3)
    assert pages == [1, 2, 3] and result.records == [] and result.pages_success == 3


def test_search_skips_known_urls_and_limits_details(fixture_html, monkeypatch):
    listing = fixture_html("karirhub_listing.html")
    detail = fixture_html("karirhub_detail_backend.html")
    adapter = KarirhubAdapter(client=HttpClient(rate_limit_sec=0, max_retries=1), max_pages=1, max_details_per_page=3)
    cards = adapter.parse_listing_html(listing)
    adapter.skip_urls = {cards[0]["job_url"], cards[1]["job_url"]}
    calls = []

    class _Resp:
        def __init__(self, text):
            self.text = text

    def fake_get(url, params=None):
        calls.append(url)
        return _Resp(listing if url.endswith("/lowongan") else detail)

    monkeypatch.setattr(adapter.client, "get", fake_get)
    result = adapter.search("*", max_pages=1)
    assert result.status == "success" and len(result.records) == 3
    assert result.records_skipped_known == 2
    assert sum(1 for u in calls if "/lowongan/" in u) == 3  # hanya 3 detail diunduh
    assert all(r["job_url"] not in adapter.skip_urls for r in result.records)
