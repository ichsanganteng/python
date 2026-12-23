"""Detail lowongan dan perangkat pendukung bagi lowongan terpilih.

Jalur data rekomendasi produk mengikuti mode di sidebar:
- offline : katalog SQLite lokal (data/products.db), tanpa permintaan jaringan;
- live    : provider online (src/products/live) dengan status per sumber, cache ber-TTL, dan tombol coba ulang.
Tautan pencarian marketplace tetap disediakan sebagai fitur tambahan dan dibedakan dari produk hasil pengambilan.
"""
from __future__ import annotations

import hashlib
import time

import pandas as pd
import streamlit as st

from app.components import state
from app.components.ui import badge, location_text, salary_text
from src.database.roles import RoleAnalysis
from app.components.product_categories import choose_product_category
from src.products.categories import category_label, load_categories
from src.products.normalization import web_url
from src.products.recommendation import job_skills
from src.products.service import (
    MODE_LIVE, MODE_OFFLINE, ProductCard, ProductRecommendationResult, analyze_job_role, recommend_for_job,
)
from src.utils.time_utils import format_wib


def _job_key(job: dict) -> str:
    raw = str(job.get("job_id") or f"{job.get('job_title')}|{job.get('job_url')}|{job.get('company_name')}")
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _show_product(card: ProductCard) -> None:
    with st.container(border=True):
        st.text(card.name)
        if card.mode == MODE_LIVE and (image := web_url(card.image_url)):
            st.image(image, width=160)
        st.text(f'{card.brand or "Merek tidak tersedia"} · {card.price_text}')
        source = f"Sumber: {card.source_name or card.marketplace or 'tidak diketahui'}"
        if card.mode == MODE_LIVE:
            source += f" · Marketplace: {card.marketplace or '-'} · Penjual: {card.seller_name or '-'}"
        elif card.marketplace and card.marketplace != card.source_name:
            source += f" · Penjual: {card.marketplace}"
        if card.fetched_at:
            source += f" · Diambil {card.fetched_at}"
        st.text(source)
        st.text(f"{card.category_label} · {card.need}")
        if card.hardware_status:
            st.text(card.hardware_status)
            st.caption(" · ".join(card.hardware_evidence))
        extra = ""
        if card.mode == MODE_LIVE and card.score is not None:
            extra += f" Skor relevansi {card.score:.0f}/100."
        if card.availability == "in_stock":
            extra += " Stok tersedia menurut sumber."
        elif card.availability == "out_of_stock":
            extra += " Stok kosong menurut sumber."
        st.caption(f"{card.reason} Sinyal lowongan: {', '.join(card.evidence) or '-'}.{extra}")
        if card.specifications:
            with st.expander("Spesifikasi produk"):
                st.text("\n".join(card.specifications))
            if card.specification_evidence:
                st.caption(f'Bukti spesifikasi: {", ".join(card.specification_evidence)}.')
            elif card.mode == MODE_OFFLINE:
                st.caption("Spesifikasi yang mendukung kebutuhan ini belum tercantum.")
        else:
            st.caption("Spesifikasi belum tersedia. Kecocokan berdasarkan kategori perangkat.")
        if card.description:
            with st.expander("Deskripsi produk"):
                st.text(card.description)
        if url := web_url(card.product_url):
            st.link_button("Lihat produk di sumber asli", url)
        else:
            st.caption("Tautan produk belum tersedia.")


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
    if result.rejected:
        with st.expander(f"Produk ditolak validasi ({len(result.rejected)})"):
            st.dataframe(pd.DataFrame(result.rejected, columns=["Produk", "Alasan"]), width="stretch", hide_index=True)
    return st.button("🔄 Coba ulang / ambil data terbaru", key=retry_key, help="Mengabaikan cache dan memanggil provider lagi.")


def show_product_recommendations(job: dict, data_mode: str | None = None) -> ProductRecommendationResult:
    mode = data_mode or st.session_state.get("data_mode", MODE_OFFLINE)
    mode = MODE_LIVE if mode == MODE_LIVE else MODE_OFFLINE
    analysis = analyze_job_role(job)
    _show_role_analysis(analysis)
    st.subheader("Rekomendasi Produk Teknologi Pendukung Pekerjaan")
    if mode == MODE_OFFLINE:
        st.markdown(badge("MODE OFFLINE · Dataset lokal aktif (data/products.db)", "offline"), unsafe_allow_html=True)
        result = recommend_for_job(job, MODE_OFFLINE, analysis=analysis)
    else:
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
            st.session_state[key] = (version, result, time.monotonic() + ttl)
        live_status = st.container()

    if result.status in {"no_needs", "empty", "catalog_unreadable", "disabled"}:
        (st.warning if result.status == "catalog_unreadable" else st.info)(result.message)
    elif result.status == "no_provider":
        st.error(result.message + " Isi API key di .env atau aktifkan provider di settings.yaml, lalu coba ulang. "
                 "Kamu juga dapat kembali ke mode offline di sidebar.")
    elif result.status == "failed":
        st.error(result.message + " Tekan tombol coba ulang, atau pilih mode offline di sidebar.")
    elif result.status == "partial":
        st.warning(result.message)

    codes = {code for card in result.cards for code in (card.category, card.taxonomy_category) if code}
    selected = choose_product_category(f"job_products_{mode}_{_job_key(job)}", codes) if codes else None
    matches = load_categories().descendants(selected) if selected else set()
    cards = [card for card in result.cards if not selected or card.category in matches or card.taxonomy_category in matches]
    if mode == MODE_LIVE:
        with live_status:
            if _show_live_status(result, displayed=len(cards), retry_key=f"{key}::retry"):
                st.session_state[f"{key}::refresh"] = True
                st.session_state.pop(key, None)
                st.rerun()
    for card in cards:
        _show_product(card)

    if result.search_links:
        st.subheader("Tautan pencarian manual (bukan hasil pengambilan data)")
        st.caption("Tautan dibuat otomatis dari kebutuhan lowongan dan membuka hasil terbaru di situs penyedia. "
                   "Ini bukan produk yang berhasil diambil sistem; harga, stok, dan spesifikasi dikonfirmasi di sumber.")
        for need_label, query, links in result.search_links:
            with st.container(border=True):
                st.markdown(f"**{need_label}**")
                st.caption(f"Kata kunci: {query}")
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
