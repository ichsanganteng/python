"""Normalisasi katalog dari baris tabel products scraper lama."""
from __future__ import annotations

import json
import math
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

CATEGORY_LABELS = {
    "laptop": "Laptop",
    "monitor": "Monitor",
    "ssd": "SSD",
    "network": "Perangkat jaringan",
}

_CATEGORY_ALIASES = {
    "laptop": {"laptop", "notebook", "laptops", "notebooks", "macbook", "chromebook"},
    "monitor": {"monitor", "monitors", "monitor komputer", "computer monitors", "monitor display"},
    "ssd": {"ssd", "ssds", "solid state drive", "solid state drives"},
    "network": {"network", "networking equipment", "perangkat jaringan", "router", "network switch"},
}
_ACCESSORY = re.compile(
    r"\b(?:charger|adapter|adaptor|casing|case|enclosure|sleeve|stand|bracket|mount|stiker|"
    r"sticker|kabel|cable|baterai|battery|sparepart|screen protector|screen replacement|"
    r"keyboard replacement|kipas pendingin|tas laptop|laptop bag|dock|docking|ram laptop|"
    r"keyboard laptop|keyboard notebook|laptop screen protector)\b"
)
_PRODUCT_NAMES = {
    "laptop": re.compile(r"\b(?:laptop|notebook|chromebook|macbook|thinkpad|vivobook)\b"),
    "monitor": re.compile(r"\b(?:monitor|computer display)\b"),
    "network": re.compile(
        r"\b(?:wi fi router|wifi router|router|access point|network switch|ethernet switch|managed switch|"
        r"unmanaged switch|switch \d+ port|switch hub|mesh wi fi)\b"
    ),
    "ssd": re.compile(r"\b(?:ssd|solid state drive)\b"),
}
_TRACKING_KEYS = {"extparam", "src", "gclid", "fbclid", "affiliate_id"}


def text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def words(value: str) -> str:
    return " ".join(re.findall(r"[\w+#]+", value.casefold().replace("_", " ")))


def web_url(value: Any) -> str | None:
    url = text(value)
    if not url or any(char.isspace() or ord(char) < 32 for char in url) or "\\" in url:
        return None
    try:
        parsed = urlsplit(url)
        parsed.port
        if parsed.scheme in {"http", "https"} and parsed.hostname and parsed.username is None:
            return url
    except ValueError:
        return None
    return None


def canonical_url(url: str) -> str:
    parsed = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
             if not (key.casefold().startswith("utm_") or key.casefold() in _TRACKING_KEYS)]
    host = parsed.netloc.casefold()
    suffix = ":443" if parsed.scheme == "https" else ":80"
    return urlunsplit((parsed.scheme, host.removesuffix(suffix), parsed.path.rstrip("/"),
                       urlencode(sorted(query)), ""))


def product_category(name: str, *source_categories: Any) -> str | None:
    normalized_name = words(name)
    if _ACCESSORY.search(normalized_name):
        return None
    matches = [(match.start(), category) for category, pattern in _PRODUCT_NAMES.items()
               if (match := pattern.search(normalized_name))]
    if matches:
        return min(matches)[1]
    for value in source_categories:
        normalized = words(text(value) or "")
        for category, aliases in _CATEGORY_ALIASES.items():
            if normalized in aliases:
                # A broad scraper category alone cannot identify a networking device.
                return category if category != "network" else None
    return None


def price_value(value: Any) -> float | None:
    # The audited SQLite schema stores decimal real numbers, without locale separators.
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) and parsed > 0 else None


def specification_lines(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return tuple(line for line in value.splitlines() if line.strip())
    if isinstance(parsed, dict):
        return tuple(f"{key}: {item}" for key, item in parsed.items() if item not in (None, "", [], {}))
    if isinstance(parsed, list):
        return tuple(str(item) for item in parsed if item not in (None, "", [], {}))
    return (parsed,) if isinstance(parsed, str) and parsed.strip() else ()


def normalize_product(row: dict[str, Any]) -> dict[str, Any] | None:
    name = text(row.get("product_name"))
    source_id = text(row.get("source_id"))
    marketplace = text(row.get("marketplace")) or source_id
    url = web_url(row.get("product_url")) or web_url(row.get("normalized_url"))
    canonical = canonical_url(url) if url else None
    host = (urlsplit(url).hostname or "").casefold() if url else ""
    if ((source_id or "").casefold() == "mock" or (marketplace or "").casefold() == "mockmarket"
            or host.endswith(".invalid") or host in {"example.com", "example.net", "example.org"}
            or (host in {"tokopedia.com", "www.tokopedia.com"}
                and re.fullmatch(r"/x/p\d+/?", urlsplit(url).path))):
        return None
    source_key = text(row.get("source_product_id")) or text(row.get("product_id")) or canonical
    if not (name and source_id and source_key):
        return None
    currency = (text(row.get("currency")) or "").upper()
    specs = text(row.get("specifications"))
    return {
        "source_id": source_id,
        "source_product_id": source_key,
        "product_name": name,
        "marketplace": marketplace,
        "category": product_category(name, row.get("subcategory"), row.get("subcategory_id"),
                                     row.get("category"), row.get("category_id")),
        "brand": text(row.get("brand")),
        "price": price_value(row.get("price")),
        "currency": currency if re.fullmatch(r"[A-Z]{3}", currency) else None,
        "description": text(row.get("description")),
        "specifications": specs if specification_lines(specs) else None,
        "product_url": url,
        "canonical_url": canonical,
        "image_url": web_url(row.get("image_url")),
        "scraped_at": text(row.get("scraped_at")),
        "source_record": json.dumps(row, ensure_ascii=False, sort_keys=True, default=str),
    }
