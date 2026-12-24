"""Pemetaan kebutuhan lowongan dan pemeringkatan produk berbasis bukti.

Pemetaan memakai config/job_product_rules.yaml (kebutuhan -> kategori) dan
config/product_categories.yaml (validasi nama produk per kategori). Analisis tidak hanya
melihat jabatan: skill, deskripsi, dan kualifikasi lowongan ikut menjadi bukti dan menaikkan prioritas.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import yaml

from src.config import CONFIG_DIR
from src.products.categories import CategoryConfig, load_categories, padded, term_in
from src.products.classification import device_title, legacy_function_blocked, map_product_category, network_switch
from src.products.hardware import HardwareFit, assess_hardware
from src.products.normalization import listing_specifications, product_listing_url, product_source_record, words
from src.products.repository import ProductRepository

# Produk yang spesifik CCTV/surveillance hanya relevan bila lowongan memang menyebutnya.
CCTV_TERMS = ("cctv", "ip camera", "ipcam", "dvr", "nvr", "surveillance", "kamera pengawas")


@dataclass(frozen=True)
class NeedMatch:
    need: str
    category: str
    job_evidence: tuple[str, ...]
    priority: int
    reason: str
    specifications: tuple[tuple[str, re.Pattern[str]], ...]
    keywords_id: tuple[str, ...] = ()
    keywords_en: tuple[str, ...] = ()
    match_terms: tuple[str, ...] = ()
    hardware_tiers: tuple[dict, ...] = ()


@dataclass(frozen=True)
class ProductRecommendation:
    product: dict[str, Any]
    match: NeedMatch
    specification_evidence: tuple[str, ...]
    fit: HardwareFit = HardwareFit(0, "")

    @property
    def reason(self) -> str:
        text = f"{self.match.reason} Sinyal lowongan: {', '.join(self.match.job_evidence)}."
        if self.specification_evidence:
            text += f" Bukti spesifikasi: {', '.join(self.specification_evidence)}."
        return text


def job_skills(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = value
        value = parsed.split(",") if isinstance(parsed, str) else parsed
    if isinstance(value, (list, tuple)):
        return tuple(skill.strip() for skill in value if isinstance(skill, str) and skill.strip())
    return ()


@lru_cache(maxsize=1)
def load_rules() -> list[dict]:
    with (CONFIG_DIR / "job_product_rules.yaml").open(encoding="utf-8") as file:
        rules = yaml.safe_load(file)["rules"]
    known = set(load_categories().categories)
    for rule in rules:
        unknown = set(rule["categories"]) - known
        if unknown:
            raise ValueError(f"Kategori {sorted(unknown)} pada aturan '{rule['need']}' tidak ada di product_categories.yaml")
    return rules


def _matches(terms: list[str], fields: list[str]) -> tuple[str, ...]:
    return tuple(term for term in terms if any(f" {words(term)} " in field for field in fields))


def job_text(job: dict[str, Any]) -> str:
    """Seluruh teks lowongan yang dipakai sebagai bukti (judul, skill, deskripsi, kualifikasi)."""
    parts = [job.get("job_title") or "", *job_skills(job.get("required_skills")),
             job.get("job_description") or "", job.get("qualifications") or ""]
    return padded(" ".join(str(part) for part in parts))


def job_needs(job: dict[str, Any]) -> list[NeedMatch]:
    title = f" {words(job.get('job_title') or '')} "
    skills = [f" {words(skill)} " for skill in job_skills(job.get("required_skills"))]
    narrative = [f" {words(job.get(field) or '')} " for field in ("job_description", "qualifications")]
    matches = []
    for rule in load_rules():
        role_hits = _matches(rule["roles"], [title])
        skill_hits = _matches(rule["terms"], skills)
        other_hits = _matches(rule["terms"], [title, *narrative])
        evidence = tuple(dict.fromkeys((*role_hits, *skill_hits, *other_hits)))
        if not evidence:
            continue
        for category, detail in rule["categories"].items():
            required = detail.get("requires_terms")
            if required and not _matches(required, [title, *skills, *narrative]):
                continue
            keywords = detail.get("keywords") or {}
            matches.append(NeedMatch(
                need=rule["need"],
                category=category,
                job_evidence=evidence,
                priority=detail["priority"] + 4 * bool(role_hits) + 3 * min(len(skill_hits), 3)
                + min(len(other_hits), 3),
                reason=detail["reason"],
                specifications=tuple((item["label"], re.compile(item["pattern"], re.IGNORECASE))
                                     for item in detail.get("specifications", [])),
                keywords_id=tuple(keywords.get("id") or ()),
                keywords_en=tuple(keywords.get("en") or ()),
            ))
    return matches


def role_needs(analysis) -> list[NeedMatch]:
    evidence = (analysis.role["name"], *analysis.observed_skills[:3], *analysis.observed_software[:3])
    matches = []
    if analysis.has_tiers:
        minimum, standard = analysis.requirements
        for category, product in (("laptop", "laptop"), ("desktop", "komputer desktop")):
            tiers = tuple(tier for tier in (minimum, standard) if tier["computer"] in {category, "either"})
            if tiers:
                keywords = tuple(dict.fromkeys(f"{product} ram {tier['ram_gb']}gb ssd" for tier in reversed(tiers)))
                matches.append(NeedMatch(
                    "Komputer untuk " + analysis.role["name"], category, evidence, 100, tiers[-1]["reason"], (),
                    keywords, (), hardware_tiers=tiers,
                ))
    for device in analysis.devices:
        terms = tuple(term.strip() for term in device["match_terms"].split(";") if term.strip())
        matches.append(NeedMatch(device["keyword"], device["category"], evidence, device["priority"],
                                 device["reason"], (), (device["keyword"],), (), terms))
    return matches


def match_product_need(product: dict, need: NeedMatch) -> HardwareFit:
    evidence: tuple[str, ...] = ()
    if need.match_terms:
        title = padded(str(product.get("product_name") or ""))
        listing = padded(" ".join((title, *listing_specifications(product))))
        if need.category == "network" and "managed switch" in need.match_terms:
            if any(term_in(listing, term) for term in ("unmanaged", "non managed")):
                return HardwareFit(-1, "Listing menyebut switch unmanaged untuk kebutuhan switch managed")
            if term_in(listing, "managed") and term_in(title, "switch"):
                listing += " managed switch "
        evidence = tuple(term for term in need.match_terms if term_in(listing, term))
        if not evidence:
            return HardwareFit(-1, "Fungsi perangkat yang diminta belum terbukti", ("Cari bukti " + " / ".join(need.match_terms),))
    if need.hardware_tiers:
        return assess_hardware(product, need.hardware_tiers)
    details = ("Fungsi pada listing · " + ", ".join(evidence),) if evidence else ()
    return HardwareFit(0, "Sesuai fungsi perangkat pendukung" if need.keywords_id and not need.specifications
                       else "Sesuai kategori perangkat", details)


def validate_product_for_category(product: dict[str, Any], category: str,
                                  job_text_value: str, *, config: CategoryConfig | None = None) -> tuple[bool, str]:
    """Validasi fungsi produk terhadap kategori; mengembalikan (lolos, alasan).

    - Nama produk harus menyebut jenis perangkat kategori (label sumber scraper tidak cukup).
    - Aksesori/suku cadang dan produk berfungsi lain (capture card, detektor asap, DVR) ditolak.
    - Produk khusus CCTV hanya lolos bila lowongan memang menyebut CCTV/surveillance.
    """
    config = config or load_categories()
    definition = config.get(category)
    if definition is None:
        return False, "kategori tidak dikenal"
    name = padded(product.get("product_name") or "")
    if not name.strip():
        return False, "nama produk kosong"
    if not definition.legacy:
        if not config.is_active(category):
            return False, "kategori nonaktif"
        source = product_source_record(product.get("source_record"))
        evidence = {**source, **product,
                    "source_category": category, "source_subcategory": ""}
        mapping = map_product_category(evidence, preserve_legacy=False, config=config)
        return mapping.code == category, mapping.reason
    function_title = padded(device_title(product["product_name"]))
    if config.globally_excluded(function_title):
        return False, "aksesori atau suku cadang"
    if not definition.name_matches(function_title):
        return False, f"nama produk tidak menyebut {definition.label.lower()}"
    if definition.excluded(function_title):
        return False, f"fungsi produk tidak sesuai kategori {definition.label.lower()}"
    if legacy_function_blocked(category, function_title):
        return False, "fungsi utama listing berbeda dari perangkat yang dibutuhkan"
    cctv_network = (category == "network" and network_switch(function_title)
                    and any(term_in(function_title, term) for term in ("managed", "vlan", "smart switch"))
                    and not any(term_in(function_title, term) for term in ("unmanaged", "non managed")))
    if not cctv_network and any(term_in(function_title, term) for term in CCTV_TERMS):
        if not any(term_in(job_text_value, term) for term in CCTV_TERMS):
            return False, "produk khusus CCTV sedangkan lowongan tidak menyebut CCTV"
    return True, "ok"


def _valid_product_for_category(product: dict[str, Any], category: str, job_text_value: str) -> bool:
    return validate_product_for_category(product, category, job_text_value)[0]


def product_family(product: dict[str, Any]) -> str:
    """Kelompokkan produk sejenis agar hasil tidak dipenuhi model yang sama."""
    name = padded(product.get("product_name") or "")
    category = product.get("category") or ""
    definition = load_categories().get(category)
    if definition is not None:
        family = definition.family_of(name)
        # Produk berkategori yang tidak menyebut istilah keluarga mana pun dianggap satu keluarga kategori,
        # sehingga lima laptop bermodel mirip tidak mendesak kategori lain keluar dari daftar.
        return f"{category}:{family or definition.code}"
    # Fallback (kategori tidak dikenal): gunakan kata-kata awal nama produk.
    return f'{category}:{" ".join(name.split()[:3])}'


_product_family = product_family


def compare_hardware_tiers(ranked, limit: int) -> list:
    """Include one verified option per tier when both are available."""
    if limit >= 2:
        standard = next((item for item in ranked if item.fit.rank == 2), None)
        minimum = next((item for item in ranked if item.fit.rank == 1), None)
        if standard and minimum:
            return [standard, minimum]
    return []


def needs_text(needs: list[NeedMatch]) -> str:
    return padded(" ".join(evidence for match in needs for evidence in match.job_evidence))


def recommend_products(needs: list[NeedMatch], repository: ProductRepository,
                       limit: int = 4, job: dict[str, Any] | None = None,
                       require_listing: bool = False,
                       rejected: list[tuple[str, str]] | None = None) -> list[ProductRecommendation]:
    """Rekomendasi dari katalog offline: hanya membaca SQLite lokal, tanpa permintaan jaringan."""
    if not needs or limit <= 0:
        return []

    evidence_text = needs_text(needs)
    if job:
        evidence_text = f"{evidence_text} {job_text(job)}"

    config = load_categories()
    compatible = {match.category: config.recommendation_codes(match.category) for match in needs}
    codes = set().union(*compatible.values())

    def sort_key(rec: ProductRecommendation) -> tuple:
        product = rec.product
        return (
            -rec.fit.rank,
            -rec.match.priority,
            -len(rec.specification_evidence),
            -sum(detail.startswith("Terverifikasi: ") for detail in rec.fit.details),
            not product_listing_url(product.get("product_url")),
            rec.match.category != product.get("category") and config.categories[rec.match.category].legacy,
            product["product_name"].casefold(),
            product["source_id"],
            product["source_product_id"],
        )

    candidates: list[ProductRecommendation] = []
    products = repository.for_categories(codes)
    for product in repository.uncategorized_for_recommendation(codes):
        source = product_source_record(product.get("source_record"))
        evidence = {**source, **product, "source_category": source.get("source_category") or source.get("category") or product["category"]}
        product["category"] = map_product_category(evidence, preserve_legacy=False, config=config).code
        if product["category"] in codes:
            products.append(product)
    for product in products:
        category = product.get("category") or ""
        if category not in codes:
            continue
        valid, issue = validate_product_for_category(product, category, evidence_text, config=config)
        if not valid:
            if rejected is not None:
                rejected.append((product["product_name"], issue))
            continue
        if require_listing and not product_listing_url(product.get("product_url")):
            if rejected is not None:
                rejected.append((product["product_name"], "Tautan listing asli tidak tersedia."))
            continue

        specs = "\n".join((product["product_name"], *listing_specifications(product)))
        product_matches = []
        reasons = []
        for match in needs:
            if category not in compatible[match.category]:
                continue
            if (match.category != category and config.categories[match.category].legacy
                    and not validate_product_for_category(product, match.category, evidence_text, config=config)[0]):
                continue
            fit = match_product_need(product, match)
            if fit.rank >= 0:
                product_matches.append(ProductRecommendation(
                    product, match, tuple(label for label, pattern in match.specifications if pattern.search(specs)), fit,
                ))
            else:
                reasons.append(" · ".join((fit.label, *fit.details)))
        if product_matches:
            candidates.append(min(product_matches, key=sort_key))
        elif reasons and rejected is not None:
            rejected.append((product["product_name"], " / ".join(dict.fromkeys(reasons))))

    ranked = sorted(candidates, key=sort_key)

    # Tahap 1: pilih maksimal satu produk per kategori dan keluarga/fungsi.
    selected = compare_hardware_tiers(ranked, limit)
    if len(selected) == limit:
        return selected
    used_categories = {item.match.category for item in selected}
    used_families = {product_family(item.product) for item in selected}
    for candidate in ranked:
        category = candidate.match.category
        if not config.categories[category].legacy:
            category = candidate.product["category"]
        family = product_family(candidate.product)
        if category in used_categories or family in used_families:
            continue
        selected.append(candidate)
        used_categories.add(category)
        used_families.add(family)
        if len(selected) >= limit:
            return selected

    # Tahap 2: isi sisa kuota hanya dengan keluarga produk yang belum terwakili.
    for candidate in ranked:
        family = product_family(candidate.product)
        if candidate in selected or family in used_families:
            continue
        selected.append(candidate)
        used_families.add(family)
        if len(selected) >= limit:
            break
    return selected
