"""Unit tests with archived Tokopedia catalog data. No live access is simulated as evidence."""
from __future__ import annotations

import json

import pytest
import requests

from src.products.live.base import (
    STATUS_AUTH_ERROR, STATUS_BLOCKED, STATUS_EMPTY, STATUS_FAILED, STATUS_NOT_CONFIGURED, STATUS_RATE_LIMITED, STATUS_SKIPPED,
)
from src.products.live.service import build_providers
from src.products.live.tokopedia import TokopediaProvider, normalize_tokopedia_product
from src.products.recommendation import NeedMatch
from tests.test_live_products import FakeProvider, _service


# Archived catalog row, source record PRD-TOK-875A44EB0B.
SWITCH = {
    "product_id": "PRD-TOK-875A44EB0B",
    "product_name": "Hikvision DS-3E0505P-E 4 Port Gigabit Unmanaged POE Switch IP Camera CCTV",
    "brand": "Hikvision",
    "price": 726000.0,
    "currency": "IDR",
    "seller_name": "MyOnlineCCTV",
    "product_url": "https://www.tokopedia.com/myonlinecctv/hikvision-ds-3e0505p-e-4-port-gigabit-unmanaged-poe-switch-1737148811742971429",
    "scraped_at": "2026-11-30T22:20:07+07:00",
}


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("VOICEJOB_TOKOPEDIA_FEED_URL", "https://catalog.example.org/products")
    monkeypatch.setenv("VOICEJOB_TOKOPEDIA_FEED_TOKEN", "unit-test-token")
    return TokopediaProvider(rate_limit_sec=0)


def response(code=200, body=None, **headers):
    result = requests.Response()
    result.status_code = code
    result._content = json.dumps(body).encode()
    result.headers.update(headers)
    return result


def test_tokopedia_is_primary_and_consumer_site_is_not_configurable(provider, monkeypatch):
    assert [p.code for p in build_providers()][:2] == ["tokopedia", "plazait"]
    assert provider.is_configured()
    monkeypatch.delenv("VOICEJOB_TOKOPEDIA_FEED_TOKEN")
    assert not TokopediaProvider().is_configured()
    monkeypatch.setenv("VOICEJOB_TOKOPEDIA_FEED_TOKEN", "unit-test-token")
    monkeypatch.setenv("VOICEJOB_TOKOPEDIA_FEED_URL", "https://www.tokopedia.com/search")
    assert TokopediaProvider().search("switch", "network").status == STATUS_NOT_CONFIGURED


def test_normalizes_archived_product_with_a_different_category_label():
    row = {**SWITCH, "category": "Elektronik dari mitra", "subcategory": "Networking Accessories", "price": "Rp 726.000"}
    product = normalize_tokopedia_product(row, "switch ethernet", "fetch-time").as_record()
    for field in ("product_id", "product_name", "brand", "price", "currency", "seller_name", "product_url", "scraped_at"):
        assert product[field] == SWITCH[field]
    assert product["category"] == "security_networking"
    assert product["subcategory"] == row["subcategory"]
    assert product["marketplace"] == "Tokopedia"
    assert product["keyword_used"] == "switch ethernet"
    assert product["extra"]["source_category"] == row["category"]


def test_feed_request_and_pagination_with_archived_product(provider, monkeypatch):
    requests_sent = []

    def post(url, **kwargs):
        requests_sent.append((url, kwargs))
        if len(requests_sent) == 1:
            return response(body={"products": [], "next_cursor": "page-2"})
        return response(body={"products": [SWITCH]})

    monkeypatch.setattr(provider.client.session, "post", post)
    result = provider.search("switch ethernet", "network")
    assert result.ok and result.products_found == 1 and result.products[0].product_id == SWITCH["product_id"]
    url, first = requests_sent[0]
    assert url == provider.endpoint
    assert first["headers"]["Authorization"] == "Bearer unit-test-token"
    assert first["allow_redirects"] is False
    assert first["json"] != requests_sent[1][1]["json"]
    assert requests_sent[1][1]["json"] == {"keyword": "switch ethernet", "limit": 10, "cursor": "page-2"}


@pytest.mark.parametrize(("code", "expected"), [(401, STATUS_AUTH_ERROR), (403, STATUS_BLOCKED), (429, STATUS_RATE_LIMITED),
                                                 (302, STATUS_FAILED), (200, STATUS_EMPTY)])
def test_feed_reports_http_and_empty_responses(provider, monkeypatch, code, expected):
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        return response(code, {"products": []}, **{"Retry-After": "120"})

    monkeypatch.setattr(provider, "post_json", post)
    assert provider.search("switch ethernet", "unknown").status == STATUS_SKIPPED
    result = provider.search("switch ethernet", "network")
    assert result.status == expected
    assert result.products_found == 0
    if code == 429:
        assert provider.search("router", "network").status == STATUS_RATE_LIMITED
    assert len(calls) == 1


def test_archived_product_ranking_dedup_and_secondary_failure(provider, tmp_path, monkeypatch):
    duplicate = {**SWITCH, "product_url": SWITCH["product_url"] + "?utm_source=archive"}
    monkeypatch.setattr(provider, "post_json", lambda *args, **kwargs: response(body={"products": [SWITCH, duplicate]}))
    other = FakeProvider("secondary", status=STATUS_BLOCKED, error="HTTP 403")
    service = _service(tmp_path, provider, other, settings_override={"max_keywords": 1})
    need = NeedMatch("Switch jaringan", "network", (), 1, "", (), keywords_id=("switch ethernet",))
    cctv = service.recommend({"job_description": "Membangun jaringan CCTV"}, [need])
    assert cctv.status == "partial" and cctv.failed_sources == ["Sumber secondary"]
    assert cctv.providers_active == ["Tokopedia"] and cctv.products_found == 2 and cctv.duplicates == 1
    assert [r.product["product_id"] for r in cctv.recommendations] == [SWITCH["product_id"]]
    assert service.cache.stats()["entries"] == 0
    unrelated = service.recommend({"job_description": "Membangun jaringan kantor"}, [need])
    assert unrelated.recommendations == [] and unrelated.rejected
