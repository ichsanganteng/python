"""Provider live, cache ber-TTL, penanganan kegagalan, dan layanan rekomendasi live (tanpa jaringan nyata)."""
from __future__ import annotations

from pathlib import Path

import pytest
import requests

from src.products.live.base import (
    STATUS_AUTH_ERROR, STATUS_BLOCKED, STATUS_EMPTY, STATUS_FAILED, STATUS_NOT_CONFIGURED, STATUS_RATE_LIMITED,
    STATUS_SUCCESS, STATUS_TIMEOUT, BaseProductProvider, LiveProduct, ProviderResult,
)
from src.products.live.cache import LiveProductCache
from src.products.live.plazait import PlazaITProvider, StructureChangedError, parse_listing, parse_product_jsonld
from src.products.live.service import LiveProductService
from src.products.recommendation import job_needs
from src.scraper.http_client import ScraperBlockedError, ScraperNetworkError

FIXTURES = Path(__file__).parent / "fixtures"
JOB = {"job_title": "Software Engineer", "required_skills": ["Docker", "Git"], "job_description": "Membangun API dan CI/CD."}


def _product(name, url, provider="fake", category="laptop", **extra) -> LiveProduct:
    base = dict(provider=provider, source_name=f"Sumber {provider}", marketplace=f"Toko {provider}", product_name=name,
                product_url=url, price=10_000_000, currency="IDR", image_url="https://img.example/x.jpg",
                category=category, fetched_at="2026-12-20T10:00:00+00:00")
    base.update(extra)
    return LiveProduct(**base)


class FakeProvider(BaseProductProvider):
    source_quality = 2
    requires_network = False

    def __init__(self, code="fake", products=None, status=STATUS_SUCCESS, error=None, configured=True, raise_exc=None):
        super().__init__({"enabled": True})
        self.code, self.name = code, f"Sumber {code}"
        self._products, self._status, self._error, self._configured, self._raise = products or [], status, error, configured, raise_exc
        self.calls = 0

    def is_configured(self) -> bool:
        return self._configured

    def search(self, keyword: str, category: str, limit: int = 10) -> ProviderResult:
        self.calls += 1
        if self._raise:
            raise self._raise
        products = [LiveProduct(**{**p.as_record(), "category": category, "keyword": keyword, "provider": self.code,
                                   "source_name": self.name}) for p in self._products if p.category == category]
        return self.result(keyword, category, self._status, products=products, error_message=self._error)


def _service(tmp_path, *providers, settings_override=None):
    settings = {"products": {"live": {"enabled": True, "limit": 6, "max_keywords": 6, "max_keywords_per_category": 2,
                                      "results_per_keyword": 10, "cache_ttl_minutes": 60, "cache_max_entries": 50}}}
    if settings_override:
        settings["products"]["live"].update(settings_override)
    cache = LiveProductCache(tmp_path / "cache.db", ttl_minutes=60, max_entries=50)
    return LiveProductService(providers=list(providers), cache=cache, settings=settings)


# --------------------------------------------------------------------------- Plaza IT parser
def test_plazait_listing_parser_reads_cards_prices_stock(fixture_html):
    products = parse_listing(fixture_html("plazait_listing.html"), category="ssd", keyword="ssd eksternal")
    assert [p.product_name for p in products] == ["Samsung SSD External T7 Portable USB 3.2 Black",
                                                  "Sandisk SSD Portable Extreme 500 USB 3.0", "Casing SSD NVMe Enclosure USB-C"]
    first = products[0]
    assert first.product_url == "https://www.plazait.co.id/product/samsung-ssd-external-t7-portable-usb-32"
    assert (first.price, first.price_max, first.currency) == (3950000, 7600000, "IDR")
    assert first.image_url.startswith("https://www.plazait.co.id/uploads/")
    assert first.availability == "in_stock" and first.extra["sold"] == 4
    assert products[1].availability == "out_of_stock" and products[1].price == 1250000
    assert first.extra["source_category"] == "Penyimpanan/SSD Eksternal"


def test_plazait_listing_parser_detects_structure_change():
    with pytest.raises(StructureChangedError):
        parse_listing("<html><body><div class='other'>Rp 1.000</div></body></html>", category="ssd", keyword="x")
    assert parse_listing("<html><body>Tidak ada produk pada kategori ini</body></html>", category="ssd", keyword="x") == []


def test_plazait_product_jsonld(fixture_html):
    item = parse_product_jsonld(fixture_html("plazait_product.html"))
    assert item["name"] == "Ruijie RG-POE-AT30 PoE Adapter Gigabit"
    assert item["offers"]["price"] == "320000" and item["brand"]["name"] == "RUijie"


