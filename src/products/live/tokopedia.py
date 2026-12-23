"""Search a licensed Tokopedia catalog feed supplied by an authorized partner."""
from __future__ import annotations

import json
import os
import time
from threading import Lock
from urllib.parse import urlsplit

import requests

from src.products.categories import load_categories
from src.products.classification import map_product_category
from src.products.live.base import (
    STATUS_BLOCKED, STATUS_FAILED, STATUS_NOT_CONFIGURED, STATUS_RATE_LIMITED, STATUS_SKIPPED,
    STATUS_SUCCESS, BaseProductProvider, LiveProduct, ProviderResult, classify_exception,
)
from src.products.normalization import currency_from_text, normalize_product, parse_price_range, price_value, text, web_url
from src.scraper.http_client import retry_after_seconds
from src.utils.time_utils import iso_now


def normalize_tokopedia_product(row: dict, keyword: str, fetched_at: str) -> LiveProduct | None:
    url = web_url(row.get("product_url"))
    if not url:
        return None
    parsed = urlsplit(url)
    path = parsed.path.strip("/").split("/")
    if (parsed.scheme != "https" or parsed.hostname not in {"www.tokopedia.com", "tokopedia.com"}
            or parsed.port not in {None, 443} or len(path) != 2 or not all(path)
            or path[0].lower() in {"search", "graphql"}):
        return None
    product_id = row.get("product_id")
    product_id = str(product_id) if type(product_id) is int else text(product_id)
    marketplace = text(row.get("marketplace"))
    if not product_id or (marketplace and marketplace.casefold() != "tokopedia"):
        return None
    raw_price = row.get("price")
    price, price_max = (parse_price_range(raw_price) if isinstance(raw_price, str) and not raw_price.lstrip().startswith("-")
                        else (price_value(raw_price) if type(raw_price) in {int, float} else None, None))
    price_max = price_value(row.get("price_max")) or price_max
    specs = row.get("specifications")
    if isinstance(specs, (dict, list)):
        specs = json.dumps(specs, ensure_ascii=False)
    normalized = normalize_product({
        **row, "source_id": "tokopedia", "source_product_id": product_id, "marketplace": "Tokopedia",
        "price": price, "currency": text(row.get("currency")) or currency_from_text(raw_price), "specifications": specs,
    }, preclassified=True)
    if normalized is None:
        return None

    source_category = text(row.get("category"))
    subcategory = text(row.get("subcategory"))
    mapped = map_product_category(normalized, preserve_legacy=False)
    if not mapped.code:
        mapped = map_product_category(
            {**normalized, "source_category": source_category, "source_subcategory": subcategory},
            preserve_legacy=False,
        )
    return LiveProduct(
        provider="tokopedia", source_name="Tokopedia", marketplace="Tokopedia", product_id=product_id,
        product_name=normalized["product_name"], product_url=url, price=normalized["price"],
        price_max=price_max if price and price_max and price_max >= price else None,
        currency=normalized["currency"], image_url=normalized["image_url"],
        description=normalized["description"], specifications=normalized["specifications"], brand=normalized["brand"],
        category=mapped.code or "", subcategory=subcategory, seller_name=text(row.get("seller_name")),
        keyword=keyword, keyword_used=keyword, fetched_at=fetched_at,
        scraped_at=normalized["scraped_at"] or fetched_at, extra={"source_category": source_category},
    )


