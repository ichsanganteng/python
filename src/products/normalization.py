"""Normalisasi katalog dari baris tabel products scraper lama dan dataset anggota tim.

Klasifikasi kategori memakai config/product_categories.yaml (nama produk harus menyebut jenis
perangkatnya; aksesori/suku cadang dan produk berfungsi lain ditolak). Nilai dikembalikan apa
adanya dari sumber: tidak ada harga, URL, atau spesifikasi yang dikarang.
"""
from __future__ import annotations

import json
import math
import re
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from src.products.categories import CategoryConfig, load_categories, padded, term_in, words  # noqa: F401


class _CategoryLabels(dict):
    """Peta kode kategori -> label yang selalu mengikuti konfigurasi terbaru."""

    def __getitem__(self, key: str) -> str:  # type: ignore[override]
        return load_categories().label(key)

    def get(self, key: str, default: Any = None) -> Any:  # type: ignore[override]
        category = load_categories().get(key)
        return category.label if category else default

    def __contains__(self, key: object) -> bool:  # type: ignore[override]
        return load_categories().get(str(key)) is not None

    def keys(self):  # type: ignore[override]
        return load_categories().categories.keys()

    def items(self):  # type: ignore[override]
        return [(code, cat.label) for code, cat in load_categories().categories.items()]


CATEGORY_LABELS = _CategoryLabels()

_TRACKING_KEYS = {"extparam", "src", "gclid", "fbclid", "affiliate_id"}
_EXAMPLE_HOSTS = {"example.com", "example.net", "example.org"}


def text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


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


def product_listing_url(value: Any, *, tokopedia: bool = False) -> str | None:
    """Keep the source URL for a listing, excluding known browse and search routes."""
    url = web_url(value)
    if not url:
        return None
    parsed = urlsplit(url)
    path = [part.casefold() for part in parsed.path.strip("/").split("/")]
    host = (parsed.hostname or "").removeprefix("www.")
    if (host in _EXAMPLE_HOSTS or host.endswith(".invalid") or not all(path)
            or path[0] in {"search", "cari", "catalog", "category", "kategori", "graphql"}):
        return None
    tokopedia_hosts = {"tokopedia.com", "www.tokopedia.com"}
    if tokopedia or parsed.hostname in tokopedia_hosts:
        if (parsed.hostname not in tokopedia_hosts or parsed.scheme != "https" or parsed.port not in {None, 443}
                or len(path) != 2 or path[0] in {"p", "promo", "help", "blog", "official-store"}
                or (path[0] == "x" and re.fullmatch(r"p\d+", path[1]))):
            return None
    if parsed.hostname in {"plazait.co.id", "www.plazait.co.id"}:
        if len(path) != 2 or path[0] != "product" or path[1] in {"kategori", "search"}:
            return None
    if host.startswith("google.") or host == "shopping.google.com":
        return None
    if host in {"shopee.co.id", "shopee.com.my", "shopee.sg"} and not re.search(
        r"(?:-i\.\d+\.\d+/?$|^/product/\d+/\d+/?$)", parsed.path, re.I
    ):
        return None
    return url


def product_image_url(value: Any) -> str | None:
    """Skip expired image URLs from archived Tokopedia records."""
    url = web_url(value)
    if url:
        for key, expiry in parse_qsl(urlsplit(url).query):
            if key == "x-expires" and re.fullmatch(r"[0-9]{10}", expiry) and int(expiry) <= time.time():
                return None
    return url


def product_source_record(value: Any) -> dict[str, Any]:
    try:
        record = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return record if isinstance(record, dict) else {}


def canonical_url(url: str) -> str:
    parsed = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
             if not (key.casefold().startswith("utm_") or key.casefold() in _TRACKING_KEYS)]
    host = parsed.netloc.casefold()
    suffix = ":443" if parsed.scheme == "https" else ":80"
    return urlunsplit((parsed.scheme, host.removesuffix(suffix), parsed.path.rstrip("/"),
                       urlencode(sorted(query)), ""))


