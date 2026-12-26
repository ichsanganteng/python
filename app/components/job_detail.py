"""Detail lowongan dan perangkat pendukung bagi lowongan terpilih.

Jalur data rekomendasi produk mengikuti mode yang dipilih di navigasi atas:
- offline : katalog SQLite lokal (data/products.db), tanpa permintaan jaringan;
- live    : katalog SQLite dan hasil provider online dengan status per sumber dan tombol coba ulang.
Tautan pencarian marketplace tetap disediakan sebagai fitur tambahan dan dibedakan dari produk hasil pengambilan.
"""
from __future__ import annotations

import hashlib
import time
from html import escape

import pandas as pd
import streamlit as st

from app.components import state
from app.components.ui import badge, location_text, salary_text
from src.database.roles import RoleAnalysis
from app.components.product_categories import choose_product_category
from src.products.categories import category_label, load_categories
from src.products.normalization import canonical_url, product_image_url, product_listing_url, web_url
from src.products.recommendation import job_skills
from src.products.service import (
    MODE_LIVE, MODE_OFFLINE, ProductCard, ProductRecommendationResult, analyze_job_role, recommend_for_job,
)
from src.utils.time_utils import format_wib


def _job_key(job: dict) -> str:
    raw = str(job.get("job_id") or f"{job.get('job_title')}|{job.get('job_url')}|{job.get('company_name')}")
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _show_product_image(value: str | None) -> None:
    url = product_image_url(value)
    if not url:
        with st.container(border=True, width=160):
            st.caption("Gambar tidak tersedia")
        return

    # URL is an escaped HTML attribute. The script is static and the browser fetches the image.
    markup = f"""
    <style>
      body {{ margin: 0; font: 14px system-ui; }}
      figure {{ box-sizing: border-box; margin: 0; height: 106px; display: grid;
        place-items: center; border-radius: 8px; overflow: hidden;
        background: #f1f5f9; color: #334155; text-align: center; }}
      img {{ width: 100%; height: 106px; object-fit: contain; }}
    </style>
    <figure>
      <figcaption role="status">Memuat gambar…</figcaption>
      <img hidden data-src="{escape(url, quote=True)}" alt="Foto produk" referrerpolicy="no-referrer">
    </figure>
    <script>
      const image = document.querySelector('img');
      const caption = document.querySelector('figcaption');
      const showFallback = () => {{
        clearTimeout(timer);
        image.removeAttribute('src');
        caption.textContent = 'Gambar tidak tersedia';
      }};
      const timer = setTimeout(showFallback, 5000);
      image.addEventListener('error', showFallback, {{once: true}});
      image.addEventListener('load', () => {{
        if (!image.hasAttribute('src')) return;
        clearTimeout(timer);
        caption.hidden = true;
        image.hidden = false;
      }}, {{once: true}});
      image.src = image.dataset.src;
    </script>
    """
    st.iframe(markup, width=160, height=108, tab_index=-1, alt="Gambar produk")


