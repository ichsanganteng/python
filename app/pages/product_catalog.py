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
from app.components.state import get_live_service, init_state, settings  # noqa: E402
from app.components.ui import data_mode_badge, hero, inject_css  # noqa: E402
from src.config import get_path  # noqa: E402
from src.products.categories import load_categories  # noqa: E402
from src.products.live.cache import LiveProductCache  # noqa: E402
from src.products.live.service import build_providers  # noqa: E402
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
cfg = settings().get("products", {}).get("live", {})
rows = []
for provider in build_providers(settings()):
    if not provider.enabled:
        status = "nonaktif (settings.yaml)"
    elif provider.is_configured():
        status = "aktif"
    else:
        status = "belum dikonfigurasi"
    rows.append({"Provider": provider.name, "Kode": provider.code, "Status": status,
                 "Dasar akses": provider.access_note, "Cara aktivasi": provider.configuration_hint})
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
if mode == "live":
    selected = choose_product_category("live_catalog")
    category = registry.get(selected)
    query = st.text_input("Kata kunci pencarian live", key="live_catalog_query").strip()
    keyword = query or (category.label if category and category.name_terms and not category.legacy else "")
    if st.button("Cari produk live", disabled=not (category and keyword)):
        need = NeedMatch(category.label, selected, (), 1, "", (), keywords_id=(keyword,))
        with st.spinner("Mengambil produk dari provider online…"):
            result = get_live_service().recommend({}, [need])
        st.info(result.message)
        if result.recommendations:
            st.dataframe([
                {"Produk": item.product["product_name"],
                 "Kategori": registry.path_label(item.product.get("taxonomy_category") or item.product["category"]),
                 "Harga": item.product.get("price"), "Mata uang": item.product.get("currency"),
                 "Marketplace": item.product.get("marketplace"), "URL": item.product.get("product_url")}
                for item in result.recommendations
            ], hide_index=True, width="stretch")
        if result.provider_results:
            with st.expander("Status provider pencarian"):
                st.dataframe(result.provider_rows(), hide_index=True, width="stretch")

cache_path = get_path("live_cache_dir") / "live_products_cache.db"
cache = LiveProductCache(cache_path, ttl_minutes=int(cfg.get("cache_ttl_minutes", 360)),
                         max_entries=int(cfg.get("cache_max_entries", 400)))
stats = cache.stats()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Entri cache live", stats["entries"])
c2.metric("Masih berlaku", stats["active_entries"])
c3.metric("TTL (menit)", stats["ttl_minutes"])
c4.metric("Ukuran cache", f"{stats['size_bytes'] / 1024:.0f} KB")
st.caption(f"Cache terpisah dari katalog offline: `{cache_path}`. Hasil live tidak ditulis ke data/products.db.")
if st.button("Kosongkan cache live"):
    removed = cache.clear()
    for key in [k for k in st.session_state if str(k).startswith("product_live_result::")]:
        st.session_state.pop(key, None)
    st.success(f"{removed} entri cache dihapus. Pengambilan berikutnya akan memanggil provider lagi.")

st.divider()
# ------------------------------------------------------------------ Tech Scraper (opsional)
with st.expander("Opsional: perbarui katalog offline lewat Tech Scraper eksternal", expanded=False):
    from src.products.live_scraper import run_live_product_scrape

    st.caption("Membutuhkan folder Tech Scraper di luar proyek (`TECH_SCRAPER_ROOT`) beserta browser/driver. "
               "Tanpa itu tombol di bawah melaporkan status *not_configured* dan tidak mengubah apa pun.")
    target = st.number_input("Target maksimum kandidat", min_value=1, max_value=200, value=60)
    pages = st.number_input("Maksimum halaman per sumber", min_value=1, max_value=3, value=2)
    if st.button("Mulai Tech Scraper", type="secondary"):
        with st.status("Menjalankan scraper produk…", expanded=True) as status:
            result = run_live_product_scrape(target=int(target), max_pages=int(pages))
            if result.status == "success":
                status.update(label=result.message, state="complete")
                st.success(f"Produk baru: {result.imported} · diperbarui: {result.updated} · ditolak: {result.rejected}")
            else:
                status.update(label=result.message, state="error")
                st.error(result.message)
            if result.output:
                st.code(result.output[-6000:])
