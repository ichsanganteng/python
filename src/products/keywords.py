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
        if need.hardware_tiers or need.match_terms:
            candidates.extend((kw, "id", "profil jabatan") for kw in need.keywords_id)
        for other in needs:
            if other is not need and other.category == category and other.match_terms:
                candidates.extend((kw, "id", "profil jabatan") for kw in other.keywords_id)
        for modifier in load_modifiers():
            if modifier.get("category") != category:
                continue
            triggers = [term for term in modifier.get("when_terms") or [] if term_in(text, term)]
            if triggers:
                candidates.append((str(modifier["keyword"]), str(modifier.get("language") or "id"), f"bukti: {triggers[0]}"))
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
        result = [items[index] for index in range(max_per_category)
                  for items in by_category.values() if index < len(items)]
    else:
        result.sort(key=lambda item: -item.priority)
    return result[:max_total]
