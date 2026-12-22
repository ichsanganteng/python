"""Pengujian scraper: parser adapter (fixture HTML nyata), data cleaner, exporter, retry HTTP."""
from __future__ import annotations

from datetime import date

import pytest
import requests

from src.scraper.adapters.kalibrr_adapter import KalibrrAdapter
from src.scraper.adapters.lokerindonesia_adapter import LokerIndonesiaAdapter
from src.scraper.base_scraper import StructureChangedError
from src.scraper.data_cleaner import (
    clean_record,
    clean_records,
    infer_category,
    is_valid_url,
    normalize_education,
    normalize_experience,
    normalize_job_type,
    normalize_work_mode,
)
from src.scraper.http_client import HttpClient, ScraperBlockedError, ScraperNetworkError


# ---------------------------------------------------------------- adapters
def test_kalibrr_parser_on_real_fixture(fixture_html):
    adapter = KalibrrAdapter(client=None)
    records, total = adapter.parse_search_html(fixture_html("kalibrr_search.html"))
    assert total == 1035
    assert len(records) == 15
    r = records[0]
    assert r["source"] == "kalibrr" and r["job_url"].startswith("https://www.kalibrr.com/id-ID/c/")
    assert r["job_title"] and r["company_name"]
    assert r["country_raw"] == "Indonesia"
    assert any(x["salary_min_raw"] for x in records)  # setidaknya satu lowongan mencantumkan gaji
    assert any(x["education_level_raw"] == "S1" for x in records)


def test_kalibrr_structure_change_detection():
    adapter = KalibrrAdapter(client=None)
    with pytest.raises(StructureChangedError):
        adapter.parse_search_html("<html><body><p>layout baru tanpa __NEXT_DATA__</p></body></html>")
    with pytest.raises(StructureChangedError):
        adapter.parse_search_html('<html><script id="__NEXT_DATA__">{"props":{"pageProps":{}}}</script></html>')


def test_lokerindonesia_search_and_detail_parser(fixture_html):
    adapter = LokerIndonesiaAdapter(client=None, fetch_details=False)
    cards = adapter.parse_search_html(fixture_html("lokerindonesia_search.html"))
    assert len(cards) >= 4
    assert all(c["job_url"].endswith(".html") for c in cards)
    assert cards[0]["job_title"] == "Laravel Programmer"
    assert cards[0]["education_level_raw"] == "SMA/SMK/STM"
    detail = adapter.parse_detail_html(fixture_html("lokerindonesia_detail.html"))
    assert detail["company_name"] == "PT Jago Talenta Indonesia"
    assert detail["salary_min_raw"] == 2000000 and detail["salary_max_raw"] == 5000000
    assert detail["city_raw"] == "Bandung"
    assert detail["posted_date_raw"] == "2023-11-21"


def test_lokerindonesia_structure_change_detection():
    adapter = LokerIndonesiaAdapter(client=None, fetch_details=False)
    with pytest.raises(StructureChangedError):
        adapter.parse_detail_html("<html><body>tidak ada json-ld</body></html>")
    with pytest.raises(StructureChangedError):
        adapter.parse_search_html("<html><body>halaman berubah total</body></html>")


# ----------------------------------------------------------------- cleaner
def test_normalizers():
    assert normalize_job_type("Full time") == "Full-time"
    assert normalize_job_type("FULL_TIME") == "Full-time"
    assert normalize_job_type("Kontrak") == "Contract"
    assert normalize_work_mode("WFH") == "Remote"
    assert normalize_work_mode(None, "Posisi ini hybrid 3 hari di kantor") == "Hybrid"
    assert normalize_education("SMA/SMK/STM") == "SMA"
    assert normalize_education("Sarjana / S1") == "S1"
    assert normalize_education("code:999") is None
    assert normalize_experience("Lulusan Baru / Junior") == "Fresh graduate"
    assert normalize_experience(None, "Senior Backend Engineer") == "Senior"
    assert normalize_experience(None, "Staff Admin", 3.0) == "Mid level"
    assert is_valid_url("https://x.id/a") and not is_valid_url("javascript:alert(1)")
    assert infer_category("Laravel Programmer", None) == "Software Development"
    assert infer_category("Staff Penagihan", "Legal") == "Legal"
    assert infer_category("Perawat IGD", None) == "Healthcare"


def _raw(**over):
    base = {
        "job_id": "kalibrr-1", "job_title": "<b>Backend Developer</b>", "company_name": "PT Contoh",
        "location_raw": "South Jakarta, DKI Jakarta, Indonesia", "job_type_raw": "Full time", "work_mode_raw": None,
        "education_level_raw": "S1", "experience_level_raw": "Fresh graduate", "salary_min_raw": 5000000,
        "salary_max_raw": 8000000, "salary_period_raw": "month", "currency_raw": "IDR",
        "job_description_raw": "<ul><li>Membangun REST API dengan Laravel</li><li>Docker</li></ul>",
        "qualifications_raw": "<p>Pengalaman 2 tahun, menguasai MySQL</p>", "posted_date_raw": "2026-12-01",
        "expired_date_raw": "2027-01-30", "source": "kalibrr", "job_url": "https://www.kalibrr.com/id-ID/c/x/jobs/1/s",
        "search_keyword": "backend", "scraped_at": "2026-12-13T00:00:00+00:00", "country_raw": "Indonesia",
    }
    base.update(over)
    return base