def product_category(name: str, *source_categories: Any, config: CategoryConfig | None = None) -> str | None:
    """Tentukan kategori VoiceJob dari nama produk (utama) dan kategori sumber (cadangan).

    Aturan:
    1. Nama yang memuat istilah aksesori/suku cadang global ditolak (None).
    2. Kategori yang istilah namanya muncul paling awal pada nama produk dipilih, kecuali nama juga
       memuat istilah pengecualian kategori itu (mis. "Smoke Detector ... Monitor" bukan monitor,
       "USB Capture ... LAPTOP" bukan laptop, "DVR 8CH SSD" bukan SSD).
    3. Bila nama tidak menyebut jenis perangkat, kategori sumber yang persis sama dengan alias dipakai,
       kecuali untuk perangkat jaringan (label sumber yang luas tidak cukup untuk memastikan jenisnya).
    """
    config = config or load_categories()
    normalized = padded(name)
    if config.globally_excluded(normalized):
        return None
    matches: list[tuple[int, str]] = []
    for code, category in config.categories.items():
        if not category.legacy:
            continue
        positions = [normalized.find(padded(term)) for term in category.name_terms if padded(term) in normalized]
        if positions and not category.excluded(normalized):
            matches.append((min(positions), code))
    if matches:
        return min(matches)[1]
    for value in source_categories:
        code = config.alias_lookup(text(value))
        if code:
            # Label sumber yang luas tidak cukup untuk memastikan jenis perangkat jaringan.
            return code if code not in {"network", "network_tools"} else None
    return None


def price_value(value: Any) -> float | None:
    # Skema SQLite yang diaudit menyimpan angka desimal tanpa pemisah lokal.
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) and parsed > 0 else None


_RANGE_SEPARATOR = re.compile(r"\s+(?:-|–|—|s/d|sampai|to)\s+|\s*~\s*", re.IGNORECASE)


def parse_price_range(value: Any) -> tuple[float | None, float | None]:
    """Harga minimum dan maksimum dari teks seperti 'Rp 3.950.000 - Rp 7.600.000' (tanpa rentang: (harga, None))."""
    if value is None or isinstance(value, (int, float)):
        return parse_price_text(value), None
    parts = [part for part in _RANGE_SEPARATOR.split(str(value)) if part and part.strip()]
    if len(parts) >= 2:
        low, high = parse_price_text(parts[0]), parse_price_text(parts[1])
        if low is not None and high is not None and high < low:
            low, high = high, low
        return low, high
    return parse_price_text(value), None


