"""Pencarian lowongan dan katalog produk dari audio atau teks."""
from __future__ import annotations

import hashlib
import sqlite3
import sys
from inspect import signature
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.job_detail import show_job_detail  # noqa: E402
from app.components.product_catalog import show_catalog_listings  # noqa: E402
from app.components.state import get_recognizer, get_repo, init_state, settings  # noqa: E402
from app.components.ui import data_mode_badge, hero, inject_css, location_text, salary_text, stage_table  # noqa: E402
from src.config import get_path, load_weights  # noqa: E402
from src.nlp.processor import process_command  # noqa: E402
from src.pipeline.orchestrator import ADAPTERS, VoiceJobPipeline  # noqa: E402
from src.products.categories import words  # noqa: E402
from src.products.repository import ProductRepository  # noqa: E402

inject_css()
init_state()
cfg = settings()
hero("Pencarian Suara", "Cari lowongan atau produk dari katalog melalui rekaman suara, unggahan audio, atau teks.")
search_target = st.radio("Apa yang ingin dicari?", ("Lowongan", "Produk"), horizontal=True, key="voice_search_target")

# ------------------------------------------------------------------ pengaturan
with st.expander("Pengaturan pemrosesan", expanded=False):
    col1, col2, col3 = st.columns(3)
    with col1:
        st.session_state["model_size"] = st.selectbox(
            "Model Speech Recognition (Faster-Whisper)", cfg["speech"]["available_models"],
            index=cfg["speech"]["available_models"].index(st.session_state["model_size"]),
            help="Model kecil lebih cepat di CPU; model besar lebih akurat tetapi lambat.")
    with col2:
        st.session_state["sources"] = st.multiselect("Sumber live scraping", sorted(ADAPTERS),
                                                     default=st.session_state["sources"])
        st.session_state["max_pages"] = st.number_input("Maks. halaman per sumber", 1, 5, int(st.session_state["max_pages"]))
    with col3:
        st.markdown("**Batasan wajib (filter, bukan sekadar preferensi)**")
        hf = st.session_state["hard_filters"]
        hf["location"] = st.checkbox("Lokasi wajib sesuai", hf["location"])
        hf["salary"] = st.checkbox("Gaji minimum wajib terpenuhi", hf["salary"])
        hf["job_type"] = st.checkbox("Jenis pekerjaan wajib sesuai", hf["job_type"])
        hf["work_mode"] = st.checkbox("Mode kerja wajib sesuai", hf["work_mode"])
        st.session_state["exclude_expired"] = st.checkbox("Sembunyikan lowongan kedaluwarsa/lama",
                                                          st.session_state["exclude_expired"])

data_mode_badge(st.session_state["data_mode"], get_repo().dashboard_stats().get("last_scraped_at"))

# ------------------------------------------------------------------ input
tab_mic, tab_upload, tab_text = st.tabs(["🎙️ Rekam suara", "📁 Unggah audio", "⌨️ Input teks"],
                                      key="voice_input_tab", on_change="rerun")

with tab_mic:
    st.caption("Klik ikon mikrofon, ucapkan perintah, lalu klik berhenti. Jika browser menolak akses mikrofon, "
               "gunakan tab Unggah audio atau Input teks.")
    rec = st.audio_input("Rekam perintah suara", key="mic_input")
    if rec is not None and tab_mic.open:
        st.audio(rec)
with tab_upload:
    up = st.file_uploader("Pilih file audio", type=[e.strip(".") for e in cfg["speech"]["allowed_extensions"]],
                          help=f"Maks. {cfg['speech']['max_file_size_mb']} MB, durasi maks. {cfg['speech']['max_duration_sec']} detik.",
                          key="voice_file_upload")
    if up is not None and tab_upload.open:
        st.audio(up)
