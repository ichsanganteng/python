"""Layanan rekomendasi produk mode Live: kata kunci dinamis -> provider online -> validasi -> ranking.

Layanan ini TIDAK membaca katalog offline (data/products.db). Hasil provider disimpan sementara di
cache terpisah (data/cache) dengan TTL; `refresh=True` mengabaikan cache dan mengambil data terbaru.
Kegagalan setiap provider dicatat per sumber dan tidak pernah ditutupi dengan data lain.
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from src.config import get_path, load_settings
from src.products.categories import category_label, load_categories
from src.products.classification import map_product_category
from src.products.hardware import HardwareFit
from src.products.keywords import ProductKeyword, generate_product_keywords
from src.products.live.base import (
    OK_STATUSES, STATUS_AUTH_ERROR, STATUS_BLOCKED, STATUS_NOT_CONFIGURED, STATUS_RATE_LIMITED, STATUS_SKIPPED,
    STATUS_SUCCESS, STATUS_TIMEOUT, BaseProductProvider, ProviderResult, classify_exception,
)
from src.products.live.cache import LiveProductCache
from src.products.normalization import product_category, product_listing_url
from src.products.quality import ProductScore, dedupe_products, score_product, validate_candidate
from src.products.recommendation import NeedMatch, compare_hardware_tiers, job_text, match_product_need, product_family
from src.utils.logging_config import get_logger
from src.utils.time_utils import iso_now

logger = get_logger("products.live")
ProgressFn = Callable[[str, float], None]

STATUS_LABELS = {
    "success": "berhasil", "empty": "tidak ada hasil", "failed": "gagal", "blocked": "ditolak sumber",
    "timeout": "waktu habis", "not_configured": "belum dikonfigurasi", "skipped": "dilewati",
    "rate_limited": "dibatasi laju",
    "auth_error": "autentikasi gagal",
}


@dataclass
class LiveRecommendation:
    product: dict[str, Any]
    need: NeedMatch
    score: ProductScore
    keyword: str
    fit: HardwareFit = HardwareFit(0, "")

    @property
    def reason(self) -> str:
        notes = "; ".join(self.score.notes[:4])
        return f"{self.need.reason} {notes.capitalize() + '.' if notes else ''}".strip()


@dataclass
class LiveProductResult:
    status: str                      # success | partial | empty | failed | no_provider | no_needs | disabled
    message: str
    recommendations: list[LiveRecommendation] = field(default_factory=list)
    provider_results: list[ProviderResult] = field(default_factory=list)
    keywords: list[ProductKeyword] = field(default_factory=list)
    candidates_total: int = 0
    rejected: list[tuple[str, str]] = field(default_factory=list)
    duplicates: int = 0
    fetched_at: str = ""
    elapsed_ms: int = 0
    from_cache_count: int = 0
    providers_active: list[str] = field(default_factory=list)
    providers_unconfigured: list[tuple[str, str]] = field(default_factory=list)

    @property
    def failed_sources(self) -> list[str]:
        return sorted({r.source_name for r in self.provider_results
                       if r.status not in OK_STATUSES | {STATUS_SKIPPED, STATUS_NOT_CONFIGURED}})

    @property
    def products_found(self) -> int:
        return sum(r.products_found for r in self.provider_results)

    def provider_rows(self) -> list[dict[str, Any]]:
        rows = []
        for r in self.provider_results:
            rows.append({"Sumber": r.source_name, "Kata kunci": r.keyword, "Kategori": category_label(r.category),
                         "Status": STATUS_LABELS.get(r.status, r.status), "Produk": r.products_found,
                         "Dari cache": "ya" if r.from_cache else "tidak", "Waktu (ms)": r.elapsed_ms,
                         "Diambil": r.fetched_at, "Pesan": r.error_message or ""})
        return rows


def build_providers(settings: dict[str, Any] | None = None) -> list[BaseProductProvider]:
    """Instansiasi Tokopedia sebagai sumber utama, lalu provider tambahan."""
    from src.products.live.ebay_browse import EbayBrowseProvider
    from src.products.live.plazait import PlazaITProvider
    from src.products.live.serpapi_shopping import SerpApiShoppingProvider
    from src.products.live.serper_shopping import SerperShoppingProvider
    from src.products.live.tokopedia import TokopediaProvider

    cfg = (settings or load_settings()).get("products", {}).get("live", {})
    options = cfg.get("providers", {}) or {}
    timeout = float(cfg.get("request_timeout_sec", 12))
    rate = float(cfg.get("rate_limit_sec", 2.0))
    classes = [TokopediaProvider, PlazaITProvider, SerpApiShoppingProvider, SerperShoppingProvider, EbayBrowseProvider]
    return [cls(options.get(cls.code, {}), timeout_sec=timeout, rate_limit_sec=rate) for cls in classes]


class LiveProductService:
    def __init__(self, providers: list[BaseProductProvider] | None = None, cache: LiveProductCache | None = None,
                 settings: dict[str, Any] | None = None) -> None:
        self.settings = settings or load_settings()
        self.cfg = self.settings.get("products", {}).get("live", {})
        self.providers = providers if providers is not None else build_providers(self.settings)
        self.cache = cache
        if self.cache is None:
            try:
                self.cache = LiveProductCache(
                    get_path("live_cache_dir") / "live_products_cache.db",
                    ttl_minutes=int(self.cfg.get("cache_ttl_minutes", 360)),
                    max_entries=int(self.cfg.get("cache_max_entries", 400)),
                )
            except (sqlite3.Error, OSError):
                logger.warning("Cache SQLite produk live tidak dapat dibuka.")

    # ----------------------------------------------------------------- info
    def provider_overview(self) -> list[dict[str, Any]]:
        rows = []
        for provider in self.providers:
            if not provider.enabled:
                status = "nonaktif (settings.yaml)"
            elif provider.is_configured():
                status = "terkonfigurasi"
            else:
                status = "belum dikonfigurasi"
            rows.append({"Provider": provider.name, "Kode": provider.code, "Status": status,
                         "Prioritas": "utama" if provider.code == "tokopedia" else
                         "sekunder" if provider.code == "plazait" else "opsional",
                         "Dasar akses": provider.access_note, "Cara aktivasi": provider.configuration_hint})
        return rows

    def configured_providers(self) -> list[BaseProductProvider]:
        return [p for p in self.providers if p.enabled and p.is_configured()]

    # ------------------------------------------------------------ pipeline
    def recommend(self, job: dict[str, Any], needs: list[NeedMatch], *, refresh: bool = False,
                  progress: ProgressFn | None = None, limit: int | None = None,
                  keywords: list[ProductKeyword] | None = None) -> LiveProductResult:
        started = time.perf_counter()
        limit = int(limit or self.cfg.get("limit", 6))
        if not self.cfg.get("enabled", True):
            return LiveProductResult("disabled", "Mode live produk dinonaktifkan di settings.yaml.", fetched_at=iso_now())
        if not needs:
            return LiveProductResult("no_needs", "Lowongan ini belum memiliki kebutuhan perangkat yang dapat dipetakan.",
                                     fetched_at=iso_now())
        if keywords is None:
            keywords = generate_product_keywords(job, needs, max_total=int(self.cfg.get("max_keywords", 6)),
                                                 max_per_category=int(self.cfg.get("max_keywords_per_category", 2)))
        providers = self.configured_providers()
        unconfigured = [(p.name, p.configuration_hint) for p in self.providers if p.enabled and not p.is_configured()]
        if not providers:
            return LiveProductResult("no_provider", "Belum ada provider online yang terkonfigurasi.",
                                     keywords=keywords, providers_unconfigured=unconfigured, fetched_at=iso_now())

        per_keyword = int(self.cfg.get("results_per_keyword", 10))
        provider_results: list[ProviderResult] = []
        total_calls = max(1, len(keywords) * len(providers))
        done = 0
        for provider in providers:
            for index, keyword in enumerate(keywords):
                done += 1
                if progress:
                    progress(f"{provider.name}: '{keyword.keyword}'", done / total_calls)
                cached = None
                if self.cache is not None and provider.cache_results and not refresh:
                    try:
                        cached = self.cache.get(provider.code, keyword.category, keyword.keyword)
                    except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError):
                        logger.warning("Entri cache provider %s tidak dapat dibaca.", provider.code)
                if cached is not None:
                    provider_results.append(cached)
                    continue
                try:
                    result = provider.search(keyword.keyword, keyword.category, limit=per_keyword)
                except Exception as exc:  # provider yang menyalahi kontrak tidak boleh menjatuhkan aplikasi
                    status, message = classify_exception(exc)
                    logger.warning("Provider %s gagal dengan status %s.", provider.code, status)
                    result = ProviderResult(provider.code, provider.name, keyword.keyword, keyword.category,
                                            status=status, error_message=message,
                                            fetched_at=iso_now())
                provider_results.append(result)
                if result.ok and provider.cache_results and self.cache is not None:
                    try:
                        self.cache.put(result)
                    except (sqlite3.Error, OSError):
                        logger.warning("Cache provider %s tidak dapat diperbarui.", provider.code)
                if result.status in {STATUS_AUTH_ERROR, STATUS_BLOCKED, STATUS_NOT_CONFIGURED, STATUS_RATE_LIMITED, STATUS_TIMEOUT}:
                    done += len(keywords) - index - 1
                    break

        recommendations, rejected, duplicates, candidates_total = self._rank(job, needs, provider_results, limit)
        failures = [r for r in provider_results if r.status not in OK_STATUSES | {STATUS_SKIPPED, STATUS_NOT_CONFIGURED}]
        responded = [r for r in provider_results if r.ok]
        if recommendations and not failures:
            status, message = "success", f"{len(recommendations)} produk relevan dari sumber online."
        elif recommendations:
            status = "partial"
            message = (f"{len(recommendations)} produk relevan; sumber gagal: "
                       + ", ".join(sorted({r.source_name for r in failures})) + ".")
        elif failures and (responded or any(r.products for r in provider_results)):
            status, message = "partial", ("Belum ada listing yang lolos validasi. Sumber gagal: "
                                          + ", ".join(sorted({r.source_name for r in failures})) + ".")
        elif any(r.products for r in provider_results):
            status, message = "empty", "Sumber online merespons tetapi tidak ada produk yang lolos validasi relevansi."
        elif responded:
            status, message = "empty", "Sumber online merespons tanpa hasil produk."
        elif not failures:
            status, message = "empty", "Kategori perangkat yang diminta belum dicakup oleh provider."
        else:
            status = "failed"
            message = "Semua sumber online gagal diakses: " + ", ".join(sorted({r.source_name for r in failures})) + "."
        return LiveProductResult(
            status=status, message=message, recommendations=recommendations, provider_results=provider_results,
            keywords=keywords, candidates_total=candidates_total, rejected=rejected, duplicates=duplicates,
            fetched_at=iso_now(), elapsed_ms=int((time.perf_counter() - started) * 1000),
            from_cache_count=sum(1 for r in provider_results if r.from_cache),
            providers_active=list(dict.fromkeys(
                r.source_name for r in provider_results if r.status == STATUS_SUCCESS and r.products and not r.from_cache
            )), providers_unconfigured=unconfigured,
        )

    def _rank(self, job: dict[str, Any], needs: list[NeedMatch], provider_results: list[ProviderResult], limit: int):
        text = job_text(job)
        description = " ".join(str(job.get(k) or "") for k in ("job_description", "qualifications"))
        config = load_categories()
        category_needs: dict[str, list[NeedMatch]] = {}
        for need in sorted(needs, key=lambda n: -n.priority):
            category_needs.setdefault(need.category, []).append(need)
        taxonomy_needs = {code: config.descendants(code, active_only=True) for code in category_needs
                          if config.get(code) is not None and not config.categories[code].legacy}

        records: list[dict[str, Any]] = []
        rejected: list[tuple[str, str]] = []
        for result in provider_results:
            for product in result.products:
                record = product.as_record()
                source_category = (record.get("extra") or {}).get("source_category")
                if product.provider == "tokopedia":
                    mapped_code = record["category"]
                    record["category"] = result.category
                else:
                    record["category"] = record.get("category") or result.category
                    mapped_code = map_product_category(
                        {**record, "category": None, "source_category": source_category},
                        preserve_legacy=False, config=config,
                    ).code
                category = config.get(mapped_code)
                if category and not category.legacy:
                    record["taxonomy_category"] = category.code
                if result.category in taxonomy_needs:
                    if mapped_code not in taxonomy_needs[result.category]:
                        rejected.append((record.get("product_name") or "(tanpa nama)",
                                         "Fungsi produk tidak cocok dengan kategori yang dipilih."))
                        continue
                    record["category"] = mapped_code
                # Produk yang namanya jelas menunjuk kategori lain yang juga dibutuhkan (mis. network adapter
                # pada halaman "Network Tools") dinilai pada kategori yang benar, bukan kategori kata kuncinya.
                by_name = product_category(record.get("product_name") or "", config=config)
                if result.category not in taxonomy_needs and by_name in category_needs and by_name != record["category"]:
                    record["category"] = by_name
                if product.availability == "out_of_stock":
                    rejected.append((product.product_name, "Stok kosong menurut sumber."))
                    continue
                if not product_listing_url(record["product_url"], tokopedia=product.provider == "tokopedia"):
                    rejected.append((product.product_name, "URL produk tidak valid atau bukan tautan listing asli."))
                    continue
                ok, reason = validate_candidate(record, record["category"], text)
                if not ok:
                    rejected.append((record.get("product_name") or "(tanpa nama)", reason))
                    continue
                records.append(record)
        candidates_total = len(records) + len(rejected)
        unique, duplicates = dedupe_products(records)

        scored: list[LiveRecommendation] = []
        for record in unique:
            matches = list(category_needs.get(record["category"], ()))
            for code, descendants in taxonomy_needs.items():
                if code != record["category"] and record["category"] in descendants:
                    matches.extend(category_needs[code])
            if not matches:
                continue
            assessments = [(need, match_product_need(record, need)) for need in matches]
            need, fit = max(assessments, key=lambda entry: (entry[1].rank, entry[0].priority))
            if fit.rank < 0:
                rejected.append((record["product_name"], " · ".join((fit.label, *fit.details))))
                continue
            score = score_product(record, need, record.get("keyword") or "", text, description,
                                  int(record.get("source_quality") or 2))
            scored.append(LiveRecommendation(record, need, score, record.get("keyword") or "", fit))
        scored.sort(key=lambda item: (-item.fit.rank, item.product.get("provider") != "tokopedia",
                                      -item.score.total, -item.need.priority, item.product["product_name"].casefold()))

        # Keberagaman: satu produk per keluarga; kategori digilir sesuai prioritas kebutuhan, lalu sisa kuota per skor.
        selected = compare_hardware_tiers(scored, limit)
        used_families = {product_family(item.product) for item in selected}
        by_category: dict[str, list[LiveRecommendation]] = {}
        for item in scored:
            by_category.setdefault(item.need.category, []).append(item)
        order = sorted(by_category, key=lambda c: -category_needs[c][0].priority)
        progress_made = True
        while progress_made and len(selected) < limit:
            progress_made = False
            for category in order:
                for item in by_category[category]:
                    family = product_family(item.product)
                    if item in selected or family in used_families:
                        continue
                    selected.append(item)
                    used_families.add(family)
                    progress_made = True
                    break
                if len(selected) >= limit:
                    break
        # Sisa kuota: utamakan keluarga produk yang belum terwakili; keluarga yang sama maksimal dua produk.
        family_count: dict[str, int] = {}
        for item in selected:
            family_count[product_family(item.product)] = family_count.get(product_family(item.product), 0) + 1
        for allow_repeat in (False, True):
            for item in scored:
                if len(selected) >= limit:
                    break
                if item in selected:
                    continue
                family = product_family(item.product)
                count = family_count.get(family, 0)
                if (not allow_repeat and count) or count >= 2:
                    continue
                selected.append(item)
                family_count[family] = count + 1
        return selected, rejected, duplicates, candidates_total
