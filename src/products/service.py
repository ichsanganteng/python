"""Fasad rekomendasi produk yang memisahkan jalur data secara tegas.

- data_mode == "offline": hanya katalog SQLite lokal (ProductRepository). Tidak ada objek provider
  online yang dibuat dan tidak ada permintaan jaringan.
- data_mode == "live"   : hanya LiveProductService (provider online + cache terpisah). Katalog offline
  tidak dibaca, sehingga hasil live tidak pernah tercampur data lokal.

Keduanya mengembalikan ProductRecommendationResult dengan kartu produk yang seragam untuk UI.
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from src.config import get_path, load_settings
from src.database.roles import RoleAnalysis, RoleRepository
from src.nlp.salary_parser import format_rupiah
from src.products.categories import category_label, load_categories
from src.products.discovery import external_product_searches, product_search_queries
from src.products.keywords import ProductKeyword
from src.products.normalization import listing_specifications, product_image_url, product_listing_url, product_source_record, text
from src.products.recommendation import NeedMatch, job_needs, recommend_products, role_needs
from src.products.repository import ProductRepository
from src.utils.time_utils import iso_now
from src.utils.logging_config import get_logger

MODE_OFFLINE = "offline"
MODE_LIVE = "live"
MODE_LABELS = {MODE_OFFLINE: "Dataset lokal aktif", MODE_LIVE: "Pencarian online"}
logger = get_logger("products.recommendation")


@dataclass
class ProductCard:
    name: str
    category: str
    category_label: str
    need: str
    reason: str
    mode: str
    price: float | None = None
    price_max: float | None = None
    currency: str | None = None
    brand: str | None = None
    marketplace: str | None = None
    source_name: str | None = None
    product_url: str | None = None
    image_url: str | None = None
    description: str | None = None
    specifications: tuple[str, ...] = ()
    specification_evidence: tuple[str, ...] = ()
    fetched_at: str | None = None
    evidence: tuple[str, ...] = ()
    score: float | None = None
    provider: str | None = None
    availability: str | None = None
    hardware_status: str = ""
    hardware_evidence: tuple[str, ...] = ()
    taxonomy_category: str | None = None
    seller_name: str | None = None
    match_level: str = "Partial Match"

    @property
    def price_text(self) -> str:
        if self.price is None:
            return "Harga tidak tersedia"
        if not self.currency:
            return f"{self.price:,.2f} · Mata uang tidak tersedia"
        base = format_rupiah(self.price) if self.currency == "IDR" else f"{self.currency} {self.price:,.2f}"
        if self.price_max and self.price_max > self.price:
            top = format_rupiah(self.price_max) if self.currency == "IDR" else f"{self.currency} {self.price_max:,.2f}"
            return f"{base} – {top}"
        return base


@dataclass
class ProductRecommendationResult:
    mode: str
    status: str                       # success | partial | empty | no_needs | failed | no_provider | catalog_unreadable | disabled
    message: str
    cards: list[ProductCard] = field(default_factory=list)
    needs: list[NeedMatch] = field(default_factory=list)
    keywords: list[ProductKeyword] = field(default_factory=list)
    provider_rows: list[dict[str, Any]] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)
    unconfigured_providers: list[tuple[str, str]] = field(default_factory=list)
    providers_active: list[str] = field(default_factory=list)
    fetched_at: str = ""
    elapsed_ms: int = 0
    from_cache_count: int = 0
    products_found: int = 0
    rejected: list[tuple[str, str]] = field(default_factory=list)
    duplicates: int = 0
    search_links: list[tuple[str, str, list[tuple[str, str]]]] = field(default_factory=list)
    role_analysis: RoleAnalysis | None = None

    @property
    def mode_label(self) -> str:
        return MODE_LABELS.get(self.mode, self.mode)

    @property
    def ok(self) -> bool:
        return self.status in {"success", "partial"}


def _search_links(needs: list[NeedMatch]) -> list[tuple[str, str, list[tuple[str, str]]]]:
    return [(label, query, external_product_searches(query)) for label, query in product_search_queries(needs)]


def _job_product_needs(job: dict[str, Any], analysis: RoleAnalysis) -> list[NeedMatch]:
    config = load_categories()
    matched = [need for need in job_needs(job) if config.is_active(need.category)]
    if not analysis.role:
        return matched
    role_matches = [need for need in role_needs(analysis) if config.is_active(need.category)]
    covered = {need.category for need in role_matches}
    if analysis.has_tiers:
        # Preserve the form factor selected by the role profile.
        covered.update(("laptop", "desktop"))
    return role_matches + [need for need in matched if need.category not in covered]


def analyze_job_role(job: dict[str, Any], role_repository: RoleRepository | None = None) -> RoleAnalysis:
    try:
        return (role_repository or RoleRepository()).analyze(job)
    except (sqlite3.Error, OSError, ValueError):
        logger.exception("Master jabatan SQLite tidak dapat dibaca.")
        return RoleAnalysis("unavailable")


def _offline_cards(recommendations, mode: str = MODE_OFFLINE) -> list[ProductCard]:
    cards = []
    config = load_categories()
    for item in recommendations:
        product = item.product
        source = product_source_record(product.get("source_record"))
        url = product_listing_url(product.get("product_url"))
        marketplace = product.get("marketplace")
        seller = text(source.get("seller_name")) or text(source.get("seller"))
        if url and urlsplit(url).hostname in {"tokopedia.com", "www.tokopedia.com"}:
            if (source.get("_compact") or product.get("source_id") == "tokopedia") and marketplace and marketplace.casefold() != "tokopedia":
                seller = seller or marketplace
            marketplace = "Tokopedia"
        elif product.get("source_id") == "plaza it":
            seller = seller or "Plaza IT"
        cards.append(ProductCard(
            name=product["product_name"], category=product["category"], category_label=config.path_label(product["category"]),
            need=item.match.need, reason=item.match.reason, mode=mode, price=product.get("price"), currency=product.get("currency"),
            brand=product.get("brand"), marketplace=marketplace, source_name="Katalog Offline (SQLite)", seller_name=seller,
            product_url=url, image_url=product_image_url(product.get("image_url")),
            description=product.get("description"), specifications=listing_specifications(product),
            specification_evidence=item.specification_evidence, fetched_at=product.get("scraped_at"),
            evidence=item.match.job_evidence, provider="catalog",
            hardware_status=item.fit.label, hardware_evidence=item.fit.details, match_level=item.fit.level,
        ))
    return cards


def _live_cards(recommendations) -> list[ProductCard]:
    cards = []
    config = load_categories()
    for item in recommendations:
        product = item.product
        cards.append(ProductCard(
            name=product["product_name"], category=product.get("category") or item.need.category,
            category_label=config.path_label(product.get("taxonomy_category") or product.get("category") or item.need.category),
            need=item.need.need, reason=item.reason, mode=MODE_LIVE, price=product.get("price"),
            price_max=product.get("price_max"), currency=product.get("currency"), brand=product.get("brand"),
            marketplace=product.get("marketplace"), source_name=product.get("source_name"),
            product_url=product_listing_url(product.get("product_url"), tokopedia=product.get("provider") == "tokopedia"),
            image_url=product_image_url(product.get("image_url")),
            description=product.get("description"), specifications=listing_specifications(product),
            fetched_at=product.get("fetched_at"), evidence=item.need.job_evidence, score=item.score.total,
            provider=product.get("provider"), availability=product.get("availability"),
            hardware_status=item.fit.label, hardware_evidence=item.fit.details,
            taxonomy_category=product.get("taxonomy_category"),
            seller_name=product.get("seller_name"), match_level=item.fit.level,
        ))
    return cards


def recommend_offline(job: dict[str, Any], *, repository: ProductRepository | None = None,
                      limit: int | None = None, analysis: RoleAnalysis | None = None) -> ProductRecommendationResult:
    """Jalur OFFLINE: baca katalog SQLite lokal saja."""
    started = time.perf_counter()
    analysis = analysis or analyze_job_role(job)
    needs = _job_product_needs(job, analysis)
    links = _search_links(needs)
    if not needs:
        return ProductRecommendationResult(MODE_OFFLINE, "no_needs",
                                           "Rekomendasi belum tersedia untuk kebutuhan pada lowongan ini.",
                                           fetched_at=iso_now(), search_links=links, role_analysis=analysis)
    repo = repository or ProductRepository(get_path("products_database"))
    if not repo.path.is_file():
        return ProductRecommendationResult(MODE_OFFLINE, "catalog_missing",
                                           "Database produk belum tersedia. Impor dataset melalui Admin Data.",
                                           needs=needs, fetched_at=iso_now(), search_links=links, role_analysis=analysis)
    limit = int(limit or load_settings().get("products", {}).get("offline_limit", 4))
    rejected: list[tuple[str, str]] = []
    try:
        recommendations = recommend_products(needs, repo, limit=limit, job=job, rejected=rejected)
    except (sqlite3.Error, OSError):
        return ProductRecommendationResult(MODE_OFFLINE, "catalog_unreadable", "Katalog produk sedang tidak dapat dibaca.",
                                           needs=needs, fetched_at=iso_now(), search_links=links, role_analysis=analysis)
    cards = _offline_cards(recommendations)
    if cards:
        status, message = "success", f"{len(cards)} produk dari katalog lokal (data/products.db)."
    else:
        status, message = "empty", "Katalog tidak memiliki produk yang cocok untuk lowongan ini."
    return ProductRecommendationResult(MODE_OFFLINE, status, message, cards=cards, needs=needs, fetched_at=iso_now(),
                                       elapsed_ms=int((time.perf_counter() - started) * 1000), products_found=len(cards),
                                       search_links=links, role_analysis=analysis, rejected=rejected)


def recommend_live(job: dict[str, Any], *, live_service=None, refresh: bool = False, progress=None,
                   limit: int | None = None, analysis: RoleAnalysis | None = None) -> ProductRecommendationResult:
    """Jalur LIVE: provider online saja; katalog offline tidak dibaca."""
    from src.products.live.service import LiveProductService

    analysis = analysis or analyze_job_role(job)
    needs = _job_product_needs(job, analysis)
    links = _search_links(needs)
    service = live_service or LiveProductService()
    result = service.recommend(job, needs, refresh=refresh, progress=progress, limit=limit)
    return ProductRecommendationResult(
        MODE_LIVE, result.status, result.message, cards=_live_cards(result.recommendations), needs=needs,
        keywords=result.keywords, provider_rows=result.provider_rows(), failed_sources=result.failed_sources,
        unconfigured_providers=result.providers_unconfigured, providers_active=result.providers_active,
        fetched_at=result.fetched_at, elapsed_ms=result.elapsed_ms,
        from_cache_count=result.from_cache_count, products_found=result.products_found, rejected=result.rejected,
        duplicates=result.duplicates, search_links=links, role_analysis=analysis,
    )


def recommend_for_job(job: dict[str, Any], data_mode: str, *, refresh: bool = False, repository: ProductRepository | None = None,
                      live_service=None, progress=None, analysis: RoleAnalysis | None = None) -> ProductRecommendationResult:
    """Pilih jalur berdasarkan mode data yang dipilih pengguna. Tidak ada fallback diam-diam antar mode."""
    if data_mode == MODE_LIVE:
        return recommend_live(job, live_service=live_service, refresh=refresh, progress=progress, analysis=analysis)
    return recommend_offline(job, repository=repository, analysis=analysis)