class TokopediaProvider(BaseProductProvider):
    code = "tokopedia"
    name = "Tokopedia"
    access_note = "Feed katalog mitra dengan izin untuk pencarian dan penayangan produk."
    configuration_hint = "Isi VOICEJOB_TOKOPEDIA_FEED_URL dan VOICEJOB_TOKOPEDIA_FEED_TOKEN untuk feed berizin."
    cache_results = False

    def __init__(self, options: dict | None = None, **kwargs) -> None:
        super().__init__(options, **kwargs)
        self.endpoint = web_url(os.getenv("VOICEJOB_TOKOPEDIA_FEED_URL"))
        self.token = os.getenv("VOICEJOB_TOKOPEDIA_FEED_TOKEN", "").strip()
        self._request_lock = Lock()
        self._retry_at = 0.0

    def is_configured(self) -> bool:
        if not self.endpoint or not self.token:
            return False
        endpoint = urlsplit(self.endpoint)
        host = (endpoint.hostname or "").rstrip(".")
        return (endpoint.scheme == "https" and bool(host) and host != "tokopedia.com"
                and not host.endswith(".tokopedia.com") and not endpoint.query and not endpoint.fragment)

    def search(self, keyword: str, category: str, limit: int = 10) -> ProviderResult:
        started = time.perf_counter()
        if not self.enabled or not self.is_configured():
            return self.result(keyword, category, STATUS_NOT_CONFIGURED, started=started,
                               error_message=self.configuration_hint)
        if not load_categories().is_active(category):
            return self.result(keyword, category, STATUS_SKIPPED, started=started,
                               error_message=f"Kategori VoiceJob tidak didukung: {category}.")

        limit = max(1, min(limit, 50))
        products: list[LiveProduct] = []
        raw_count = 0
        seen_cursors: set[str] = set()
        payload = {"keyword": keyword, "limit": limit}
        status, message = STATUS_SUCCESS, None
        fetched_at = iso_now()
        for _ in range(max(1, min(int(self.options.get("max_pages", 2)), 5))):
            try:
                with self._request_lock:
                    if time.monotonic() < self._retry_at:
                        status, message = STATUS_RATE_LIMITED, "Menunggu sesuai batas laju feed Tokopedia."
                        break
                    response = self.post_json(
                        self.endpoint, json_body=payload, allow_redirects=False,
                        headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
                    )
                    if response.status_code == 429:
                        delay = retry_after_seconds(response.headers.get("Retry-After"))
                        self._retry_at = time.monotonic() + max(self.rate_limit_sec, delay)
                if response.status_code == 429:
                    status, message = STATUS_RATE_LIMITED, "Feed Tokopedia membatasi laju permintaan (HTTP 429)."
                    break
                if response.status_code in {401, 403}:
                    status, message = STATUS_BLOCKED, f"Feed Tokopedia menolak akses (HTTP {response.status_code})."
                    break
                if not 200 <= response.status_code < 300:
                    status, message = STATUS_FAILED, f"Feed Tokopedia mengembalikan HTTP {response.status_code}."
                    break
                data = response.json()
                if not isinstance(data, dict) or not isinstance(data.get("products"), list):
                    raise ValueError("Respons feed harus memuat daftar products.")
                cursor = data.get("next_cursor")
                if cursor is not None and not isinstance(cursor, str):
                    raise ValueError("next_cursor pada respons feed tidak valid.")
                rows = data["products"]
                raw_count += len(rows)
                for row in rows:
                    if isinstance(row, dict) and (product := normalize_tokopedia_product(row, keyword, fetched_at)):
                        products.append(product)
                if not cursor or len(products) >= limit:
                    break
                if cursor in seen_cursors:
                    raise ValueError("Feed Tokopedia mengulangi cursor halaman.")
                seen_cursors.add(cursor)
                payload = {**payload, "cursor": cursor}
            except requests.exceptions.JSONDecodeError:
                status, message = STATUS_FAILED, "Respons feed Tokopedia bukan JSON yang valid."
                break
            except requests.RequestException as exc:
                status, message = classify_exception(exc)
                break
            except ValueError as exc:
                status, message = STATUS_FAILED, str(exc)
                break

        if status == STATUS_SUCCESS and raw_count and not products:
            status, message = STATUS_FAILED, "Produk dalam respons feed tidak dapat dinormalisasi."
        result = self.result(keyword, category, status, products=products[:limit], error_message=message, started=started)
        result.raw_count = raw_count
        return result