with tab_text:
    st.session_state["text_input"] = st.text_area(
        "Ketik perintah pencarian", st.session_state["text_input"], key="voice_command_text",
        placeholder="Cari laptop Lenovo" if search_target == "Produk" else "Cari lowongan Data Analyst di Jakarta", height=90)

audio_file = rec if tab_mic.open else up if tab_upload.open else None
input_mode = "voice" if tab_mic.open else "upload" if tab_upload.open else "text"
file_name = ("rekaman_mikrofon.wav" if input_mode == "voice" else audio_file.name) if audio_file is not None else None
audio_bytes = audio_file.getvalue() if audio_file is not None else None
typed_text = st.session_state["text_input"].strip() if tab_text.open else ""
audio_signature = (input_mode, file_name, hashlib.sha256(audio_bytes).hexdigest()) if audio_bytes else None

if not tab_text.open:
    st.session_state["consent"] = st.checkbox(
        "Saya setuju audio diproses untuk transkripsi di server aplikasi. Audio tidak disimpan permanen.",
        value=st.session_state["consent"], key="voice_audio_consent")

col_a, col_b = st.columns([1, 1])
with col_a:
    do_preview = st.button("Pratinjau teks" if tab_text.open else "Transkripsi dulu", width="stretch",
                           disabled=not (audio_bytes or typed_text), key="voice_preview")
with col_b:
    do_search = st.button(f"Cari {search_target.lower()}", type="primary", width="stretch", key="voice_submit",
                          icon=":material/search:", disabled=not tab_text.open and not audio_bytes)

if do_search and not (audio_bytes or typed_text):
    st.info("Masukkan perintah teks atau tambahkan audio di tab yang aktif.")

tr = st.session_state["transcription"] if audio_signature and audio_signature == st.session_state.get("processed_audio") else None
if audio_bytes and (do_preview or do_search):
    if not st.session_state["consent"]:
        st.error("Centang persetujuan pemrosesan audio terlebih dahulu.")
        tr = None
    elif do_preview or tr is None or tr.status != "success":
        with st.spinner("Mentranskripsi audio…"):
            try:
                tr = get_recognizer(st.session_state["model_size"]).transcribe_bytes(audio_bytes, file_name)
            except Exception:
                tr = None
                st.error("Model transkripsi belum bisa dimuat. Coba lagi atau gunakan tab Input teks.")
        st.session_state["transcription"] = tr
        st.session_state["processed_audio"] = audio_signature
        if tr is not None:
            if tr.status == "success":
                st.session_state["voice_correction"] = tr.text
            else:
                st.error(tr.error_message or "Audio belum menghasilkan teks yang bisa dicari.")
                get_repo().insert_transcription(input_type=input_mode, file_name=file_name, duration_sec=tr.duration_sec,
                                                model_name=tr.model_name, language=tr.language, transcript=None,
                                                processing_time_ms=tr.processing_time_ms, status=tr.status,
                                                error_message=tr.error_message)

current_text = typed_text
if tr is not None and tr.status == "success" and st.session_state["consent"]:
    st.subheader("Hasil transkripsi")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Durasi audio", f"{tr.duration_sec:.1f} s")
    m2.metric("Waktu proses", f"{tr.processing_time_ms / 1000:.1f} s")
    m3.metric("Bahasa terdeteksi", f"{tr.language} ({tr.language_probability:.0%})" if tr.language else "-")
    m4.metric("Model", tr.model_name)
    st.session_state.setdefault("voice_correction", tr.text)
    st.session_state["corrected_text"] = st.text_area("Koreksi transkripsi bila diperlukan", key="voice_correction", height=80)
    current_text = st.session_state["corrected_text"].strip()
    if tr.avg_confidence is not None:
        st.caption(f"Indikator keyakinan model: {tr.avg_confidence:.2f} (rata-rata exp(avg_logprob) segmen Whisper). "
                   "Ini **bukan** probabilitas akurasi transkripsi; akurasi hanya diukur lewat WER pada dataset referensi.")
        if tr.avg_confidence < 0.5:
            st.warning("Indikator keyakinan model rendah (kemungkinan suara kurang jelas atau bising). "
                       "Periksa dan koreksi teks di atas sebelum mencari.")
    with st.expander("Segmen transkripsi"):
        st.dataframe(pd.DataFrame(tr.segments), width="stretch", hide_index=True)

