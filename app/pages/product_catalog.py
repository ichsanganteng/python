"""Halaman Katalog Produk: status katalog offline, cache live, provider online, dan panduan impor dataset."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import init_state, settings  # noqa: E402
from app.components.ui import data_mode_badge, hero, inject_css  # noqa: E402
from src.config import get_path  # noqa: E402
from src.products.categories import category_label  # noqa: E402
from src.products.live.cache import LiveProductCache  # noqa: E402
from src.products.live.service import build_providers  # noqa: E402
from src.products.repository import open_readonly  # noqa: E402
from src.utils.time_utils import format_wib  # noqa: E402

inject_css()
init_state()
hero("Katalog Produk Teknologi", "Data produk dipakai sebagai perangkat pendukung setelah pengguna memilih lowongan.")
data_mode_badge(st.session_state["data_mode"])
st.caption("Mode **offline** membaca katalog SQLite di bawah ini; mode **live** memanggil provider online dan tidak membaca katalog ini.")

# ------------------------------------------------------------------ katalog offline
st.subheader("Katalog offline (SQLite)")
db = get_path("products_database")
if db.is_file():
    try:
        with open_readonly(db) as conn:
            total = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            categorized = conn.execute("SELECT COUNT(*) FROM products WHERE category IS NOT NULL").fetchone()[0]
            last = conn.execute("SELECT MAX(scraped_at) FROM products").fetchone()[0]
            categories = conn.execute(
                "SELECT category, COUNT(*) FROM products WHERE category IS NOT NULL GROUP BY category ORDER BY COUNT(*) DESC"
            ).fetchall()
            sources = conn.execute(
                "SELECT source_id, COUNT(*) FROM products GROUP BY source_id ORDER BY COUNT(*) DESC").fetchall()
            rows = conn.execute(
                """SELECT product_name, brand, category, price, currency, marketplace, scraped_at, product_url
                   FROM products WHERE category IS NOT NULL ORDER BY scraped_at DESC LIMIT 100"""
            ).fetchall()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Produk tersimpan", total)
        c2.metric("Berkategori (dipakai rekomendasi)", categorized)
        c3.metric("Ukuran file", f"{db.stat().st_size / 1_048_576:.1f} MB")
        c4.metric("Data terbaru", format_wib(last) if last else "-")
        st.caption(f"Lokasi: `{db}` · Produk tanpa kategori tetap disimpan sebagai aset dataset, tetapi tidak ikut "
                   "pemeringkatan karena namanya tidak menunjuk jenis perangkat kerja yang dikenali.")
        left, right = st.columns(2)
        with left:
            st.dataframe([{"Kategori": category_label(r[0]), "Kode": r[0], "Jumlah": r[1]} for r in categories],
                         hide_index=True, width="stretch")
        with right:
            st.dataframe([{"Sumber (source_id)": r[0], "Jumlah": r[1]} for r in sources], hide_index=True, width="stretch")
        if rows:
            with st.expander("100 produk berkategori terbaru"):
                st.dataframe([
                    {"Produk": r[0], "Merek": r[1], "Kategori": category_label(r[2]), "Harga": r[3], "Mata uang": r[4],
                     "Sumber": r[5], "Diambil": r[6], "URL": r[7]} for r in rows
                ], hide_index=True, width="stretch")
        else:
            st.info("Belum ada produk berkategori. Impor dataset produk anggota tim (lihat panduan di bawah).")
    except Exception as exc:
        st.error(f"Database katalog tidak dapat dibaca: {exc}")
else:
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
st.caption("Provider hanya dipanggil saat mode live dan pengguna memilih lowongan. Tidak ada bypass CAPTCHA/login/anti-bot; "
           "sumber yang menolak akses dilaporkan sebagai gagal.")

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
