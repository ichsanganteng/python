"""Pemetaan kategori untuk produk baru dan kandidat live."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.products.categories import CategoryConfig, ProductCategory, load_categories, padded, term_in, words
from src.products.normalization import product_category

RADIO_TERMS = ("handy talky", "handie talkie", "walkie talkie", "two way radio", "radio komunikasi", "radio transceiver")
ACCESSORY_TERMS = (
    "for replacement", "case for", "cover for", "housing only", "holder for", "cable for",
    "untuk pengganti", "aksesoris untuk", "aksesori untuk", "paket aksesoris", "paket aksesori",
    "tas kamera", "tas selempang kamera", "camera bag", "camera sling bag", "camera backpack", "pouch kamera", "camera case",
    "camera insert", "camera strap", "wrist strap", "neck strap", "sling strap", "strap kamera", "tali kamera",
    "tripod", "tripot", "monopod", "ballhead", "ball head", "lens hood", "lens cap", "lens filter",
    "gimbal", "camera stabilizer", "camera collar", "strap dada", "camera flash", "flash kamera", "flashlight mount",
    "video capture card", "mouse pad", "mousepad", "tatakan roda", "dudukan tatakan",
)
TITLE_QUALIFIER = re.compile(r"\s+(?:for|untuk|with|dengan|compatible (?:with|for)|cocok untuk|bonus)\s+", re.I)
LEADING_PROMOTION = re.compile(r"^\s*\[(?:free|bonus|promo)[^\]]*]\s*", re.I)
LEGACY_FALLBACK_EXCLUSIONS = {
    "desktop": ("desktop processor", "prosesor desktop", "CPU processor", "motherboard", "mainboard"),
    "server": ("server processor", "processor server", "prosesor server", "processor socket"),
    "laptop": ("mainboard", "motherboard", "CPU fan", "graphics card", "desktop processor", "cooling fan"),
    "network": ("power switch reset", "power reset", "motherboard", "cooling fan"),
    "network_tools": ("keycap", "wall socket", "stop kontak"),
    "ssd": ("laptop", "notebook", "thinkpad", "vivobook", "yoga pro", "motherboard", "baut", "screw", "mini pc"),
    "smartphone": ("motherboard", "multimeter", "pasta solder", "solder paste", "flux solder", "LCD", "power bank",
                   "powerbank", "action cam"),
    "monitor": ("layar LED LCD laptop", "LCD laptop", "panel replacement"),
    "label_printer": ("cartridge", "cartridge tinta", "mainboard"),
    "pen_tablet": ("stylus pen universal", "universal stylus pen", "capacitive stylus pen"),
}


@dataclass(frozen=True)
class CategoryMapping:
    code: str | None
    reason: str


def category_blocks(category: ProductCategory, name: str, usage: str, config: CategoryConfig) -> bool:
    return (category.excluded(name)
            or any(term_in(usage, term) for term in category.exclude_use_terms)
            or any(term_in(name, term) for term in config.global_exclude if term not in category.allow_global))


def map_product_category(product: dict[str, Any], *, preserve_legacy: bool = True,
                         config: CategoryConfig | None = None) -> CategoryMapping:
    config = config or load_categories()
    name = str(product.get("product_name") or "")
    usage = padded(name)
    source_category = str(product.get("source_category") or product.get("category") or "")
    source_subcategory = str(product.get("source_subcategory") or product.get("subcategory") or "")
    source_code = config.source_code(source_category)
    source_definition = config.get(source_code)
    source_subcode = config.source_code(source_subcategory, taxonomy_first=True)
    taxonomy_input = (source_definition and not source_definition.legacy) or (
        words(source_category) in config.source_aliases and source_code is None)
    if taxonomy_input or not preserve_legacy:
        name = TITLE_QUALIFIER.split(LEADING_PROMOTION.sub("", name), maxsplit=1)[0]
    title = padded(name)
    if (taxonomy_input or not preserve_legacy) and any(term_in(title, term) for term in ACCESSORY_TERMS):
        return CategoryMapping(None, "Nama menunjukkan aksesori, bukan perangkat utama.")
    legacy_sources = () if taxonomy_input or not preserve_legacy else (source_subcategory, source_category)
    legacy = product_category(name, *legacy_sources, config=config)
    if any(term_in(title, term) for term in LEGACY_FALLBACK_EXCLUSIONS.get(legacy, ())) and (
        taxonomy_input or not preserve_legacy
    ):
        legacy = None
    radio = any(term_in(title, term) for term in RADIO_TERMS)

    if preserve_legacy and legacy and not radio and (
        (source_definition and source_definition.legacy)
        or (not source_definition and not taxonomy_input)
    ):
        return CategoryMapping(legacy, "Kategori lama sesuai dengan fungsi produk.")

    extra = product.get("extra")
    extra = extra if isinstance(extra, dict) else {}
    details = padded(" ".join(str(value) for value in (
        product.get("description"), product.get("specifications"), product.get("attributes"), extra.get("attributes"),
    ) if value))
    branded = padded(f'{product.get("brand") or ""} {name}')
    keyword = padded(str(product.get("keyword_used") or product.get("keyword") or ""))
    hints = {source_code, source_subcode, config.source_code(extra.get("source_category"), taxonomy_first=True)}
    group = source_code if source_definition and not source_definition.legacy else None
    candidates: list[tuple[int, str, str]] = []
    for code, category in config.categories.items():
        if (category.legacy or not category.name_terms or not config.is_active(code)
                or (group and group not in config.path(code)) or category_blocks(category, title, usage, config)):
            continue
        title_match = category.name_matches(branded)
        if radio and not (title_match and any(words(term) in RADIO_TERMS for term in category.name_terms)):
            continue
        details_match = category.name_matches(details)
        context_match = any(term_in(title, term) for term in category.context_terms)
        if title_match:
            score, reason = 6, "Fungsi teridentifikasi pada nama atau merek dan model."
        elif details_match and (not legacy or legacy in category.equivalents or context_match):
            score, reason = 2, "Fungsi teridentifikasi pada deskripsi atau spesifikasi."
        elif context_match and code in hints:
            score, reason = 2, "Fungsi pada nama didukung subkategori sumber."
        else:
            continue
        score += 2 * (code in hints) + int(not title_match and category.name_matches(keyword))
        candidates.append((score, code, reason))

    if candidates:
        candidates.sort(reverse=True)
        score, code, reason = candidates[0]
        if len(candidates) == 1 or score > candidates[1][0]:
            return CategoryMapping(code, reason)
        return CategoryMapping(None, "Bukti fungsi mengarah ke lebih dari satu subkategori.")
    if radio:
        return CategoryMapping(None, "Radio komunikasi: belum ada kategori fungsi yang sesuai.")
    if legacy:
        return CategoryMapping(legacy, "Kategori lama sesuai dengan fungsi produk.")
    return CategoryMapping(None, "Bukti fungsi belum cukup untuk menentukan subkategori aktif.")
