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
COMPONENT_GROUP = "elektronik_komponen_komputer"
TITLE_QUALIFIER = re.compile(r"\s+(?:for|untuk|with|dengan|compatible (?:with|for)|cocok untuk|bonus)\s+", re.I)
LEADING_PROMOTION = re.compile(r"^\s*\[(?:free|bonus|promo)[^\]]*]\s*", re.I)
LEGACY_FALLBACK_EXCLUSIONS = {
    "desktop": ("desktop processor", "prosesor desktop", "CPU processor", "motherboard", "mainboard",
                "desktop switch", "access control", "face recognition", "fingerprint", "absensi",
                "speaker", "subwoofer", "soundbar", "alarm clock"),
    "server": ("server processor", "processor server", "prosesor server", "processor socket"),
    "laptop": ("mainboard", "motherboard", "CPU fan", "graphics card", "desktop processor", "cooling fan",
               "speaker bluetooth", "bluetooth speaker", "active speaker", "speaker laptop", "speaker komputer",
               "speaker multimedia", "speaker tv", "soundbar", "lcd panel", "fan laptop", "meja laptop",
               "laptop table", "laptop tray", "laptop stand", "stand laptop", "alas laptop"),
    "network": ("power switch reset", "power reset", "motherboard", "cooling fan", "smart switch",
                "wall wifi switch", "switch delay", "smart breaker", "low side switch", "timer oven", "landline phone"),
    "network_tools": ("keycap", "wall socket", "stop kontak"),
    "ssd": ("laptop", "notebook", "thinkpad", "vivobook", "yoga pro", "motherboard", "baut", "screw", "mini pc"),
    "smartphone": ("motherboard", "multimeter", "pasta solder", "solder paste", "flux solder", "LCD", "power bank",
                   "powerbank", "action cam"),
    "monitor": ("layar LED LCD laptop", "LCD laptop", "panel replacement", "power monitor", "air conditioner",
                "handheld fan", "socket", "stop kontak", "baby cam", "telephone monitor", "phone logger",
                "telephone recorder", "tire pressure", "pressure monitor", "energy monitor"),
    "keyboard": ("keyboard switch", "switch keyboard", "keycap", "key switch set", "keyboard cable",
                 "kabel keyboard", "spring cable", "coiled cable", "keyboard protector"),
    "console_adapter": ("access control", "fingerprint", "face recognition", "attendance", "absensi"),
    "ups": ("security camera", "smart home security", "ip camera", "ip cam", "nvr", "dvr"),
    "label_printer": ("cartridge", "cartridge tinta", "mainboard"),
    "pen_tablet": ("stylus pen universal", "universal stylus pen", "capacitive stylus pen"),
}
NETWORK_SWITCH_TERMS = ("ethernet", "gigabit", "poe", "network", "jaringan", "managed", "unmanaged", "vlan", "sfp")
COMPONENT_EVIDENCE = {
    "elektronik_cpu": re.compile(
        r"\b(?:processor|prosesor|cpu)\b.*\b(?:intel|amd|ryzen|lga|socket|pentium|celeron|xeon|athlon)\b"
        r"|\b(?:intel (?:core [i3579]|xeon|pentium|celeron)|(?:amd )?ryzen [3579])\b"),
    "elektronik_ram": re.compile(r"\b(?:ddr[345]|lpddr[345]x?)\b.*\b(?:ram|dimm|sodimm|so dimm|memory)\b"
                                 r"|\b(?:ram|memory module|sodimm|so dimm|dimm)\b.*\b(?:ddr[345]|lpddr[345]x?)\b"),
    "elektronik_gpu": re.compile(r"\b(?:graphics card|kartu grafis|vga card|geforce|radeon rx)\b"
                                 r"|\bvga\b.*\b(?:rtx|gtx|radeon|quadro|gddr[3-7])\b"),
}


@dataclass(frozen=True)
class CategoryMapping:
    code: str | None
    reason: str


def device_title(name: str) -> str:
    return TITLE_QUALIFIER.split(LEADING_PROMOTION.sub("", name), maxsplit=1)[0]


def network_switch(title: str) -> bool:
    return term_in(title, "switch") and any(term_in(title, term) for term in NETWORK_SWITCH_TERMS)


def legacy_function_blocked(code: str | None, title: str) -> bool:
    exclusions = LEGACY_FALLBACK_EXCLUSIONS.get(code, ())
    if code == "network" and network_switch(title):
        exclusions = tuple(term for term in exclusions if term != "smart switch")
    return (any(term_in(title, term) for term in exclusions)
            or (code == "network" and term_in(title, "switch") and not network_switch(title)))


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
        name = device_title(name)
    title = padded(name)
    if (taxonomy_input or not preserve_legacy) and any(term_in(title, term) for term in ACCESSORY_TERMS):
        return CategoryMapping(None, "Nama menunjukkan aksesori, bukan perangkat utama.")
    legacy_sources = () if taxonomy_input or not preserve_legacy else (source_subcategory, source_category)
    legacy = product_category(name, *legacy_sources, config=config)
    if legacy_function_blocked(legacy, title) and (taxonomy_input or not preserve_legacy):
        legacy = None
    radio = any(term_in(title, term) for term in RADIO_TERMS)

    if preserve_legacy and legacy and not radio and (
        (source_definition and source_definition.legacy)
        or (not source_definition and not taxonomy_input)
        or (source_code == "elektronik_komputasi_personal" and legacy == config.alias_lookup(source_subcategory))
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
        if category.legacy or not category.name_terms:
            continue
        path = config.path(code)
        if (not config.is_active(code) or (group and group not in path)
                or category_blocks(category, title, usage, config)):
            continue
        # A system title can list several installed components.
        evidence_pattern = COMPONENT_EVIDENCE.get(code)
        if COMPONENT_GROUP in path and evidence_pattern and (legacy is not None or not evidence_pattern.search(title)):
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
