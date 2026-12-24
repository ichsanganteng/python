"""Provider eBay Browse API (API resmi marketplace; butuh VOICEJOB_EBAY_CLIENT_ID dan VOICEJOB_EBAY_CLIENT_SECRET).

Token diperoleh lewat OAuth client credentials (scope publik api_scope). Harga dalam mata uang marketplace
yang dipilih (default EBAY_US -> USD); ditampilkan apa adanya tanpa konversi.
"""
from __future__ import annotations

import os
import time

import requests
from requests.auth import HTTPBasicAuth

from src.products.live.base import (
    SOURCE_QUALITY_OFFICIAL_API, STATUS_AUTH_ERROR, STATUS_FAILED, STATUS_NOT_CONFIGURED, BaseProductProvider, LiveProduct, ProviderResult,
    classify_exception,
)
from src.products.normalization import price_value, web_url
from src.utils.time_utils import iso_now

ENV_ID = "VOICEJOB_EBAY_CLIENT_ID"
ENV_SECRET = "VOICEJOB_EBAY_CLIENT_SECRET"
ENV_ENV = "VOICEJOB_EBAY_ENV"  # production (default) / sandbox


class EbayBrowseProvider(BaseProductProvider):
    code = "ebay_browse"
    name = "eBay (Browse API)"
    source_quality = SOURCE_QUALITY_OFFICIAL_API
    access_note = "API resmi eBay Browse item_summary/search dengan OAuth client credentials; marketplace dikonfigurasi."
    configuration_hint = f"Isi {ENV_ID} dan {ENV_SECRET} di .env (aplikasi developer eBay, keyset production)."

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._token: str | None = None
        self._token_expires = 0.0

    @property
    def host(self) -> str:
        return "https://api.sandbox.ebay.com" if os.getenv(ENV_ENV, "production").strip() == "sandbox" else "https://api.ebay.com"

    def is_configured(self) -> bool:
        return bool(os.getenv(ENV_ID, "").strip() and os.getenv(ENV_SECRET, "").strip())

    def _access_token(self) -> str:
        if self._token and time.time() < self._token_expires - 60:
            return self._token
        response = self.post_json(
            f"{self.host}/identity/v1/oauth2/token",
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            auth=HTTPBasicAuth(os.getenv(ENV_ID, ""), os.getenv(ENV_SECRET, "")),
        )
        response.raise_for_status()
        data = response.json()
        self._token = str(data["access_token"])
        self._token_expires = time.time() + float(data.get("expires_in", 7200))
        return self._token

    def search(self, keyword: str, category: str, limit: int = 10) -> ProviderResult:
        started = time.perf_counter()
        if not self.is_configured():
            return self.result(keyword, category, STATUS_NOT_CONFIGURED, started=started, error_message=self.configuration_hint)
        endpoint = f"{self.host}/buy/browse/v1/item_summary/search"
        try:
            token = self._access_token()
            self.client.session.headers["Authorization"] = f"Bearer {token}"
            self.client.session.headers["X-EBAY-C-MARKETPLACE-ID"] = str(self.options.get("marketplace", "EBAY_US"))
            response = self.client.get(endpoint, params={"q": keyword, "limit": max(1, min(int(limit), 50))})
            data = response.json()
        except Exception as exc:
            status, message = classify_exception(exc)
            if (isinstance(exc, requests.HTTPError) and exc.response is not None
                    and exc.response.status_code == 400 and self._token is None):
                try:
                    error = exc.response.json()
                except ValueError:
                    error = {}
                if isinstance(error, dict) and error.get("error") in {"invalid_client", "invalid_grant"}:
                    status, message = STATUS_AUTH_ERROR, "Autentikasi OAuth eBay gagal (HTTP 400)."
            return self.result(keyword, category, status, started=started, request_url=endpoint, error_message=message)
        finally:
            if self._client is not None:
                self._client.session.headers.pop("Authorization", None)
        if data.get("errors"):
            first = data["errors"][0]
            return self.result(keyword, category, STATUS_FAILED, started=started, request_url=endpoint,
                               error_message=str(first.get("message") or first))
        fetched_at = iso_now()
        products: list[LiveProduct] = []
        for item in data.get("itemSummaries") or []:
            url = web_url(item.get("itemWebUrl"))
            name = str(item.get("title") or "").strip()
            if not name or not url:
                continue
            price = item.get("price") or {}
            image = item.get("image") or {}
            seller = item.get("seller") or {}
            products.append(LiveProduct(
                provider=self.code, source_name=self.name, marketplace="eBay", seller_name=seller.get("username"),
                product_name=name, product_url=url, price=price_value(price.get("value")),
                currency=(price.get("currency") or None), image_url=web_url(image.get("imageUrl")),
                description=item.get("shortDescription") or None, category=category, keyword=keyword,
                fetched_at=fetched_at, source_quality=self.source_quality,
                extra={"condition": item.get("condition"), "item_id": item.get("itemId"),
                       "location": (item.get("itemLocation") or {}).get("country")},
            ))
            if len(products) >= limit:
                break
        return self.result(keyword, category, products=products, started=started, request_url=endpoint)