def test_clean_record_normalizes_everything():
    rec, reason = clean_record(_raw(), today=date(2026, 12, 13))
    assert reason is None
    assert rec["job_title"] == "Backend Developer"
    assert rec["city"] == "Jakarta Selatan" and rec["province"] == "DKI Jakarta" and rec["country"] == "Indonesia"
    assert rec["job_type"] == "Full-time" and rec["education_level"] == "S1"
    assert rec["salary_min"] == 5_000_000 and rec["currency"] == "IDR" and rec["salary_period"] == "month"
    assert "<" not in rec["job_description"] and "Laravel" in rec["required_skills"] and "Docker" in rec["required_skills"]
    assert rec["years_of_experience"] == 2.0
    assert rec["is_expired"] is False and rec["fingerprint"]


def test_clean_record_rejects_invalid_and_foreign():
    assert clean_record(_raw(job_title=""))[1] == "judul kosong"
    assert clean_record(_raw(job_url="bukan url"))[1] == "url tidak valid"
    assert clean_record(_raw(location_raw="Singapore", country_raw="Singapore"))[1] == "lokasi di luar indonesia"


def test_clean_record_missing_salary_stays_null_and_expired_flag():
    rec, _ = clean_record(_raw(salary_min_raw=None, salary_max_raw=None, salary_period_raw=None, currency_raw=None,
                               expired_date_raw="2026-01-01"), today=date(2026, 12, 13))
    assert rec["salary_min"] is None and rec["salary_max"] is None and rec["currency"] is None
    assert rec["is_expired"] is True


def test_clean_records_dedup_and_report():
    rows = [_raw(), _raw(job_id="kalibrr-2"),  # url sama -> duplikat
            _raw(job_id="lokerindonesia-x", job_url="https://www.lokerindonesia.com/a/b/lowongan-kerja-x.html",
                 source="lokerindonesia"),  # fingerprint sama (judul+perusahaan+kota) -> duplikat lintas sumber
            _raw(job_id="k3", job_url="https://www.kalibrr.com/id-ID/c/x/jobs/3/s", job_title="Data Analyst"),
            _raw(job_id="k4", job_url="", job_title="Invalid")]
    cleaned, report = clean_records(rows)
    assert report.raw_count == 5 and report.invalid_count == 1 and report.duplicate_count == 2
    assert report.cleaned_count == 2 == len(cleaned)
    assert 0 <= report.completeness_pct["salary_min"] <= 100 and report.processing_time_ms >= 0


# ------------------------------------------------------------- http client
class _FakeResponse:
    def __init__(self, status: int, text: str = "ok"):
        self.status_code = status
        self.text = text
        self.url = "http://test"
        self.headers = {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


def test_http_client_retries_then_fails(monkeypatch):
    client = HttpClient(rate_limit_sec=0, timeout_sec=1, max_retries=3, backoff_factor=1)
    calls = {"n": 0}

    def fake_get(url, params=None, timeout=None):
        calls["n"] += 1
        raise requests.ConnectionError("koneksi terputus")

    monkeypatch.setattr(client.session, "get", fake_get)
    monkeypatch.setattr("time.sleep", lambda s: None)
    with pytest.raises(ScraperNetworkError):
        client.get("http://test")
    assert calls["n"] == 3


def test_http_client_blocked_not_retried(monkeypatch):
    client = HttpClient(rate_limit_sec=0, timeout_sec=1, max_retries=3, backoff_factor=1)
    calls = {"n": 0}

    def fake_get(url, params=None, timeout=None):
        calls["n"] += 1
        return _FakeResponse(403)

    monkeypatch.setattr(client.session, "get", fake_get)
    with pytest.raises(ScraperBlockedError):
        client.get("http://test")
    assert calls["n"] == 1


def test_http_client_recovers_after_server_error(monkeypatch):
    client = HttpClient(rate_limit_sec=0, timeout_sec=1, max_retries=3, backoff_factor=1)
    seq = [_FakeResponse(503), _FakeResponse(200, "sukses")]
    monkeypatch.setattr(client.session, "get", lambda url, params=None, timeout=None: seq.pop(0))
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert client.get("http://test").text == "sukses"
    assert client.stats.requests_made == 2 and client.stats.requests_success == 1


def test_adapter_search_handles_network_failure(monkeypatch):
    adapter = KalibrrAdapter(client=HttpClient(rate_limit_sec=0, max_retries=1), max_pages=2)
    monkeypatch.setattr(adapter.client, "get", lambda *a, **k: (_ for _ in ()).throw(ScraperNetworkError("putus")))
    result = adapter.search("programmer")
    assert result.status == "failed" and "jaringan" in result.error_message.lower()
    assert result.records == []
