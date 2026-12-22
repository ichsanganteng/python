"""Katalog produk dan kontrol pembaruan live scraper."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
from src.config import get_path
from src.products.live_scraper import run_live_product_scrape
from src.products.repository import open_readonly

st.title("Katalog Produk Teknologi")
st.caption("Data produk digunakan sebagai perangkat pendukung setelah pengguna memilih lowongan.")

db = get_path("products_database")
if db.is_file():
    try:
        with open_readonly(db) as conn:
            total = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            categories = conn.execute(
                "SELECT category, COUNT(*) FROM products WHERE category IS NOT NULL GROUP BY category ORDER BY COUNT(*) DESC"
            ).fetchall()
            rows = conn.execute(
                """SELECT product_name, brand, category, price, currency, marketplace, product_url
                   FROM products ORDER BY scraped_at DESC LIMIT 100"""
            ).fetchall()
        st.metric("Produk tersimpan", total)
        if categories:
            st.dataframe([{"Kategori": r[0], "Jumlah": r[1]} for r in categories], hide_index=True, use_container_width=True)
        if rows:
            st.dataframe([
                {"Produk": r[0], "Merek": r[1], "Kategori": r[2], "Harga": r[3],
                 "Mata uang": r[4], "Sumber": r[5], "URL": r[6]}
                for r in rows
            ], hide_index=True, use_container_width=True)
        else:
            st.info("Katalog masih kosong. Jalankan pembaruan produk setelah konfigurasi scraper.")
    except Exception as exc:
        st.error(f"Database katalog tidak dapat dibaca: {exc}")
else:
    st.info("Database produk belum dibuat.")

st.divider()
st.subheader("Perbarui katalog melalui Live Product Scraping")
st.warning("Scraping dibatasi maksimal 200 kandidat dan 3 halaman per sumber. Sumber yang menolak akses atau dibatasi robots.txt harus dilewati.")
with st.expander("Pengaturan scraping", expanded=False):
    target = st.number_input("Target maksimum kandidat", min_value=1, max_value=200, value=60)
    pages = st.number_input("Maksimum halaman per sumber", min_value=1, max_value=3, value=2)
if st.button("Mulai Live Product Scraping", type="primary"):
    with st.status("Menjalankan scraper produk…", expanded=True) as status:
        result = run_live_product_scrape(target=int(target), max_pages=int(pages))
        if result.status == "success":
            status.update(label=result.message, state="complete")
            st.success(f"Produk baru: {result.imported} · diperbarui: {result.updated} · ditolak: {result.rejected}")
            st.rerun()
        else:
            status.update(label=result.message, state="error")
            st.error(result.message)
        if result.output:
            with st.expander("Log scraper"):
                st.code(result.output[-6000:])
