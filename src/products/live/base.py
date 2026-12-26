"""Kontrak adapter provider produk online.

Setiap provider mengembalikan ProviderResult berisi produk apa adanya dari sumber (nama, harga,
URL, gambar, deskripsi bila tersedia, waktu pengambilan). Provider tidak boleh mengarang field,
tidak melewati CAPTCHA/login/anti-bot, dan harus menghormati robots.txt serta batas laju.
"""
from __future__ import annotations

import abc
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import requests

from src.scraper.http_client import HttpClient
from src.utils.time_utils import iso_now

SOURCE_QUALITY_OFFICIAL_API = 3     # API resmi marketplace (mis. eBay Browse API)
SOURCE_QUALITY_STRUCTURED = 2       # toko resmi dengan data terstruktur / API pencarian pihak ketiga resmi
SOURCE_QUALITY_AGGREGATOR = 1       # agregator tanpa data merchant yang jelas

STATUS_SUCCESS = "success"
STATUS_EMPTY = "empty"
STATUS_FAILED = "failed"
STATUS_BLOCKED = "blocked"
STATUS_AUTH_ERROR = "auth_error"
STATUS_RATE_LIMITED = "rate_limited"
STATUS_TIMEOUT = "timeout"
STATUS_NOT_CONFIGURED = "not_configured"
STATUS_SKIPPED = "skipped"
OK_STATUSES = {STATUS_SUCCESS, STATUS_EMPTY}


