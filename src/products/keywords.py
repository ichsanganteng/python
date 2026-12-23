"""Pembuatan kata kunci produk secara dinamis dari hasil analisis lowongan.

Kata kunci diturunkan dari kategori kebutuhan (config/job_product_rules.yaml), kata kunci dasar
kategori dan pengubah berbasis bukti (config/product_categories.yaml). Kata kunci bersifat spesifik
(bukan sekadar nama jabatan), dwibahasa bila relevan, tanpa duplikat, dan dibatasi per kategori.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import yaml

from src.products.categories import CATEGORIES_FILE, load_categories, padded, term_in, words
from src.products.recommendation import NeedMatch, job_text

GENERIC_WORDS = {"dan", "atau", "untuk", "yang", "dengan", "the", "and", "for", "with"}


@dataclass(frozen=True)
class ProductKeyword:
    category: str
    keyword: str
    language: str
    need: str
    evidence: tuple[str, ...]
    priority: int
    origin: str  # rule / category / modifier


@lru_cache(maxsize=1)
def load_modifiers() -> list[dict[str, Any]]:
    with CATEGORIES_FILE.open(encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}
    return list(data.get("keyword_modifiers") or [])


def _is_specific(keyword: str) -> bool:
    tokens = [token for token in words(keyword).split() if token not in GENERIC_WORDS]
    return len(tokens) >= 2 and len(" ".join(tokens)) >= 6


def generate_product_keywords(job: dict[str, Any], needs: list[NeedMatch], *, max_total: int = 6,
                              max_per_category: int = 2) -> list[ProductKeyword]:
    """Kata kunci unik dan spesifik per kategori, diurutkan dari kebutuhan berprioritas tertinggi."""
    if not needs:
        return []
    config = load_categories()
    text = job_text(job) if job else padded(" ".join(e for n in needs for e in n.job_evidence))
    best_by_category: dict[str, NeedMatch] = {}
    for need in sorted(needs, key=lambda item: -item.priority):
        best_by_category.setdefault(need.category, need)

    result: list[ProductKeyword] = []
    seen: set[str] = set()
    by_category: dict[str, list[ProductKeyword]] = {}
    for category, need in best_by_category.items():
        definition = config.get(category)
        candidates: list[tuple[str, str, str]] = []  # (keyword, language, origin)
        evidence_keywords: list[tuple[str, str, str]] = []
        for modifier in load_modifiers():
            if modifier.get("category") != category:
                continue
            triggers = [term for term in modifier.get("when_terms") or [] if term_in(text, term)]
            if triggers:
                evidence_keywords.append((str(modifier["keyword"]), str(modifier.get("language") or "id"), f"bukti: {triggers[0]}"))
        for profile in (item for item in needs if item.category == category and (item.hardware_tiers or item.match_terms)):
            modifier = next(((kw, language) for kw, language, _ in evidence_keywords
                             if any(term_in(padded(kw), term) for term in profile.match_terms)), None)
            profile_keywords = [modifier] if modifier else [(kw, "id") for kw in profile.keywords_id]
            candidates.extend((kw, language, "profil jabatan") for kw, language in profile_keywords)
        candidates += evidence_keywords
        candidates += [(kw, "id", "aturan") for kw in need.keywords_id]
        candidates += [(kw, "en", "aturan") for kw in need.keywords_en]
        if definition is not None:
            candidates += [(kw, "id", "kategori") for kw in definition.keywords_id]
            candidates += [(kw, "en", "kategori") for kw in definition.keywords_en]
        taken = 0
        for keyword, language, origin in candidates:
            key = words(keyword)
            if not key or key in seen or (not _is_specific(keyword) and (definition is None or definition.legacy)):
                continue
            seen.add(key)
            result.append(ProductKeyword(category=category, keyword=keyword.strip(), language=language, need=need.need,
                                         evidence=need.job_evidence, priority=need.priority, origin=origin))
            by_category.setdefault(category, []).append(result[-1])
            taken += 1
            if taken >= max_per_category:
                break
    if any(need.hardware_tiers or need.match_terms for need in needs):
        first = [items[0] for items in by_category.values()]
        additional = [item for items in by_category.values() for item in items[1:]]

        def family(item: ProductKeyword) -> str | None:
            definition = config.get(item.category)
            return definition.family_of(padded(item.keyword)) if definition else None

        first_families = {item.category: family(item) for item in first}
        additional.sort(key=lambda item: (family(item) == first_families[item.category],
                                          item.origin != "profil jabatan", item.origin == "kategori"))
        result = first + additional
    else:
        result.sort(key=lambda item: -item.priority)
    return result[:max_total]
