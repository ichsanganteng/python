"""Provider Plaza IT (plazait.co.id): toko komputer resmi Indonesia dengan katalog server-side.

Dasar akses (diverifikasi 20 Des 2026):
- robots.txt mengizinkan halaman kategori `/product/kategori/?kategori_path=...&p=n` dan halaman
  produk `/product/<slug>`; yang dilarang adalah `/product/search/`, `?q=`, filter brand/harga/spec/sort,
  dan area akun. Karena itu provider TIDAK memakai pencarian situs: ia membaca halaman kategori yang
  relevan lalu menyaring/mengurutkan berdasarkan kata kunci secara lokal (pola yang sama dengan adapter Karirhub).
- Halaman produk memuat JSON-LD schema.org/Product (nama, sku, merek, gambar, deskripsi, harga, ketersediaan).
- Syarat & Ketentuan situs melarang "scraping tidak sah"; provider ini membatasi diri pada jalur yang
  diizinkan robots.txt, 1 halaman per kategori per permintaan, jeda >= 2 detik, cache 6 jam, dan mencantumkan
  Plaza IT sebagai sumber dengan tautan ke halaman aslinya. Nonaktifkan lewat settings.yaml bila kebijakan sumber berubah.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup

from src.products.categories import load_categories, words
from src.products.live.base import (
    SOURCE_QUALITY_STRUCTURED, STATUS_FAILED, STATUS_SKIPPED, BaseProductProvider, LiveProduct, ProviderResult,
    classify_exception,
)
from src.products.normalization import parse_price_range, product_listing_url, web_url
from src.utils.logging_config import get_logger
from src.utils.time_utils import iso_now

logger = get_logger("products.live.plazait")

BASE_URL = "https://www.plazait.co.id"
LISTING_PATH = "/product/kategori/"
GENERIC = {"dan", "atau", "untuk", "yang", "dengan", "the", "and", "for", "with", "kerja", "kantor", "perusahaan"}


class StructureChangedError(RuntimeError):
    """Struktur HTML kategori berubah sehingga kartu produk tidak ditemukan."""


def listing_url(category_path: str, page: int = 1) -> str:
    url = f"{BASE_URL}{LISTING_PATH}?kategori_path={quote(category_path, safe='')}"
    return url if page <= 1 else f"{url}&p={page}"


def _product_url(value: str) -> str | None:
    url = product_listing_url(urljoin(BASE_URL, value))
    if url:
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.hostname in {"www.plazait.co.id", "plazait.co.id"} and parsed.port in {None, 443}:
            return url
    return None


def parse_listing(html: str, *, category: str, keyword: str, source_name: str = "Plaza IT") -> list[LiveProduct]:
    """Ambil kartu produk dari halaman kategori. Melempar StructureChangedError bila pola tidak ditemukan."""
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("a.prod-card[href]")
    if not cards:
        text = soup.get_text(" ", strip=True).casefold()
        if "tidak ada produk" in text or "belum ada produk" in text or "produk tidak ditemukan" in text:
            return []
        raise StructureChangedError("kartu produk (a.prod-card) tidak ditemukan")
    fetched_at = iso_now()
    products: list[LiveProduct] = []
    for card in cards:
        title_el = card.select_one(".card-title-text") or card.select_one(".prod-name") or card.find("h3")
        name = (title_el.get_text(" ", strip=True) if title_el else "") or (card.find("img", alt=True) or {}).get("alt", "")
        name = re.sub(r"\s+", " ", name or "").strip()
        href = card.get("href") or ""
        url = _product_url(href)
        if not name or not url:
            continue
        price_el = card.select_one(".prod-price-final") or card.select_one(".final") or card.select_one(".prices")
        price_text = price_el.get_text(" ", strip=True) if price_el else ""
        price, price_max = parse_price_range(price_text)
        img = card.find("img")
        image = web_url(urljoin(BASE_URL, img.get("src") or img.get("data-src") or "")) if img else None
        stock = card.select_one(".stock-dot")
        availability = None
        if stock is not None:
            classes = set(stock.get("class") or [])
            availability = "in_stock" if "ready" in classes else ("out_of_stock" if classes - {"stock-dot"} else None)
        sold_el = card.select_one(".sold")
        sold = None
        if sold_el is not None:
            digits = re.sub(r"\D", "", sold_el.get_text())
            sold = int(digits) if digits else None
        products.append(LiveProduct(
            provider="plazait", source_name=source_name, marketplace=source_name, seller_name=source_name,
            product_name=name, product_url=url,
            price=price, price_max=price_max, currency="IDR" if price is not None and "rp" in price_text.casefold() else None,
            image_url=image, category=category, keyword=keyword, fetched_at=fetched_at,
            source_quality=SOURCE_QUALITY_STRUCTURED, availability=availability,
            extra={"source_category": card.get("data-category"), "sold": sold, "price_text": price_text or None},
        ))
    return products


def parse_product_jsonld(html: str) -> dict[str, Any] | None:
    """Objek schema.org/Product dari halaman detail (None bila tidak ada)."""
    for match in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "Product":
                return item
    return None


def rank_by_keyword(products: list[LiveProduct], keyword: str) -> list[LiveProduct]:
    tokens = [t for t in words(keyword).split() if t not in GENERIC and len(t) >= 2]

    def score(product: LiveProduct) -> tuple:
        name = f" {words(product.product_name)} "
        hits = sum(1 for t in tokens if f" {t} " in name)
        return (-hits, 0 if product.availability == "in_stock" else 1, -(product.extra.get("sold") or 0))

    return sorted(products, key=score)


class PlazaITProvider(BaseProductProvider):
    code = "plazait"
    name = "Plaza IT"
    source_quality = SOURCE_QUALITY_STRUCTURED
    access_note = ("Halaman kategori dan produk diizinkan robots.txt; pencarian situs dilarang sehingga kata kunci "
                   "disaring lokal. Maks. 1–3 halaman kategori per permintaan, jeda 2 detik, cache 6 jam.")
    configuration_hint = "Tidak butuh API key. Nonaktifkan lewat products.live.providers.plazait.enabled di settings.yaml."
    robots_paths_used = ["/product/kategori/", "/product/<slug>"]
    PAGE_CACHE_SEC = 600  # halaman kategori yang sama tidak diunduh ulang dalam satu sesi singkat

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._pages: dict[str, tuple[float, str]] = {}

    def fetch_page(self, url: str) -> str:
        cached = self._pages.get(url)
        if cached and time.monotonic() - cached[0] < self.PAGE_CACHE_SEC:
            return cached[1]
        html = self.client.get(url, allow_redirects=False).text
        self._pages[url] = (time.monotonic(), html)
        return html

    def category_paths(self, category: str) -> list[str]:
        definition = load_categories().get(category)
        if definition is None:
            return []
        return list(definition.sources.get("plazait", ()))

    def search(self, keyword: str, category: str, limit: int = 10) -> ProviderResult:
        started = time.perf_counter()
        paths = self.category_paths(category)
        if not paths:
            return self.result(keyword, category, STATUS_SKIPPED, started=started,
                               error_message=f"Plaza IT tidak memiliki halaman katalog untuk kategori '{category}'.")
        max_pages = max(1, min(int(self.options.get("max_pages", 1)), 3))
        max_detail = max(0, min(int(self.options.get("max_detail_pages", 0)), 5))
        products: list[LiveProduct] = []
        first_url = listing_url(paths[0])
        try:
            for path in paths[:2]:
                for page in range(1, max_pages + 1):
                    url = listing_url(path, page)
                    page_products = parse_listing(self.fetch_page(url), category=category, keyword=keyword, source_name=self.name)
                    products.extend(page_products)
                    if not page_products:
                        break
        except StructureChangedError as exc:
            logger.error("Plaza IT: %s", exc)
            return self.result(keyword, category, STATUS_FAILED, products=products, started=started, request_url=first_url,
                               error_message=f"Struktur halaman Plaza IT berubah: {exc}")
        except Exception as exc:  # jaringan / blokir: laporkan apa adanya, tanpa bypass
            status, message = classify_exception(exc)
            logger.warning("Plaza IT gagal (%s): %s", status, message)
            if products:
                return self.result(keyword, category, status, started=started, products=rank_by_keyword(products, keyword)[:limit],
                                   request_url=first_url, error_message=f"Sebagian halaman gagal: {message}")
            return self.result(keyword, category, status, started=started, request_url=first_url, error_message=message)

        ranked = rank_by_keyword(products, keyword)[:limit]
        for product in ranked[:max_detail]:
            self._enrich(product)
        return self.result(keyword, category, products=ranked, started=started, request_url=first_url)

    def _enrich(self, product: LiveProduct) -> None:
        """Lengkapi deskripsi/merek dari JSON-LD halaman produk; kegagalan tidak membatalkan hasil."""
        if not product.product_url or not (url := _product_url(product.product_url)):
            return
        try:
            response = self.client.get(url, allow_redirects=False)
        except Exception as exc:
            logger.info("Detail Plaza IT dilewati (%s).", type(exc).__name__)
            return
        item = parse_product_jsonld(response.text)
        if not item:
            return
        description = item.get("description")
        if isinstance(description, str) and description.strip():
            product.description = re.sub(r"\s+", " ", description).strip()
        brand = item.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")
        if isinstance(brand, str) and brand.strip():
            product.brand = brand.strip()
        offers = item.get("offers") or {}
        if isinstance(offers, dict):
            availability = str(offers.get("availability") or "")
            if availability:
                product.availability = "in_stock" if availability.endswith("InStock") else "out_of_stock"
            currency = offers.get("priceCurrency")
            if isinstance(currency, str) and len(currency) == 3:
                product.currency = currency.upper()
        if item.get("sku"):
            product.extra["sku"] = item["sku"]