def test_plazait_provider_reports_network_failures_without_bypass(monkeypatch):
    provider = PlazaITProvider({"enabled": True, "max_pages": 1})
    monkeypatch.setattr(provider, "fetch_page", lambda url: (_ for _ in ()).throw(ScraperBlockedError("Akses ditolak oleh server (HTTP 403).")))
    result = provider.search("ssd eksternal 1tb", "ssd")
    assert result.status == STATUS_BLOCKED and "403" in result.error_message and result.products == []
    monkeypatch.setattr(provider, "fetch_page", lambda url: (_ for _ in ()).throw(ScraperNetworkError("Permintaan gagal setelah 2 percobaan: Timeout")))
    result = provider.search("ssd eksternal 1tb", "ssd")
    assert result.status == STATUS_TIMEOUT
    monkeypatch.setattr(provider, "fetch_page", lambda url: (_ for _ in ()).throw(requests.ConnectionError("putus")))
    assert provider.search("ssd eksternal 1tb", "ssd").status == STATUS_FAILED
    assert provider.search("pen tablet", "pen_tablet").status == "skipped"


def test_plazait_provider_parses_fixture_and_filters_by_keyword(monkeypatch, fixture_html):
    provider = PlazaITProvider({"enabled": True, "max_pages": 1})
    monkeypatch.setattr(provider, "fetch_page", lambda url: fixture_html("plazait_listing.html"))
    result = provider.search("ssd portable samsung", "ssd", limit=5)
    assert result.status == STATUS_SUCCESS and result.products[0].product_name.startswith("Samsung")
    assert result.request_url.startswith("https://www.plazait.co.id/product/kategori/?kategori_path=")


def test_plazait_stops_after_rate_limit(monkeypatch):
    provider = PlazaITProvider(rate_limit_sec=0)
    response = requests.Response()
    response.status_code = 429
    response.headers["Retry-After"] = "60"
    requests_sent = []

    def get(*args, **kwargs):
        requests_sent.append(1)
        return response

    monkeypatch.setattr(provider.client.session, "get", get)
    assert provider.search("laptop lenovo", "laptop").status == STATUS_RATE_LIMITED
    assert provider.search("laptop hp", "laptop").status == STATUS_RATE_LIMITED
    assert len(requests_sent) == 1


# --------------------------------------------------------------------------- layanan live
def test_service_validates_dedupes_and_ranks(tmp_path):
    products = [
        _product("Lenovo ThinkPad E14 Laptop 16GB RAM 512GB SSD", "https://toko.example/thinkpad?utm_source=a", brand="Lenovo",
                 description="Laptop bisnis RAM 16 GB SSD NVMe"),
        _product("Lenovo ThinkPad E14 Laptop 16GB RAM 512GB SSD", "https://toko.example/thinkpad"),  # duplikat URL kanonis
        _product("USB Video Capture Card CCTV DVR LAPTOP", "https://toko.example/capture"),           # bukan laptop
        _product("Charger Laptop Lenovo 65W", "https://toko.example/charger"),                        # aksesori
        _product("Asus Vivobook 14 Laptop", "javascript:alert(1)"),                                   # URL tidak valid
        _product("Dell Monitor 24 inch FHD IPS", "https://toko.example/monitor", category="monitor"),
        _product("Logitech MX Keys Keyboard", "https://toko.example/kb", category="keyboard"),
    ]
    provider = FakeProvider(products=products)
    result = _service(tmp_path, provider).recommend(JOB, job_needs(JOB))
    assert result.status == "success", result.message
    names = [r.product["product_name"] for r in result.recommendations]
    assert names[0].startswith("Lenovo ThinkPad"), names
    assert {r.need.category for r in result.recommendations} == {"laptop", "monitor", "keyboard"}
    assert result.duplicates >= 1
    rejected = dict(result.rejected)
    assert "USB Video Capture Card CCTV DVR LAPTOP" in rejected and "Charger Laptop Lenovo 65W" in rejected
    assert any("URL produk tidak valid" in reason for reason in rejected.values())
    assert all(r.reason for r in result.recommendations)
    assert result.keywords and provider.calls == len(result.keywords)
    rows = result.provider_rows()
    assert rows and rows[0]["Sumber"] == "Sumber fake" and rows[0]["Status"] == "berhasil"


def test_service_partial_and_failed_statuses(tmp_path):
    good = FakeProvider("good", [_product("Acer Aspire 5 Laptop", "https://toko.example/acer")])
    bad = FakeProvider("bad", status=STATUS_FAILED, error="Gangguan jaringan: putus")
    result = _service(tmp_path, good, bad).recommend(JOB, job_needs(JOB))
    assert result.status == "partial" and "Sumber bad" in result.failed_sources and result.recommendations
    assert "Sumber bad" in result.message
    only_bad = _service(tmp_path / "b", FakeProvider("bad", status=STATUS_FAILED, error="putus"),
                        FakeProvider("blocked", status=STATUS_BLOCKED, error="403")).recommend(JOB, job_needs(JOB))
    assert only_bad.status == "failed" and only_bad.recommendations == []
    assert {"Sumber bad", "Sumber blocked"} <= set(only_bad.failed_sources)
    assert only_bad.from_cache_count == 0
    assert LiveProductCache(tmp_path / "b" / "cache.db").stats()["entries"] == 0, "kegagalan tidak boleh di-cache"


