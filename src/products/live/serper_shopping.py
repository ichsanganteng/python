"""Provider Google Shopping melalui Serper.dev (API pihak ketiga; butuh VOICEJOB_SERPER_API_KEY)."""
from __future__ import annotations

import os
import time

from src.products.live.base import (
    SOURCE_QUALITY_STRUCTURED, STATUS_FAILED, STATUS_NOT_CONFIGURED, BaseProductProvider, LiveProduct, ProviderResult,
    classify_exception,
)
from src.products.normalization import currency_from_text, parse_price_text, web_url
from src.utils.time_utils import iso_now

ENV_KEY = "VOICEJOB_SERPER_API_KEY"
ENDPOINT = "https://google.serper.dev/shopping"


class SerperShoppingProvider(BaseProductProvider):
    code = "serper_shopping"
    name = "Google Shopping (Serper.dev)"
    source_quality = SOURCE_QUALITY_STRUCTURED
    access_note = "API Serper.dev endpoint /shopping (gl=id, hl=id); kuota mengikuti paket akun."
    configuration_hint = f"Isi {ENV_KEY} di .env (daftar di serper.dev; kredit gratis awal tersedia)."

    def is_configured(self) -> bool:
        return bool(os.getenv(ENV_KEY, "").strip())

    def search(self, keyword: str, category: str, limit: int = 10) -> ProviderResult:
        started = time.perf_counter()
        if not self.is_configured():
            return self.result(keyword, category, STATUS_NOT_CONFIGURED, started=started, error_message=self.configuration_hint)
        body = {"q": keyword, "gl": self.options.get("country", "id"), "hl": self.options.get("language", "id"),
                "num": max(1, min(int(limit), 40))}
        try:
            response = self.post_json(ENDPOINT, json_body=body, headers={"X-API-KEY": os.getenv(ENV_KEY, ""),
                                                                         "Content-Type": "application/json"})
            response.raise_for_status()
            data = response.json()
        except Exception as exc:
            status, message = classify_exception(exc)
            return self.result(keyword, category, status, started=started, request_url=ENDPOINT, error_message=message)
        if not isinstance(data, dict) or data.get("error"):
            return self.result(keyword, category, STATUS_FAILED, started=started, request_url=ENDPOINT,
                               error_message="Respons Serper tidak memuat hasil pencarian yang dapat diproses.")
        fetched_at = iso_now()
        products: list[LiveProduct] = []
        for item in data.get("shopping") or []:
            url = web_url(item.get("link"))
            name = str(item.get("title") or "").strip()
            if not name or not url:
                continue
            price_text = item.get("price")
            products.append(LiveProduct(
                provider=self.code, source_name=self.name, marketplace=str(item.get("source") or self.name),
                product_name=name, product_url=url, price=parse_price_text(price_text),
                currency=currency_from_text(price_text), image_url=web_url(item.get("imageUrl")),
                category=category, keyword=keyword, fetched_at=fetched_at, source_quality=self.source_quality,
                rating=item.get("rating") if isinstance(item.get("rating"), (int, float)) else None,
                extra={"rating_count": item.get("ratingCount"), "delivery": item.get("delivery"), "price_text": price_text},
            ))
            if len(products) >= limit:
                break
        return self.result(keyword, category, products=products, started=started, request_url=ENDPOINT)
