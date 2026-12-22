"""Pemilih hierarki kategori untuk katalog dan rekomendasi."""
from __future__ import annotations

import streamlit as st

from src.products.categories import load_categories


def choose_product_category(key: str, codes: set[str] | None = None) -> str | None:
    config = load_categories()
    available = config.categories if codes is None else {
        node for code in codes for node in config.path(code)
    }
    active = [code for code in config.categories if code in available and config.is_active(code)]
    if not active:
        return None
    roots = [code for code in active if config.categories[code].parent is None]
    selected = st.selectbox("Kategori produk", [None, *roots], key=f"{key}_root",
                            format_func=lambda code: config.label(code) if code else "Semua kategori")
    while selected is not None:
        children = [code for code in active if config.categories[code].parent == selected]
        if not children:
            break
        child = st.selectbox("Subkategori produk", [None, *children], key=f"{key}_{selected}",
                             format_func=lambda code: config.label(code) if code else "Semua subkategori")
        if child is None:
            break
        selected = child
    return selected