def test_service_without_configured_provider_and_without_needs(tmp_path):
    unconfigured = FakeProvider("api", configured=False)
    result = _service(tmp_path, unconfigured).recommend(JOB, job_needs(JOB))
    assert result.status == "no_provider" and unconfigured.calls == 0
    assert result.providers_unconfigured and result.providers_unconfigured[0][0] == "Sumber api"
    assert _service(tmp_path, FakeProvider()).recommend({"job_title": "Perawat"}, []).status == "no_needs"


def test_service_contains_provider_exceptions(tmp_path):
    broken = FakeProvider("broken", raise_exc=RuntimeError("kontrak dilanggar"))
    result = _service(tmp_path, broken).recommend(JOB, job_needs(JOB))
    assert result.status == "failed" and all(r.status == STATUS_FAILED for r in result.provider_results)
    assert result.provider_results[0].error_message == "Provider mengalami kesalahan saat memproses respons."


@pytest.mark.parametrize(("code", "expected"), [(401, STATUS_AUTH_ERROR), (403, STATUS_BLOCKED)])
def test_live_api_reports_access_failure_and_stops_provider(tmp_path, monkeypatch, code, expected):
    from src.products.live.serper_shopping import ENV_KEY, SerperShoppingProvider

    provider = SerperShoppingProvider()
    response = requests.Response()
    response.status_code = code
    monkeypatch.setenv(ENV_KEY, "test-key")
    monkeypatch.setattr(provider, "post_json", lambda *args, **kwargs: response)
    result = _service(tmp_path, provider).recommend(JOB, job_needs(JOB))
    assert [row.status for row in result.provider_results] == [expected]
    assert str(code) in result.provider_results[0].error_message
    assert result.status == "failed" and not result.recommendations and not result.providers_active


def test_empty_live_response_does_not_mark_provider_active(tmp_path):
    result = _service(tmp_path, FakeProvider()).recommend(JOB, job_needs(JOB))
    assert result.status == "empty" and not result.recommendations and not result.providers_active
    assert all(row.status == STATUS_EMPTY for row in result.provider_results)


def test_cache_hit_then_refresh_calls_provider_again(tmp_path):
    provider = FakeProvider(products=[_product("Acer Aspire 5 Laptop", "https://toko.example/acer")])
    service = _service(tmp_path, provider)
    first = service.recommend(JOB, job_needs(JOB))
    calls_after_first = provider.calls
    second = service.recommend(JOB, job_needs(JOB))
    assert provider.calls == calls_after_first, "kata kunci yang sama tidak boleh memicu permintaan baru selama TTL"
    assert second.from_cache_count == len(second.provider_results) > 0
    assert [r.product["product_name"] for r in second.recommendations] == [r.product["product_name"] for r in first.recommendations]
    provider._products = [_product("Acer Aspire 7 Laptop Terbaru", "https://toko.example/acer7")]
    refreshed = service.recommend(JOB, job_needs(JOB), refresh=True)
    assert provider.calls > calls_after_first and refreshed.from_cache_count == 0
    assert refreshed.recommendations[0].product["product_name"] == "Acer Aspire 7 Laptop Terbaru"


def test_cache_ttl_and_limits(tmp_path, monkeypatch):
    from src.products.live import cache as cache_module
    from datetime import datetime, timedelta, timezone

    cache = LiveProductCache(tmp_path / "c.db", ttl_minutes=1, max_entries=2)
    result = ProviderResult("fake", "Sumber", "laptop kerja", "laptop", products=[_product("Laptop A", "https://t.example/a")],
                            fetched_at="2026-12-20T10:00:00+00:00")
    assert cache.put(result) is True
    hit = cache.get("fake", "laptop", "Laptop Kerja")
    assert hit is not None and hit.from_cache and hit.products[0].product_name == "Laptop A"
    assert cache.put(ProviderResult("fake", "Sumber", "x", "laptop", status=STATUS_FAILED)) is False
    cache.put(ProviderResult("fake", "Sumber", "k2", "laptop", products=[]))
    cache.put(ProviderResult("fake", "Sumber", "k3", "laptop", products=[]))
    assert cache.stats()["entries"] == 2, "entri terlama dibuang saat melewati batas"
    later = datetime.now(timezone.utc) + timedelta(minutes=5)
    monkeypatch.setattr(cache_module, "_now", lambda: later)
    assert cache.get("fake", "laptop", "k3") is None
    assert cache.prune() >= 1 and cache.stats()["entries"] == 0


def test_not_configured_provider_result_shape():
    from src.products.live.serpapi_shopping import SerpApiShoppingProvider

    provider = SerpApiShoppingProvider({"enabled": True})
    result = provider.search("laptop kerja", "laptop")
    assert result.status == STATUS_NOT_CONFIGURED and "VOICEJOB_SERPAPI_KEY" in result.error_message