def _show_product(card: ProductCard) -> None:
    with st.container(border=True):
        match = f"{card.match_level} Match" if card.match_level in {"Minimum", "Standard"} else card.match_level
        st.markdown(f"**{match}**")
        st.text(card.name)
        _show_product_image(card.image_url)
        st.text(f'{card.brand or "Merek tidak tersedia"} · {card.price_text}')
        st.text(f"Marketplace · {card.marketplace or 'Tidak tersedia'}")
        st.text(f"Penjual · {card.seller_name or 'Tidak tersedia'}")
        source = f"Sumber · {card.source_name or 'Tidak tersedia'}"
        if card.fetched_at:
            source += f" · Diambil {card.fetched_at}"
        st.caption(source)
        st.text(f"{card.category_label} · {card.need}")
        if url := product_listing_url(card.product_url):
            st.link_button("Buka listing asli", url, type="primary")
            st.caption(url)
        else:
            st.caption("Tautan listing asli tidak tersedia.")
        if card.hardware_status:
            st.text(card.hardware_status)
            for detail in card.hardware_evidence:
                st.text(f"• {detail}")
        extra = ""
        if card.mode == MODE_LIVE and card.score is not None:
            extra += f" Skor relevansi {card.score:.0f}/100."
        if card.availability == "in_stock":
            extra += " Stok tersedia menurut sumber."
        elif card.availability == "out_of_stock":
            extra += " Stok kosong menurut sumber."
        st.caption(f"{card.reason} Sinyal lowongan · {', '.join(card.evidence) or '-'}.{extra}")
        if card.specifications:
            with st.expander("Spesifikasi produk"):
                st.text("\n".join(card.specifications))
            if card.specification_evidence:
                st.caption(f'Bukti spesifikasi · {", ".join(card.specification_evidence)}.')
        else:
            st.caption("Spesifikasi listing tidak tersedia.")
        if card.description:
            with st.expander("Deskripsi produk"):
                st.text(card.description)


def _show_products_by_match(cards: list[ProductCard]) -> None:
    groups = (
        ("Minimum", "Minimum", "Memenuhi persyaratan Minimum. Sebagian persyaratan Standard belum terpenuhi atau belum terverifikasi."),
        ("Standard", "Standard", "Memenuhi persyaratan Standard berdasarkan spesifikasi listing yang dapat diperiksa."),
        ("Partial Match", "Alternatif dan Partial Match", "Perangkat pendukung yang relevan atau listing dengan spesifikasi yang masih perlu dikonfirmasi."),
    )
    for level, title, description in groups:
        products = [card for card in cards if card.match_level == level]
        if not products:
            continue
        st.markdown(f"#### {title} · {len(products)}")
        st.caption(description)
        for card in products:
            _show_product(card)


def _filter_cards(cards: list[ProductCard], key: str) -> list[ProductCard]:
    codes = {code for card in cards for code in (card.category, card.taxonomy_category) if code}
    selected = choose_product_category(key, codes) if codes else None
    if not selected:
        return cards
    matches = load_categories().descendants(selected)
    return [card for card in cards if card.category in matches or card.taxonomy_category in matches]


def _show_role_analysis(analysis: RoleAnalysis) -> None:
    st.subheader("Kebutuhan teknologi berdasarkan jabatan")
    if not analysis.role:
        messages = {
            "ambiguous": "Judul cocok dengan beberapa jabatan. Administrator dapat menetapkan pemetaan manual di Admin Data.",
            "inactive": "Jabatan yang dipetakan sedang nonaktif. Administrator dapat memperbarui pemetaan di Admin Data.",
            "unknown": "Jabatan belum dikenali. Administrator dapat menambahkan pemetaan judul di Admin Data.",
            "unavailable": "Master jabatan SQLite sedang tidak dapat dibaca.",
        }
        st.info(messages.get(analysis.status, messages["unknown"]))
        return
    st.text(f"{analysis.role['name']} · {analysis.role['category_name']}")
    st.caption(f"Bukti pemetaan — {analysis.evidence}")
    st.text(analysis.role["description"])
    st.text(f"Skill profil — {', '.join(analysis.skills) or 'Belum diisi'}")
    st.text(f"Software profil — {', '.join(analysis.software) or 'Belum diisi'}")
    if analysis.observed_skills or analysis.observed_software or analysis.responsibilities:
        with st.expander("Bukti dari lowongan"):
            if analysis.observed_skills:
                st.text(f"Skill terdeteksi — {', '.join(analysis.observed_skills)}")
            if analysis.observed_software:
                st.text(f"Software terdeteksi — {', '.join(analysis.observed_software)}")
            if analysis.responsibilities:
                st.text("\n".join(analysis.responsibilities))
    if analysis.has_tiers:
        computers = {"either": "Laptop atau komputer desktop", "laptop": "Laptop", "desktop": "Komputer desktop"}
        for col, tier in zip(st.columns(2), analysis.requirements):
            with col.container(border=True):
                st.markdown(f"**{tier['tier']}**")
                st.text(computers[tier["computer"]])
                st.text(f"CPU {tier['cpu_reference']} · Target Cinebench R23 multi {tier['cpu_r23_multi']:,}")
                st.text(f"RAM {tier['ram_gb']} GB · SSD {tier['ssd_gb']} GB")
                st.text(f"GPU dedicated {tier['gpu_vram_gb']} GB VRAM" if tier["gpu_vram_gb"] else "GPU dedicated opsional")
                st.text(tier["display"])
                st.text(tier["connectivity"])
                st.caption(tier["reason"])
    else:
        st.info("Profil ini membutuhkan spesifikasi MINIMUM dan STANDARD dari administrator.")
    if analysis.devices:
        with st.expander("Perangkat pendukung", expanded=True):
            for device in analysis.devices:
                st.text(f"{category_label(device['category'])} · {device['keyword']}")
                st.caption(device["reason"])


