"""Detail lowongan dan perangkat pendukung bagi lowongan terpilih."""
from __future__ import annotations

import sqlite3

import streamlit as st

from app.components.ui import location_text, salary_text
from src.config import get_path
from src.nlp.salary_parser import format_rupiah
from src.products.normalization import CATEGORY_LABELS, specification_lines, web_url
from src.products.recommendation import ProductRecommendation, job_needs, job_skills, recommend_products
from src.products.repository import ProductRepository
from src.products.discovery import external_product_searches, product_search_queries


def _show_product(recommendation: ProductRecommendation) -> None:
    product = recommendation.product
    match = recommendation.match
    with st.container(border=True):
        st.text(product["product_name"])
        if image := web_url(product["image_url"]):
            st.image(image, width=160)
        currency, amount = product["currency"], product["price"]
        if currency and amount is not None:
            price = format_rupiah(amount) if currency == "IDR" else f"{currency} {amount:,.2f}"
        else:
            price = "Harga tidak tersedia" if amount is None else "Mata uang tidak tersedia"
        st.text(f'{product["brand"] or "Merek tidak tersedia"} · {price}')
        source = f'Sumber: {product["marketplace"]}'
        if product["scraped_at"]:
            source += f' · Diambil {product["scraped_at"]}'
        st.text(source)
        st.text(f'{CATEGORY_LABELS[match.category]} · {match.need}')
        st.caption(f'{match.reason} Sinyal lowongan: {", ".join(match.job_evidence)}.')
        lines = specification_lines(product["specifications"])
        if lines:
            with st.expander("Spesifikasi produk"):
                st.text("\n".join(lines))
            if recommendation.specification_evidence:
                st.caption(f'Bukti spesifikasi: {", ".join(recommendation.specification_evidence)}.')
            else:
                st.caption("Spesifikasi yang mendukung kebutuhan ini belum tercantum.")
        else:
            st.caption("Spesifikasi belum tersedia. Kecocokan berdasarkan kategori perangkat.")
        if product["description"]:
            with st.expander("Deskripsi produk"):
                st.text(product["description"])
        if url := web_url(product["product_url"]):
            st.link_button("Lihat produk di sumber asli", url)
        else:
            st.caption("Tautan produk belum tersedia.")


def show_job_detail(job: dict) -> None:
    with st.container(border=True):
        st.subheader("Detail lowongan")
        st.text(job.get("job_title") or "Judul tidak tersedia")
        st.text(f'{job.get("company_name") or "Perusahaan tidak dicantumkan"} · {location_text(job)}')
        st.text(salary_text(job))
        for key, label in (("job_description", "Deskripsi pekerjaan"), ("qualifications", "Kualifikasi")):
            st.markdown(f"**{label}**")
            st.text(job.get(key) or "Tidak dicantumkan")
        st.markdown("**Skill yang dibutuhkan**")
        st.text(", ".join(job_skills(job.get("required_skills"))) or "Tidak dicantumkan")
        if url := web_url(job.get("job_url")):
            st.link_button("Buka detail di sumber lowongan", url)

    st.subheader("Rekomendasi Produk Teknologi Pendukung Pekerjaan")
    needs = job_needs(job)
    if not needs:
        st.info("Rekomendasi belum tersedia untuk kebutuhan pada lowongan ini.")
        return
    try:
        products = recommend_products(needs, ProductRepository(get_path("products_database")))
    except (sqlite3.Error, OSError):
        st.warning("Katalog produk sedang tidak dapat dibaca.")
        return
    if not products:
        st.info("Belum ada produk lokal yang cocok. Kamu tetap bisa mencari produk dari katalog publik.")
    for product in products:
        _show_product(product)

    st.subheader("Pencarian Produk Eksternal")
    st.caption(
        "Pencarian dibuat otomatis dari kebutuhan lowongan. Tautan membuka hasil terbaru "
        "di situs penyedia; harga, stok, dan spesifikasi perlu dikonfirmasi di sumber."
    )
    for need_label, query in product_search_queries(needs):
        with st.container(border=True):
            st.markdown(f"**{need_label}**")
            st.caption(f"Kata kunci: {query}")
            cols = st.columns(3)
            for col, (provider, url) in zip(cols, external_product_searches(query)):
                col.link_button(provider, url, use_container_width=True)