if current_text and search_target == "Lowongan" and (do_preview or do_search):
    nlp = process_command(current_text)
    params = nlp.to_parameters()
    with st.expander("Hasil ekstraksi NLP", expanded=do_preview):
        st.json(params)
        st.caption(f"Teks ternormalisasi: {nlp.normalized_text} · waktu NLP {nlp.processing_time_ms} ms")
    if nlp.intent != "search_job":
        st.warning("Perintah belum dikenali sebagai pencarian lowongan. Sebutkan posisi atau kata kunci pekerjaan.")

# ------------------------------------------------------------------ langkah 2
if do_search and search_target == "Produk":
    st.session_state.pop("voice_product_query", None)
    if current_text:
        request_words = {"cari", "carikan", "tolong", "saya", "mau", "ingin", "temukan", "produk", "barang", "yang"}
        keywords = [term for term in words(current_text).split() if term not in request_words]
        if keywords:
            st.session_state["voice_product_query"] = " ".join(keywords[:12])
        else:
            st.info("Sebutkan nama, merek, atau jenis produk. Contoh: laptop Lenovo.")

if search_target == "Produk" and (query := st.session_state.get("voice_product_query")):
    st.subheader("Hasil produk dari katalog SQLite")
    st.caption(f"Kata kunci: {query} · maksimal 30 produk")
    catalog = ProductRepository(get_path("products_database"))
    if not catalog.path.is_file():
        st.info("Katalog produk belum tersedia di instalasi ini. Impor file melalui Admin Data → Import Produk.")
    else:
        try:
            # Streamlit can rerun the page while a running process still holds an older repository module.
            search = catalog.search
            options = {"match_all_words": True} if "match_all_words" in signature(search).parameters else {}
            products = search(query=query, limit=30, **options)
        except (sqlite3.Error, OSError):
            st.error("Katalog produk tidak dapat dibaca.")
        else:
            if products:
                show_catalog_listings(products, listing_key=f"voice_product_listing_{query}")
            else:
                st.info("Tidak ada produk yang cocok. Coba nama atau merek yang lebih singkat.")

if do_search and search_target == "Lowongan":
    st.session_state["pipeline_result"] = None
    if current_text:
        progress = st.progress(0.0, text="Memulai pipeline…")
        status_box = st.empty()
        log_lines: list[str] = []

        def on_progress(msg: str, frac: float) -> None:
            progress.progress(frac, text=msg)
            log_lines.append(msg)
            status_box.caption(" → ".join(log_lines[-4:]))

        pipeline = VoiceJobPipeline(repository=get_repo())
        tr_state = tr if tr is not None and tr.status == "success" else None
        # Audio sudah ditranskripsi pada langkah 1: simpan transkripsinya DULU agar riwayat pencarian
        # (search_history.transcription_id) dan hasil NLP tertaut ke baris speech_transcriptions.
        tid = None
        if tr_state is not None:
            tid = get_repo().insert_transcription(
                input_type=input_mode, file_name=file_name, duration_sec=tr_state.duration_sec,
                model_name=tr_state.model_name, language=tr_state.language, transcript=tr_state.text,
                corrected_transcript=current_text if current_text != tr_state.text else None,
                processing_time_ms=tr_state.processing_time_ms, status=tr_state.status)
        result = pipeline.run(
            text=current_text, input_mode=input_mode, data_mode=st.session_state["data_mode"],
            sources=st.session_state["sources"], max_pages=int(st.session_state["max_pages"]),
            hard_filters=st.session_state["hard_filters"], exclude_expired=st.session_state["exclude_expired"],
            progress=on_progress, transcription_id=tid,
            transcription=tr_state,
        )
        st.session_state["pipeline_result"] = result
        progress.progress(1.0, text="Selesai")