def _show_live_status(result: ProductRecommendationResult, *, displayed: int, retry_key: str) -> bool:
    """Status pengambilan data live. Mengembalikan True bila pengguna menekan tombol coba ulang."""
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Status pengambilan", {"success": "Berhasil", "partial": "Sebagian", "empty": "Tidak ada hasil",
                                     "failed": "Gagal", "no_provider": "Tanpa provider", "no_needs": "Tidak ada kebutuhan",
                                     "disabled": "Nonaktif"}.get(result.status, result.status))
    m2.metric("Produk ditemukan", result.products_found)
    m3.metric("Produk ditampilkan", displayed)
    m4.metric("Waktu pengambilan", f"{result.elapsed_ms / 1000:.1f} s")
    st.text("Provider berhasil mengambil produk · " + (", ".join(result.providers_active) or "Belum ada"))
    st.caption(f"Diambil {format_wib(result.fetched_at) if result.fetched_at else '-'} WIB · "
               f"{result.from_cache_count} respons dari cache · {result.duplicates} duplikat dibuang · "
               f"{len(result.rejected)} produk ditolak validasi relevansi.")
    if result.keywords:
        st.caption("Kata kunci produk (dibuat dari analisis lowongan): " +
                   "; ".join(f"{k.keyword} [{k.category}]" for k in result.keywords))
    if result.provider_rows:
        st.dataframe(pd.DataFrame(result.provider_rows), width="stretch", hide_index=True)
    if result.failed_sources:
        st.error("Sumber yang mengalami kegagalan: " + ", ".join(result.failed_sources) + ".")
    if result.unconfigured_providers:
        with st.expander("Provider yang belum dikonfigurasi"):
            for name, hint in result.unconfigured_providers:
                st.caption(f"**{name}** — {hint}")
    return st.button("🔄 Coba ulang / ambil data terbaru", key=retry_key, help="Mengabaikan cache dan memanggil provider lagi.")


