"""Pemuat konfigurasi kategori produk (config/product_categories.yaml).

Satu sumber kebenaran untuk label kategori, istilah validasi nama produk, keluarga produk,
kata kunci dasar, dan pemetaan ke halaman katalog sumber live. Modul lain tidak perlu
menyimpan daftar kategori sendiri; menambah kategori cukup lewat file YAML.
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.config import CONFIG_DIR, load_settings, resolve_path

CATEGORIES_FILE = CONFIG_DIR / "product_categories.yaml"


def words(value: str) -> str:
    """Normalisasi teks ke kata-kata huruf kecil yang dipisah satu spasi (sama dengan normalization.words)."""
    return " ".join(re.findall(r"[\w+#]+", (value or "").casefold().replace("_", " ")))


@lru_cache(maxsize=4096)
def padded(value: str) -> str:
    return f" {words(value)} "


def term_in(text: str, term: str) -> bool:
    """Pencocokan istilah pada batas kata: ' ups ' tidak cocok dengan 'cups'."""
    needle = padded(term)
    return needle != "  " and needle in text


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
    legacy: bool = True
    parent: str | None = None
    active: bool = True
    context_terms: tuple[str, ...] = ()
    exclude_use_terms: tuple[str, ...] = ()
    allow_global: tuple[str, ...] = ()
    equivalents: tuple[str, ...] = ()

    def name_matches(self, text: str) -> bool:
        return any(term_in(text, term) for term in self.name_terms)

    def excluded(self, text: str) -> bool:
        keyboard_with_switches = (self.code == "keyboard" and term_in(text, "mechanical keyboard")
                                  and not any(term_in(text, term) for term in (
                                      "switch set", "switch pack", "switch for", "switches for", "replacement switch"
                                  )))
        return any(term_in(text, term) for term in self.exclude_terms if not (keyboard_with_switches and term == "switch"))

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
    legacy_aliases: dict[str, str] = field(default_factory=dict)
    taxonomy_aliases: dict[str, str] = field(default_factory=dict)
    source_aliases: dict[str, str | None] = field(default_factory=dict)

    def get(self, code: str | None) -> ProductCategory | None:
        return self.categories.get(code or "")

    def label(self, code: str | None) -> str:
        category = self.get(code)
        return category.label if category else (code or "Tidak dikategorikan")

    def globally_excluded(self, text: str) -> bool:
        return any(term_in(text, term) for term in self.global_exclude)

    def alias_lookup(self, source_category: str | None) -> str | None:
        return self.legacy_aliases.get(words(source_category or ""))

    def source_code(self, value: str | None, *, taxonomy_first: bool = False) -> str | None:
        token = words(value or "")
        if token in self.source_aliases:
            return self.source_aliases[token]
        if taxonomy_first:
            return self.taxonomy_aliases.get(token) or self.legacy_aliases.get(token)
        return self.legacy_aliases.get(token) or self.taxonomy_aliases.get(token)

    def known_source(self, value: str) -> bool:
        token = words(value)
        return token in self.source_aliases or token in self.taxonomy_aliases or token in self.legacy_aliases

    def path(self, code: str | None) -> tuple[str, ...]:
        lineage = []
        while category := self.get(code):
            lineage.append(category.code)
            code = category.parent
        return tuple(reversed(lineage))

    def path_label(self, code: str | None) -> str:
        return " → ".join(self.label(node) for node in self.path(code)) or self.label(code)

    def is_active(self, code: str) -> bool:
        lineage = self.path(code)
        return bool(lineage) and all(self.categories[node].active for node in lineage)

    def descendants(self, code: str, *, active_only: bool = False) -> set[str]:
        return {node for node in self.categories
                if code in self.path(node) and (not active_only or self.is_active(node))}

    def recommendation_codes(self, code: str) -> set[str]:
        return self.descendants(code, active_only=True) | {
            node for node, category in self.categories.items()
            if code in category.equivalents and self.is_active(node)
        }


def _tuple(values: Any) -> tuple[str, ...]:
    if not values:
        return ()
    return tuple(str(v).strip() for v in values if str(v).strip())


@lru_cache(maxsize=1)
def _base_config() -> dict:
    with CATEGORIES_FILE.open(encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _build_config(overrides: dict) -> CategoryConfig:
    data = _base_config()
    legacy = data.get("categories") or {}
    taxonomy = data.get("taxonomy") or {}
    edits = overrides.get("categories", {})
    if legacy.keys() & (taxonomy.keys() | edits.keys()):
        raise ValueError("Kode kategori baru bertabrakan dengan kategori lama.")
    categories: dict[str, ProductCategory] = {}
    legacy_aliases: dict[str, str] = {}
    taxonomy_aliases: dict[str, str] = {}
    for code, original in (legacy | taxonomy | {code: {} for code in edits.keys() - taxonomy.keys()}).items():
        item = (original or {}) | edits.get(code, {})
        keywords = item.get("keywords") or {}
        sources = {str(name): _tuple(paths) for name, paths in (item.get("sources") or {}).items()}
        is_legacy = code in legacy
        categories[code] = ProductCategory(
            code=code,
            label=str(item.get("label") or code),
            aliases=_tuple(item.get("aliases")),
            name_terms=_tuple(item.get("name_terms")),
            exclude_terms=_tuple(item.get("exclude_terms")),
            families=tuple(ProductFamily(str(f.get("name")), _tuple(f.get("terms"))) for f in item.get("families") or []),
            keywords_id=_tuple(keywords.get("id")),
            keywords_en=_tuple(keywords.get("en")),
            sources=sources,
            legacy=is_legacy,
            parent=item.get("parent"),
            active=item.get("active", True),
            context_terms=_tuple(item.get("context_terms")),
            exclude_use_terms=_tuple(item.get("exclude_use_terms")),
            allow_global=_tuple(item.get("allow_global")),
            equivalents=_tuple(item.get("equivalents")),
        )
        if is_legacy:
            for alias in (*categories[code].aliases, code):
                legacy_aliases.setdefault(words(alias), code)
        else:
            for alias in (*categories[code].aliases, categories[code].label, code):
                token = words(alias)
                if taxonomy_aliases.setdefault(token, code) != code:
                    raise ValueError(f"Label atau alias taxonomy digunakan lebih dari sekali: {alias}")
    for category in categories.values():
        seen = {category.code}
        parent = category.parent
        while parent:
            if parent in seen or parent not in categories or categories[parent].legacy:
                raise ValueError(f"Induk kategori tidak valid: {category.code} → {parent}")
            seen.add(parent)
            parent = categories[parent].parent
    source_aliases = {words(alias): code for alias, code in (data.get("source_aliases") or {}).items()}
    for alias, code in overrides.get("aliases", {}).items():
        if code is not None:
            source_aliases[alias] = code
    return CategoryConfig(version=int(data.get("version") or 1), global_exclude=_tuple(data.get("global_exclude")),
                          categories=categories, legacy_aliases=legacy_aliases, taxonomy_aliases=taxonomy_aliases,
                          source_aliases=source_aliases)


def _taxonomy_db() -> Path:
    catalog = resolve_path(load_settings()["paths"]["products_database"])
    return catalog.with_suffix(".taxonomy.db")


def _read_overrides(connection: sqlite3.Connection) -> dict:
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'product_taxonomy'").fetchone():
        return {}
    row = connection.execute("SELECT overrides FROM product_taxonomy WHERE id = 1").fetchone()
    return json.loads(row[0]) if row else {}


@lru_cache(maxsize=4)
def _load_registry(path: Path, modified_ns: int | None, size: int) -> CategoryConfig:
    if modified_ns is None:
        return _build_config({})
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        return _build_config(_read_overrides(connection))


def load_categories() -> CategoryConfig:
    path = _taxonomy_db()
    try:
        stat = path.stat()
    except FileNotFoundError:
        return _load_registry(path, None, 0)
    return _load_registry(path, stat.st_mtime_ns, stat.st_size)


def _save_override(section: str, key: str, value: dict | str | None, *, create: bool = False) -> None:
    path = _taxonomy_db()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE IF NOT EXISTS product_taxonomy (id INTEGER PRIMARY KEY, overrides TEXT NOT NULL)")
        overrides = _read_overrides(connection)
        config = _build_config(overrides)
        entries = overrides.setdefault(section, {})
        if section == "categories":
            current = config.get(key)
            if current and current.legacy:
                raise ValueError("Kategori lama dilindungi.")
            if current and create:
                raise ValueError("Kode kategori sudah digunakan.")
            entries[key] = value
        else:
            if key in config.legacy_aliases or key in config.taxonomy_aliases:
                raise ValueError("Alias ini sudah menjadi bagian dari definisi kategori.")
            if value is not None and (not config.get(value) or not config.is_active(value)):
                raise ValueError("Pilih kategori tujuan yang aktif.")
            if value is None:
                entries.pop(key, None)
            else:
                entries[key] = value
        _build_config(overrides)
        connection.execute("INSERT INTO product_taxonomy VALUES (1, ?) "
                           "ON CONFLICT(id) DO UPDATE SET overrides = excluded.overrides",
                           (json.dumps(overrides, ensure_ascii=False),))
    _load_registry.cache_clear()


def save_category(code: str, *, label: str, parent: str | None, active: bool, terms: tuple[str, ...],
                  exclude_terms: tuple[str, ...] = (), create: bool = False) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,79}", code) or not label.strip():
        raise ValueError("Isi label dan kode kategori yang valid (huruf kecil, angka, atau garis bawah).")
    _save_override("categories", code, {"label": label.strip(), "parent": parent, "active": active,
                                       "name_terms": terms, "exclude_terms": exclude_terms}, create=create)


def save_source_alias(alias: str, target: str | None) -> None:
    key = words(alias)
    if not key:
        raise ValueError("Isi nama kategori atau subkategori sumber.")
    _save_override("aliases", key, target)


def category_codes() -> list[str]:
    return list(load_categories().categories)


def category_label(code: str | None) -> str:
    return load_categories().label(code)
