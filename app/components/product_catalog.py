"""Tabel katalog SQLite dengan tautan listing yang sudah divalidasi."""
from __future__ import annotations

import streamlit as st

from src.products.categories import load_categories
from src.products.normalization import product_listing_url


def show_catalog_listings(rows: list[dict], *, listing_key: str | None = None) -> None:
    registry = load_categories()
    listings = [
        {"Produk": row["product_name"], "Merek": row["brand"], "Kategori": registry.path_label(row["category"]),
         "Harga": row["price"], "Mata uang": row["currency"], "Marketplace": row["marketplace"],
         "Diambil": row["scraped_at"], "URL": product_listing_url(row["product_url"])}
        for row in rows
    ]
    st.dataframe(listings, hide_index=True, width="stretch", column_config={
        "URL": st.column_config.LinkColumn("Listing asli", display_text="Buka produk ↗"),
    })
    if listing_key:
        available = [index for index, listing in enumerate(listings) if listing["URL"]]
        if available:
            index = st.selectbox("Pilih produk untuk dibuka", available, key=listing_key,
                                 format_func=lambda i: f"{i + 1}. {listings[i]['Produk']}")
            st.link_button("Buka listing asli", listings[index]["URL"], icon=":material/open_in_new:")
        else:
            st.caption("Tautan listing asli tidak tersedia untuk hasil ini.")