def show_product_recommendations(job: dict, data_mode: str | None = None) -> ProductRecommendationResult:
    mode = data_mode or st.session_state.get("data_mode", MODE_OFFLINE)
    mode = MODE_LIVE if mode == MODE_LIVE else MODE_OFFLINE
    analysis = analyze_job_role(job)
    _show_role_analysis(analysis)
    st.subheader("Rekomendasi Produk Teknologi Pendukung Pekerjaan")
    local_urls = set()
    if mode == MODE_OFFLINE:
        st.markdown(badge("MODE OFFLINE · Dataset lokal aktif (data/products.db)", "offline"), unsafe_allow_html=True)
        result = recommend_for_job(job, MODE_OFFLINE, analysis=analysis)
    else:
        st.subheader("Katalog Lokal (SQLite)")
        local_result = recommend_for_job(job, MODE_OFFLINE, analysis=analysis)
        local_cards = _filter_cards(local_result.cards, f"job_products_local_{_job_key(job)}")
        local_urls = {canonical_url(card.product_url) for card in local_cards if card.product_url}
        if local_cards:
            st.metric("Produk katalog lokal", len(local_cards))
            _show_products_by_match(local_cards)
        elif local_result.status in {"catalog_unreadable", "catalog_missing"}:
            st.warning(local_result.message)
        else:
            st.info(local_result.message if not local_result.cards else "Kategori ini tidak memiliki produk lokal yang cocok.")

        st.divider()
        st.subheader("Hasil provider online")
        st.markdown(badge("MODE LIVE · Pencarian produk online", "live"), unsafe_allow_html=True)
        key = f"product_live_result::{_job_key(job)}"
        live_service = state.get_live_service()
        version = repr((analysis, job)), load_categories()
        refresh = bool(st.session_state.pop(f"{key}::refresh", False))
        cached = st.session_state.get(key)
        result = cached[1] if (not refresh and cached and len(cached) == 3 and cached[0] == version
                               and cached[2] > time.monotonic()) else None
        if result is None:
            with st.status("Mengambil produk dari sumber online…", expanded=False) as status:
                def on_progress(message: str, fraction: float) -> None:
                    status.update(label=f"Mengambil produk dari sumber online… {message} ({fraction:.0%})")

                result = recommend_for_job(job, MODE_LIVE, refresh=refresh, live_service=live_service,
                                           progress=on_progress, analysis=analysis)
                status.update(label=f"Pengambilan data live selesai: {result.message}",
                              state="complete" if result.ok else "error")
            ttl = max(1, int(live_service.cfg.get("cache_ttl_minutes", 360))) * 60
            if result.failed_sources or result.status == "no_provider":
                ttl = min(ttl, 30)
            st.session_state[key] = (version, result, time.monotonic() + ttl)
        live_status = st.container()

    if result.status in {"no_needs", "empty", "catalog_unreadable", "catalog_missing", "disabled"}:
        (st.warning if result.status == "catalog_unreadable" else st.info)(result.message)
    elif result.status == "no_provider":
        st.error(result.message + " Isi konfigurasi provider di .env dan settings.yaml, lalu coba ulang.")
    elif result.status == "failed":
        st.error(result.message + " Tekan tombol coba ulang untuk mengambil ulang hasil online.")
    elif result.status == "partial":
        st.warning(result.message)

    distinct = [card for card in result.cards if not card.product_url or canonical_url(card.product_url) not in local_urls]
    cards = _filter_cards(distinct, f"job_products_{mode}_{_job_key(job)}")
    if mode == MODE_LIVE:
        with live_status:
            if _show_live_status(result, displayed=len(cards), retry_key=f"{key}::retry"):
                st.session_state[f"{key}::refresh"] = True
                st.session_state.pop(key, None)
                st.rerun()
        if overlap := len(result.cards) - len(distinct):
            st.caption(f"{overlap} listing online juga tersedia pada hasil Katalog Lokal (SQLite).")
    if cards:
        _show_products_by_match(cards)
    elif mode == MODE_LIVE and not result.cards:
        st.info("Pencarian live belum menghasilkan listing produk yang cocok. Lihat status provider di atas.")
    if result.rejected:
        with st.expander(f"Produk yang tidak lolos ({len(result.rejected)})"):
            st.dataframe(pd.DataFrame(result.rejected, columns=["Produk", "Alasan"]), width="stretch", hide_index=True)

    if result.search_links:
        st.subheader("Tautan pencarian manual (bukan hasil pengambilan data)")
        with st.expander("Buka pencarian di marketplace"):
            for need_label, query, links in result.search_links:
                st.markdown(f"**{need_label}**")
                st.caption(f"Kata kunci · {query}")
                cols = st.columns(len(links))
                for col, (provider, url) in zip(cols, links):
                    col.link_button(provider, url, use_container_width=True)
    return result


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

    show_product_recommendations(job)
