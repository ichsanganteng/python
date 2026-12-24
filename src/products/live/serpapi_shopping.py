"""Provider Google Shopping melalui SerpAPI (API pihak ketiga resmi; butuh VOICEJOB_SERPAPI_KEY).

Hasil berisi judul, harga, merchant (source), tautan produk, dan gambar sesuai respons API; tidak ada
field yang dikarang. Tanpa API key provider berstatus not_configured dan tidak melakukan permintaan.
"""
from __future__ import annotations

import os
import time

from src.products.live.base import (
    SOURCE_QUALITY_STRUCTURED, STATUS_AUTH_ERROR, STATUS_FAILED, STATUS_NOT_CONFIGURED, BaseProductProvider, LiveProduct, ProviderResult,
    classify_exception,
)
from src.products.normalization import currency_from_text, parse_price_text, web_url
from src.utils.time_utils import iso_now

ENV_KEY = "VOICEJOB_SERPAPI_KEY"
ENDPOINT = "https://serpapi.com/search.json"


class SerpApiShoppingProvider(BaseProductProvider):
    code = "serpapi_shopping"
    name = "Google Shopping (SerpAPI)"
    source_quality = SOURCE_QUALITY_STRUCTURED
    access_note = "API resmi SerpAPI engine google_shopping (gl=id, hl=id); kuota mengikuti paket akun."
    configuration_hint = f"Isi {ENV_KEY} di .env (daftar di serpapi.com; paket gratis tersedia)."

    def is_configured(self) -> bool:
        return bool(os.getenv(ENV_KEY, "").strip())

    def search(self, keyword: str, category: str, limit: int = 10) -> ProviderResult:
        started = time.perf_counter()
        if not self.is_configured():
            return self.result(keyword, category, STATUS_NOT_CONFIGURED, started=started, error_message=self.configuration_hint)
        params = {"engine": "google_shopping", "q": keyword, "gl": self.options.get("country", "id"),
                  "hl": self.options.get("language", "id"), "num": max(1, min(int(limit), 40)), "api_key": os.getenv(ENV_KEY)}
        try:
            response = self.client.get(ENDPOINT, params=params)
            data = response.json()
        except Exception as exc:
            status, message = classify_exception(exc)
            return self.result(keyword, category, status, started=started, request_url=ENDPOINT, error_message=message)
        if not isinstance(data, dict) or data.get("error"):
            error = str(data.get("error") or "") if isinstance(data, dict) else ""
            if "invalid api key" in error.casefold():
                return self.result(keyword, category, STATUS_AUTH_ERROR, started=started, request_url=ENDPOINT,
                                   error_message="API key SerpAPI ditolak.")
            return self.result(keyword, category, STATUS_FAILED, started=started, request_url=ENDPOINT,
                               error_message="Respons SerpAPI memuat kesalahan pencarian.")
        fetched_at = iso_now()
        products: list[LiveProduct] = []
        for item in data.get("shopping_results") or []:
            url = web_url(item.get("product_link")) or web_url(item.get("link"))
            name = str(item.get("title") or "").strip()
            if not name or not url:
                continue
            price_text = item.get("price")
            price = item.get("extracted_price")
            price = float(price) if isinstance(price, (int, float)) else parse_price_text(price_text)
            products.append(LiveProduct(
                provider=self.code, source_name=self.name, marketplace=str(item.get("source") or self.name),
                product_name=name, product_url=url, price=price, currency=currency_from_text(price_text),
                image_url=web_url(item.get("thumbnail")), description=item.get("snippet") or None,
                category=category, keyword=keyword, fetched_at=fetched_at, source_quality=self.source_quality,
                rating=item.get("rating") if isinstance(item.get("rating"), (int, float)) else None,
                extra={"reviews": item.get("reviews"), "delivery": item.get("delivery"), "price_text": price_text},
            ))
            if len(products) >= limit:
                break
        return self.result(keyword, category, products=products, started=started, request_url=ENDPOINT)