@dataclass
class LiveProduct:
    provider: str
    source_name: str
    marketplace: str
    product_name: str
    product_url: str | None
    price: float | None = None
    price_max: float | None = None
    currency: str | None = None
    image_url: str | None = None
    description: str | None = None
    specifications: str | None = None
    brand: str | None = None
    category: str = ""
    keyword: str = ""
    fetched_at: str = ""
    source_quality: int = SOURCE_QUALITY_STRUCTURED
    availability: str | None = None
    rating: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    product_id: str | None = None
    subcategory: str | None = None
    seller_name: str | None = None
    scraped_at: str | None = None
    keyword_used: str | None = None

    def as_record(self) -> dict[str, Any]:
        """Representasi dict yang kompatibel dengan validasi/pemeringkatan dan kartu UI."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LiveProduct":
        known = {k: data.get(k) for k in cls.__dataclass_fields__}
        known["extra"] = dict(data.get("extra") or {})
        return cls(**known)


@dataclass
class ProviderResult:
    provider: str
    source_name: str
    keyword: str
    category: str
    status: str = STATUS_SUCCESS
    products: list[LiveProduct] = field(default_factory=list)
    error_message: str | None = None
    elapsed_ms: int = 0
    fetched_at: str = ""
    from_cache: bool = False
    request_url: str | None = None
    raw_count: int | None = None

    @property
    def products_found(self) -> int:
        return self.raw_count if self.raw_count is not None else len(self.products)

    @property
    def ok(self) -> bool:
        return self.status in OK_STATUSES

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["products"] = [p.as_record() for p in self.products]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProviderResult":
        products = [LiveProduct.from_dict(p) for p in data.get("products") or []]
        known = {k: data.get(k) for k in cls.__dataclass_fields__ if k != "products"}
        return cls(products=products, **known)


class ProviderConfigurationError(RuntimeError):
    """Provider belum dikonfigurasi (mis. API key kosong)."""


class BaseProductProvider(abc.ABC):
    code: str = ""
    name: str = ""
    source_quality: int = SOURCE_QUALITY_STRUCTURED
    access_note: str = ""            # ringkasan dasar akses (robots.txt / API resmi) untuk dokumentasi dan UI
    configuration_hint: str = ""     # cara mengaktifkan bila belum terkonfigurasi
    requires_network: bool = True
    cache_results: bool = True

    def __init__(self, options: dict[str, Any] | None = None, *, timeout_sec: float = 12.0,
                 rate_limit_sec: float = 2.0, client: HttpClient | None = None) -> None:
        self.options = dict(options or {})
        self.timeout_sec = float(timeout_sec)
        self.rate_limit_sec = float(rate_limit_sec)
        self._client = client

    # ------------------------------------------------------------------ util
    @property
    def client(self) -> HttpClient:
        if self._client is None:
            self._client = HttpClient(rate_limit_sec=self.rate_limit_sec, timeout_sec=self.timeout_sec,
                                      max_retries=2, stop_on_rate_limit=True)
        return self._client

    @property
    def enabled(self) -> bool:
        return bool(self.options.get("enabled", True))

    def is_configured(self) -> bool:
        return True

    def result(self, keyword: str, category: str, status: str = STATUS_SUCCESS, *, products: list[LiveProduct] | None = None,
               error_message: str | None = None, started: float | None = None, request_url: str | None = None) -> ProviderResult:
        products = list(products or [])
        if status == STATUS_SUCCESS and not products:
            status = STATUS_EMPTY
        elapsed = int((time.perf_counter() - started) * 1000) if started is not None else 0
        return ProviderResult(provider=self.code, source_name=self.name, keyword=keyword, category=category, status=status,
                              products=products, error_message=error_message, elapsed_ms=elapsed, fetched_at=iso_now(),
                              request_url=request_url)

    def post_json(self, url: str, *, json_body: dict | None = None, data: dict | None = None,
                  headers: dict | None = None, auth: Any = None, allow_redirects: bool = True) -> requests.Response:
        """POST dengan timeout dan jeda laju yang sama dengan GET; dipakai provider berbasis API."""
        self.client._respect_rate_limit()
        self.client.stats.requests_made += 1
        try:
            return self.client.session.post(url, json=json_body, data=data, headers=headers, auth=auth,
                                            timeout=self.timeout_sec, allow_redirects=allow_redirects)
        finally:
            self.client._last_request_at = time.monotonic()

    # -------------------------------------------------------------- contract
    @abc.abstractmethod
    def search(self, keyword: str, category: str, limit: int = 10) -> ProviderResult:
        """Cari produk untuk satu kata kunci dan kategori. Tidak boleh melempar exception jaringan."""


def classify_exception(exc: Exception) -> tuple[str, str]:
    """Petakan exception jaringan ke status provider dan pesan ramah pengguna."""
    from src.scraper.http_client import ScraperBlockedError, ScraperNetworkError, ScraperRateLimitedError

    if isinstance(exc, ProviderConfigurationError):
        return STATUS_NOT_CONFIGURED, str(exc)
    if isinstance(exc, ScraperBlockedError):
        if exc.status_code == 401:
            return STATUS_AUTH_ERROR, str(exc)
        return STATUS_BLOCKED, str(exc)
    if isinstance(exc, ScraperRateLimitedError):
        return STATUS_RATE_LIMITED, str(exc)
    if isinstance(exc, requests.Timeout):
        return STATUS_TIMEOUT, "Permintaan melewati batas waktu."
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        status = exc.response.status_code
        return {
            401: (STATUS_AUTH_ERROR, "Autentikasi sumber gagal (HTTP 401)."),
            403: (STATUS_BLOCKED, "Akses ditolak oleh sumber (HTTP 403)."),
            429: (STATUS_RATE_LIMITED, "Sumber membatasi laju permintaan (HTTP 429)."),
        }.get(status, (STATUS_FAILED, f"Sumber mengembalikan HTTP {status}."))
    if isinstance(exc, ScraperNetworkError):
        if isinstance(exc.__cause__, (requests.RequestException, ScraperRateLimitedError, ScraperBlockedError)):
            return classify_exception(exc.__cause__)
        if "timeout" in str(exc).casefold():
            return STATUS_TIMEOUT, "Permintaan melewati batas waktu."
        return STATUS_FAILED, "Sumber tidak dapat dihubungi."
    if isinstance(exc, requests.RequestException):
        return STATUS_FAILED, f"Gangguan jaringan: {exc.__class__.__name__}"
    return STATUS_FAILED, "Provider mengalami kesalahan saat memproses respons."