result = st.session_state.get("pipeline_result") if search_target == "Lowongan" else None
if result is not None:
    ranked = result.ranking.ranked if result.ranking else []
    if ranked:
        st.subheader("Hasil lowongan dan rekomendasi perangkat")
        jobs = {item.scored.job["job_id"]: item.scored.job for item in ranked[:15]}
        st.dataframe([{"Posisi": job["job_title"], "Perusahaan": job.get("company_name"),
                       "Lokasi": location_text(job), "Gaji": salary_text(job)} for job in jobs.values()],
                     hide_index=True, width="stretch")
        selected = st.selectbox("Pilih lowongan untuk membuka detail dan produk", list(jobs),
                                index=0 if st.session_state["data_mode"] == "offline" else None,
                                format_func=lambda job_id: f'{jobs[job_id]["job_title"]} · {jobs[job_id].get("company_name") or "—"}',
                                key=f"voice_job_{result.search_id}")
        if selected:
            show_job_detail(jobs[selected])
        if st.session_state.get("workspace_navigation"):
            st.page_link(Path(__file__).with_name("recommendations.py"), label="Lihat semua rekomendasi lowongan",
                         icon=":material/arrow_forward:")
    st.subheader("Status pencarian dan scraping")
    if result.status == "success":
        lowest_label = min(load_weights()["categories"], key=lambda c: c["min"])["label"]
        n = sum(1 for r in ranked if r.category_label != lowest_label)
        st.success(f"Pipeline selesai dalam {result.total_time_ms / 1000:.1f} s · {result.total_candidates} kandidat "
                   f"dinilai · {len(ranked)} lolos filter · {n} lowongan cukup relevan atau lebih.")
        if n == 0:
            st.warning("Tidak ada lowongan yang cukup relevan dengan perintah ini pada data yang tersedia. Daftar di "
                       "halaman Rekomendasi hanya yang paling mendekati; coba mode live atau ubah posisi/lokasi.")
        if result.data_mode == "live":
            if result.live_fallback:
                st.warning(f"Live scraping tidak menghasilkan lowongan baru ({result.live_fetched_count} diambil). "
                           "Kandidat yang diperingkat berasal dari dataset yang sudah tersimpan, bukan hasil live. "
                           "Periksa status sumber di bawah, coba ulang, atau pilih Offline lewat menu Mode data.")
            else:
                st.info(f"Live: {result.live_fetched_count} lowongan baru diambil online pada pencarian ini dan "
                        "digabung dengan lowongan tersimpan yang relevan (kolom Sumber menunjukkan asalnya).")
    else:
        st.error(f"Status: {result.status} — {result.error_message}")
    if result.scrape_results:
        rows = [{"Sumber": s.source, "Kata kunci": s.search_keyword, "Status": s.status,
                 "Halaman OK": f"{s.pages_success}/{s.pages_requested}", "Record": len(s.records),
                 "Dilewati (sudah tersimpan)": s.records_skipped_known,
                 "Total tersedia": s.total_available, "Rata-rata respons (ms)": s.avg_response_ms,
                 "Struktur berubah": "Ya" if s.structure_warning else "Tidak", "Pesan": s.error_message}
                for s in result.scrape_results]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    if result.quality_report:
        q = result.quality_report
        st.caption(f"Data cleaning: {q.raw_count} mentah → {q.valid_count} valid, {q.duplicate_count} duplikat, "
                   f"{q.invalid_count} tidak valid, {q.cleaned_count} bersih ({q.processing_time_ms} ms).")
    if result.stages:
        st.dataframe(stage_table(result.stages), width="stretch", hide_index=True)
