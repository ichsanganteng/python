"""Halaman Katalog Produk: status katalog offline, cache live, provider online, dan panduan impor dataset."""
from __future__ import annotations

import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.product_categories import choose_product_category  # noqa: E402
from app.components.state import get_live_service, init_state  # noqa: E402
from app.components.ui import data_mode_badge, hero, inject_css  # noqa: E402
from src.config import get_path  # noqa: E402
from src.products.categories import load_categories  # noqa: E402
from src.products.keywords import ProductKeyword  # noqa: E402
from src.products.recommendation import NeedMatch  # noqa: E402
from src.products.repository import ProductRepository, open_readonly  # noqa: E402
from src.utils.time_utils import format_wib  # noqa: E402

inject_css()
init_state()
hero("Katalog Produk Teknologi", "Data produk dipakai sebagai perangkat pendukung setelah pengguna memilih lowongan.")
mode = st.session_state["data_mode"]
data_mode_badge(mode)
st.caption("Mode **offline** membaca katalog SQLite di bawah ini; mode **live** memanggil provider online dan tidak membaca katalog ini.")

# ------------------------------------------------------------------ katalog offline
db = get_path("products_database")
repo = ProductRepository(db)
registry = load_categories()
if mode == "offline":
    st.subheader("Katalog offline (SQLite)")
if mode == "offline" and db.is_file():
    try:
        counts = repo.category_counts()
        total = sum(counts.values())
        categorized = total - counts.get(None, 0)
        with closing(open_readonly(db)) as conn:
            last = conn.execute("SELECT MAX(scraped_at) FROM products").fetchone()[0]
            sources = conn.execute(
                "SELECT source_id, COUNT(*) FROM products GROUP BY source_id ORDER BY COUNT(*) DESC").fetchall()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Produk tersimpan", total)
        c2.metric("Produk berkategori", categorized)
        c3.metric("Ukuran file", f"{db.stat().st_size / 1_048_576:.1f} MB")
        c4.metric("Data terbaru", format_wib(last) if last else "-")
        with st.expander("Statistik kategori dan sumber"):
            st.dataframe(repo.category_stats(), hide_index=True, width="stretch")
            st.dataframe([{"Sumber (source_id)": r[0], "Jumlah": r[1]} for r in sources], hide_index=True, width="stretch")
        selected = choose_product_category("offline_catalog")
        query = st.text_input("Cari nama atau merek produk", key="offline_catalog_query")
        rows = repo.search(selected, query)
        if rows:
            st.caption(f"{len(rows)} hasil terbaru · maksimum 100")
            st.dataframe([
                {"Produk": row["product_name"], "Merek": row["brand"], "Kategori": registry.path_label(row["category"]),
                 "Harga": row["price"], "Mata uang": row["currency"], "Marketplace": row["marketplace"],
                 "Diambil": row["scraped_at"], "URL": row["product_url"]} for row in rows
            ], hide_index=True, width="stretch")
        else:
            st.info("Tidak ada produk yang cocok dengan pencarian ini.")
    except Exception as exc:
        st.error(f"Database katalog tidak dapat dibaca: {exc}")
elif mode == "offline":
    st.info("Database produk belum dibuat. Impor dataset produk untuk membuatnya (lihat panduan di bawah).")

with st.expander("Cara menambah dataset produk / lowongan (anggota tim)"):
    st.markdown(
        "1. Salin template `data/import/templates/products_template.csv` (atau `.json`) dan isi dengan data asli.\n"
        "2. Simpan di `data/import/products/` lalu validasi tanpa menulis apa pun:\n"
        "   `python scripts/import_products.py --file data/import/products/namafile.csv --source namasumber --dry-run`\n"
        "3. Jalankan impor (backup otomatis ke `backups/`): hapus `--dry-run`.\n"
        "4. Dataset lowongan: `python scripts/import_jobs.py --file data/import/jobs/namafile.csv --source namasumber --dry-run`.\n"
        "5. Periksa ringkasan: `python scripts/db_report.py`. Panduan lengkap: `docs/DATA_CONTRIBUTION_GUIDE.md`."
    )

st.divider()
# ------------------------------------------------------------------ provider & cache live
st.subheader("Provider produk online (mode live)")
live_service = get_live_service()
st.dataframe(pd.DataFrame(live_service.provider_overview()), hide_index=True, width="stretch")
if mode == "live":
    selected = choose_product_category("live_catalog")
    category = registry.get(selected)
    query = st.text_input("Kata kunci pencarian live", key="live_catalog_query").strip()
    keyword = query or (category.label if category and category.name_terms and not category.legacy else "")
    if st.button("Cari produk live", disabled=not (category and keyword)):
        need = NeedMatch(category.label, selected, (), 1, "", (), keywords_id=(keyword,))
        with st.spinner("Mengambil produk dari provider online…"):
            result = live_service.recommend(
                {}, [need], keywords=[ProductKeyword(selected, keyword, "id", need.need, (), 1, "katalog")],
            )
        st.info(result.message)
        st.text(f"Kata kunci · {keyword}")
        st.text("Provider berhasil mengambil produk · " + (", ".join(result.providers_active) or "Belum ada"))
        found, displayed, elapsed = st.columns(3)
        found.metric("Produk ditemukan", result.products_found)
        displayed.metric("Produk ditampilkan", len(result.recommendations))
        elapsed.metric("Waktu pengambilan", f"{result.elapsed_ms / 1000:.1f} s")
        if result.recommendations:
            st.dataframe([
                {"Produk": item.product["product_name"],
                 "Kategori": registry.path_label(item.product.get("taxonomy_category") or item.product["category"]),
                 "Harga": item.product.get("price"), "Mata uang": item.product.get("currency"),
                 "Penjual": item.product.get("seller_name"), "Marketplace": item.product.get("marketplace"),
                 "URL": item.product.get("product_url")}
                for item in result.recommendations
            ], hide_index=True, width="stretch", column_config={"URL": st.column_config.LinkColumn("URL produk asli")})
        for name, hint in result.providers_unconfigured:
            st.caption(f"{name} · {hint}")
        if result.provider_results:
            with st.expander("Status provider pencarian", expanded=bool(result.failed_sources)):
                st.dataframe(result.provider_rows(), hide_index=True, width="stretch")

cache = live_service.cache
stats = cache.stats()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Entri cache live", stats["entries"])
c2.metric("Masih berlaku", stats["active_entries"])
c3.metric("TTL (menit)", stats["ttl_minutes"])
c4.metric("Ukuran cache", f"{stats['size_bytes'] / 1024:.0f} KB")
st.caption(f"Cache live disimpan di `{cache.path}`.")
if st.button("Kosongkan cache live"):
    removed = cache.clear()
    for key in [k for k in st.session_state if str(k).startswith("product_live_result::")]:
        st.session_state.pop(key, None)
    st.success(f"{removed} entri cache dihapus. Pengambilan berikutnya akan memanggil provider lagi.")

with st.expander("Impor snapshot SQLite Tech Scraper ke katalog offline"):
    st.caption("Jalankan impor untuk snapshot yang sudah tersedia dan siap ditambahkan ke katalog offline.")
    st.code('python -m src.products --tech-scraper --source "path/to/tech_scraper_v4_1.sqlite"')
