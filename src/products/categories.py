"""Pemuat konfigurasi kategori produk (config/product_categories.yaml).

Satu sumber kebenaran untuk label kategori, istilah validasi nama produk, keluarga produk,
kata kunci dasar, dan pemetaan ke halaman katalog sumber live. Modul lain tidak perlu
menyimpan daftar kategori sendiri; menambah kategori cukup lewat file YAML.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import yaml

from src.config import CONFIG_DIR

CATEGORIES_FILE = CONFIG_DIR / "product_categories.yaml"


def words(value: str) -> str:
    """Normalisasi teks ke kata-kata huruf kecil yang dipisah satu spasi (sama dengan normalization.words)."""
    return " ".join(re.findall(r"[\w+#]+", (value or "").casefold().replace("_", " ")))


def padded(value: str) -> str:
    return f" {words(value)} "


def term_in(text: str, term: str) -> bool:
    """Pencocokan istilah pada batas kata: ' ups ' tidak cocok dengan 'cups'."""
    return padded(term).strip() != "" and padded(term) in text


@dataclass(frozen=True)
class ProductFamily:
    name: str
    terms: tuple[str, ...]


@dataclass(frozen=True)
class ProductCategory:
    code: str
    label: str
    aliases: tuple[str, ...]
    name_terms: tuple[str, ...]
    exclude_terms: tuple[str, ...]
    families: tuple[ProductFamily, ...]
    keywords_id: tuple[str, ...]
    keywords_en: tuple[str, ...]
    sources: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def name_matches(self, text: str) -> bool:
        return any(term_in(text, term) for term in self.name_terms)

    def excluded(self, text: str) -> bool:
        return any(term_in(text, term) for term in self.exclude_terms)

    def family_of(self, text: str) -> str | None:
        for family in self.families:
            if any(term_in(text, term) for term in family.terms):
                return family.name
        return None


@dataclass(frozen=True)
class CategoryConfig:
    version: int
    global_exclude: tuple[str, ...]
    categories: dict[str, ProductCategory]

    def get(self, code: str | None) -> ProductCategory | None:
        return self.categories.get(code or "")

    def label(self, code: str | None) -> str:
        category = self.get(code)
        return category.label if category else (code or "Tidak dikategorikan")

    def globally_excluded(self, text: str) -> bool:
        return any(term_in(text, term) for term in self.global_exclude)

    def alias_lookup(self, source_category: str | None) -> str | None:
        normalized = words(source_category or "")
        if not normalized:
            return None
        for code, category in self.categories.items():
            if normalized in {words(alias) for alias in category.aliases}:
                return code
        return None


def _tuple(values: Any) -> tuple[str, ...]:
    if not values:
        return ()
    return tuple(str(v).strip() for v in values if str(v).strip())


@lru_cache(maxsize=1)
def load_categories() -> CategoryConfig:
    with CATEGORIES_FILE.open(encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}
    categories: dict[str, ProductCategory] = {}
    for code, item in (data.get("categories") or {}).items():
        item = item or {}
        keywords = item.get("keywords") or {}
        sources = {str(name): _tuple(paths) for name, paths in (item.get("sources") or {}).items()}
        categories[str(code)] = ProductCategory(
            code=str(code),
            label=str(item.get("label") or code),
            aliases=_tuple(item.get("aliases")),
            name_terms=_tuple(item.get("name_terms")),
            exclude_terms=_tuple(item.get("exclude_terms")),
            families=tuple(ProductFamily(str(f.get("name")), _tuple(f.get("terms"))) for f in item.get("families") or []),
            keywords_id=_tuple(keywords.get("id")),
            keywords_en=_tuple(keywords.get("en")),
            sources=sources,
        )
    return CategoryConfig(version=int(data.get("version") or 1), global_exclude=_tuple(data.get("global_exclude")),
                          categories=categories)


def category_codes() -> list[str]:
    return list(load_categories().categories)


def category_label(code: str | None) -> str:
    return load_categories().label(code)
