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
from src.products.categories import load_categories, padded, term_in
from src.products.classification import map_product_category
from src.products.hardware import HardwareFit, assess_hardware
from src.products.normalization import specification_lines, words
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
            if standard["computer"] in {category, "either"} or minimum["computer"] in {category, "either"}:
                matches.append(NeedMatch(
                    "Komputer untuk " + analysis.role["name"], category, evidence, 100, standard["reason"], (),
                    (f"{product} ram {standard['ram_gb']}gb ssd",), (),
                    hardware_tiers=tuple(tier for tier in analysis.requirements if tier["computer"] in {category, "either"}),
                ))
    for device in analysis.devices:
        terms = tuple(term.strip() for term in device["match_terms"].split(";") if term.strip())
        matches.append(NeedMatch(device["keyword"], device["category"], evidence, device["priority"],
                                 device["reason"], (), (device["keyword"],), (), terms))
    return matches


def match_product_need(product: dict, need: NeedMatch) -> HardwareFit:
    if need.match_terms:
        text = _product_search_text(product) if need.category == "monitor" else str(product.get("product_name") or "")
        text = padded(text)
        if not any(term_in(text, term) for term in need.match_terms):
            return HardwareFit(-1, "Fungsi perangkat belum terbukti pada nama produk")
    return assess_hardware(product, need.hardware_tiers)


def _product_search_text(product: dict[str, Any]) -> str:
    """Gabungkan atribut produk yang relevan untuk validasi kategori."""
    parts = [
        product.get("product_name") or "",
        product.get("brand") or "",
        product.get("description") or "",
        *specification_lines(product.get("specifications")),
    ]
    return words(" ".join(str(part) for part in parts))


def validate_product_for_category(product: dict[str, Any], category: str,
                                  job_text_value: str) -> tuple[bool, str]:
    """Validasi fungsi produk terhadap kategori; mengembalikan (lolos, alasan).

    - Nama produk harus menyebut jenis perangkat kategori (label sumber scraper tidak cukup).
    - Aksesori/suku cadang dan produk berfungsi lain (capture card, detektor asap, DVR) ditolak.
    - Produk khusus CCTV hanya lolos bila lowongan memang menyebut CCTV/surveillance.
    """
    config = load_categories()
    definition = config.get(category)
    if definition is None:
        return False, "kategori tidak dikenal"
    name = padded(product.get("product_name") or "")
    if not name.strip():
        return False, "nama produk kosong"
    if not definition.legacy:
        if not config.is_active(category):
            return False, "kategori nonaktif"
        source = {}
        if product.get("source_record"):
            try:
                source = json.loads(product["source_record"])
            except (TypeError, ValueError):
                source = {}
        evidence = {**(source if isinstance(source, dict) else {}), **product,
                    "source_category": category, "source_subcategory": ""}
        mapping = map_product_category(evidence, preserve_legacy=False, config=config)
        return mapping.code == category, mapping.reason
    if config.globally_excluded(name):
        return False, "aksesori atau suku cadang"
    if not definition.name_matches(name):
        return False, f"nama produk tidak menyebut {definition.label.lower()}"
    if definition.excluded(name):
        return False, f"fungsi produk tidak sesuai kategori {definition.label.lower()}"
    if any(term_in(name, term) for term in CCTV_TERMS):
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


def needs_text(needs: list[NeedMatch]) -> str:
    return padded(" ".join(evidence for match in needs for evidence in match.job_evidence))


def recommend_products(needs: list[NeedMatch], repository: ProductRepository,
                       limit: int = 4, job: dict[str, Any] | None = None) -> list[ProductRecommendation]:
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
            -rec.match.priority,
            -rec.fit.rank,
            -len(rec.specification_evidence),
            rec.match.category != product.get("category") and config.categories[rec.match.category].legacy,
            product["product_name"].casefold(),
            product["source_id"],
            product["source_product_id"],
        )

    candidates: list[ProductRecommendation] = []
    for product in repository.for_categories(codes):
        category = product.get("category") or ""
        if category not in codes or not _valid_product_for_category(product, category, evidence_text):
            continue

        specs = "\n".join(specification_lines(product.get("specifications")))
        product_matches = []
        for match in needs:
            if category not in compatible[match.category]:
                continue
            if (match.category != category and config.categories[match.category].legacy
                    and not _valid_product_for_category(product, match.category, evidence_text)):
                continue
            fit = match_product_need(product, match)
            if fit.rank >= 0:
                product_matches.append(ProductRecommendation(
                    product, match, tuple(label for label, pattern in match.specifications if pattern.search(specs)), fit,
                ))
        if product_matches:
            candidates.append(min(product_matches, key=sort_key))

    ranked = sorted(candidates, key=sort_key)

    # Tahap 1: pilih maksimal satu produk per kategori dan keluarga/fungsi.
    selected: list[ProductRecommendation] = []
    used_categories: set[str] = set()
    used_families: set[str] = set()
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
