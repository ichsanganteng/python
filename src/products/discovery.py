"""Pembuatan pencarian produk eksternal berdasarkan kebutuhan lowongan.

Modul ini tidak mengarang hasil produk. Ia membuat tautan pencarian langsung
ke katalog publik; hasil dan harga tetap diverifikasi pada situs tujuan.
"""
from __future__ import annotations

from urllib.parse import quote_plus

from src.products.recommendation import NeedMatch

def product_search_queries(needs: list[NeedMatch], limit: int = 5) -> list[tuple[str, str]]:
    """Kembalikan query unik yang diturunkan dari nama kebutuhan dan bukti lowongan."""
    queries: list[tuple[str, str]] = []
    seen: set[str] = set()
    for need in sorted(needs, key=lambda item: -item.priority):
        terms = [need.need, *need.job_evidence[:2]]
        if need.hardware_tiers or need.match_terms:
            terms = list(need.keywords_id[:1] or need.keywords_en[:1]) or terms
        query = " ".join(dict.fromkeys(term.strip() for term in terms if term.strip()))
        key = query.casefold()
        if key and key not in seen:
            seen.add(key)
            queries.append((need.need, query + " Indonesia"))
        if len(queries) >= limit:
            break
    return queries

def external_product_searches(query: str) -> list[tuple[str, str]]:
    """Tautan pencarian publik; bukan klaim bahwa produk telah ditemukan."""
    encoded = quote_plus(query)
    return [
        ("Google Shopping", f"https://www.google.com/search?tbm=shop&q={encoded}"),
        ("Tokopedia", f"https://www.tokopedia.com/search?st=product&q={encoded}"),
        ("Shopee", f"https://shopee.co.id/search?keyword={encoded}"),
    ]