def parse_price_text(value: Any) -> float | None:
    """Tafsirkan harga dari teks lokal: 'Rp 1.500.000', 'Rp1.500.000,00', '1,500,000', '$199.99', 1500000.

    Teks rentang ('Rp 1.000.000 - Rp 2.000.000') mengembalikan nilai terendah; lihat parse_price_range.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return price_value(value)
    raw = str(value).strip()
    if not raw:
        return None
    parts = [part for part in _RANGE_SEPARATOR.split(raw) if part and part.strip()]
    if len(parts) >= 2:
        raw = parts[0].strip()
    direct = price_value(raw)
    if direct is not None:
        return direct
    cleaned = re.sub(r"[^\d.,]", "", raw)
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):   # 1.500.000,00 -> Indonesia
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:                                        # 1,500,000.00 -> Inggris
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        cleaned = cleaned.replace(",", "") if len(parts[-1]) == 3 else cleaned.replace(",", ".")
    elif "." in cleaned:
        parts = cleaned.split(".")
        if len(parts[-1]) == 3:                      # 1.500.000 -> ribuan Indonesia
            cleaned = cleaned.replace(".", "")
    return price_value(cleaned)


def currency_from_text(value: Any, default: str | None = None) -> str | None:
    raw = str(value or "")
    if re.search(r"\bidr\b|rp\s?\d|rp\.", raw, re.IGNORECASE):
        return "IDR"
    if re.search(r"\busd\b|us\$|\$\s?\d", raw, re.IGNORECASE):
        return "USD"
    if re.search(r"\bsgd\b|s\$", raw, re.IGNORECASE):
        return "SGD"
    if re.search(r"\beur\b|€", raw, re.IGNORECASE):
        return "EUR"
    return default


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


_SPECIFICATION_LABEL = re.compile(
    r"^\s*(?:cpu|processor|prosesor|cinebench r23 multi|r23 multi|ram|system memory|ssd|storage|penyimpanan|"
    r"gpu|vram|display|layar|screen|resolusi|resolution|panel|port(?:s)?|konektivitas|connectivity)\s*:",
    re.I,
)
_SOURCE_SPEC_FIELDS = {
    "spec_processor": "Processor", "spec_ram": "RAM", "spec_storage": "Storage", "spec_gpu": "GPU",
    "spec_display": "Display", "spec_screen_size": "Screen size", "spec_os": "OS",
}


def listing_specifications(product: dict[str, Any]) -> tuple[str, ...]:
    """Read structured specs and explicitly labeled specs in the seller description."""
    source = product_source_record(product.get("source_record"))
    specs = []
    for value in (product.get("specifications") or source.get("specifications"),
                  product.get("attributes") or source.get("attributes")):
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        specs.extend(specification_lines(text(value)))
    specs.extend(f"{label}: {value}" for key, label in _SOURCE_SPEC_FIELDS.items()
                 if (value := product.get(key) or source.get(key)))
    description = text(product.get("description")) or ""
    details = (line.strip() for line in re.split(r"[;\r\n]+", description) if _SPECIFICATION_LABEL.match(line))
    return tuple(dict.fromkeys((*specs, *details)))


def normalize_product(row: dict[str, Any], *, preclassified: bool = False) -> dict[str, Any] | None:
    name = text(row.get("product_name"))
    source_id = text(row.get("source_id"))
    marketplace = text(row.get("marketplace")) or source_id
    url = web_url(row.get("product_url")) or web_url(row.get("normalized_url"))
    canonical = canonical_url(url) if url else None
    host = (urlsplit(url).hostname or "").casefold() if url else ""
    if ((source_id or "").casefold() == "mock" or (marketplace or "").casefold() == "mockmarket"
            or host.endswith(".invalid") or host.removeprefix("www.") in _EXAMPLE_HOSTS
            or (host in {"tokopedia.com", "www.tokopedia.com"}
                and re.fullmatch(r"/x/p\d+/?", urlsplit(url).path))):
        return None
    source_key = text(row.get("source_product_id")) or text(row.get("product_id")) or canonical
    if not (name and source_id and source_key):
        return None
    currency = (text(row.get("currency")) or "").upper()
    specs = text(row.get("specifications"))
    source_record = row
    if "raw_record" in row:
        source_record = {key: value for key, value in row.items() if key != "raw_record" and value is not None}
        source_record.update({key: value for key, value in product_source_record(row["raw_record"]).items()
                              if value is not None})
    return {
        "source_id": source_id,
        "source_product_id": source_key,
        "product_name": name,
        "marketplace": marketplace,
        "category": row.get("mapped_category") if preclassified else product_category(
            name, row.get("subcategory"), row.get("subcategory_id"), row.get("category"), row.get("category_id")),
        "brand": text(row.get("brand")),
        "price": price_value(row.get("price")),
        "currency": currency if re.fullmatch(r"[A-Z]{3}", currency) else None,
        "description": text(row.get("description")),
        "specifications": specs if specification_lines(specs) else None,
        "product_url": url,
        "canonical_url": canonical,
        "image_url": web_url(row.get("image_url")),
        "scraped_at": text(row.get("scraped_at")),
        "source_record": json.dumps(source_record, ensure_ascii=False, sort_keys=True, default=str),
    }
