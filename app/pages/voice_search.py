"""Halaman Pencarian Suara: rekam / unggah audio / teks -> transkripsi -> NLP -> pencarian -> rekomendasi."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import get_recognizer, get_repo, init_state, settings  # noqa: E402
from app.components.ui import data_mode_badge, hero, inject_css, stage_table  # noqa: E402
from src.config import load_weights  # noqa: E402
from src.nlp.processor import process_command  # noqa: E402
from src.pipeline.orchestrator import ADAPTERS, VoiceJobPipeline  # noqa: E402

inject_css()
init_state()
cfg = settings()
hero("Pencarian Suara", "Ucapkan atau ketik kebutuhan Anda, misalnya: “Carikan lowongan Data Analyst di Jakarta "
                        "dengan skill SQL dan gaji minimal lima juta”.")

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
st.session_state["consent"] = st.checkbox(
    "Saya setuju audio saya diproses untuk transkripsi. Audio hanya diproses di perangkat ini, tidak disimpan "
    "permanen, dan hanya teks transkripsi yang dicatat.", value=st.session_state["consent"])

tab_mic, tab_upload, tab_text = st.tabs(["🎙️ Rekam suara", "📁 Unggah audio", "⌨️ Input teks"])
audio_bytes: bytes | None = None
file_name: str | None = None
input_mode = "text"

with tab_mic:
    st.caption("Klik ikon mikrofon, ucapkan perintah, lalu klik berhenti. Jika browser menolak akses mikrofon, "
               "gunakan tab Unggah audio atau Input teks.")
    rec = st.audio_input("Rekam perintah suara", key="mic_input")
    if rec is not None:
        audio_bytes, file_name, input_mode = rec.getvalue(), "rekaman_mikrofon.wav", "voice"
        st.audio(rec)
with tab_upload:
    up = st.file_uploader("Pilih file audio", type=[e.strip(".") for e in cfg["speech"]["allowed_extensions"]],
                          help=f"Maks. {cfg['speech']['max_file_size_mb']} MB, durasi maks. {cfg['speech']['max_duration_sec']} detik.")
    if up is not None:
        audio_bytes, file_name, input_mode = up.getvalue(), up.name, "upload"
        st.audio(up)
with tab_text:
    st.session_state["text_input"] = st.text_area(
        "Ketik perintah pencarian (fallback bila mikrofon tidak tersedia)", st.session_state["text_input"],
        placeholder="Carikan saya lowongan DevOps Engineer di Jakarta dengan skill Docker dan Kubernetes", height=90)
    st.caption("Input teks adalah cadangan; evaluasi Speech Recognition tetap memakai audio nyata.")

col_a, col_b = st.columns([1, 1])
with col_a:
    do_transcribe = st.button("1️⃣ Transkripsi & ekstraksi NLP", type="secondary", width="stretch",
                              disabled=audio_bytes is None and not st.session_state["text_input"].strip())
with col_b:
    do_search = st.button("2️⃣ Cari lowongan", type="primary", width="stretch")

# Penanda input yang terakhir diproses, agar tombol 2 tidak mencari perintah lama saat input sudah diganti
# (audit 17–18 Des 2026: teks diganti lalu langsung klik "Cari" masih memakai perintah sebelumnya).
typed_text = st.session_state["text_input"].strip()
audio_sig = hashlib.sha1(audio_bytes).hexdigest() if audio_bytes is not None else None
stale_audio = False

# ------------------------------------------------------------------ langkah 1
if do_transcribe:
    st.session_state["processed_text"], st.session_state["processed_audio"] = typed_text, audio_sig
    if audio_bytes is not None:
        if not st.session_state["consent"]:
            st.error("Centang persetujuan pemrosesan data suara terlebih dahulu.")
        else:
            with st.status("Mentranskripsi audio…", expanded=True) as status:
                recognizer = get_recognizer(st.session_state["model_size"])
                tr = recognizer.transcribe_bytes(audio_bytes, file_name)
                st.session_state["transcription"] = tr
                st.session_state["transcription_meta"] = {"input_mode": input_mode, "file_name": file_name}
                if tr.status == "success":
                    st.session_state["corrected_text"] = tr.text
                    status.update(label=f"Transkripsi selesai dalam {tr.processing_time_ms / 1000:.1f} s", state="complete")
                else:
                    st.session_state["corrected_text"] = ""
                    status.update(label="Transkripsi gagal", state="error")
                    st.error(tr.error_message)
                    get_repo().insert_transcription(input_type=input_mode, file_name=file_name, duration_sec=tr.duration_sec,
                                                    model_name=tr.model_name, language=tr.language, transcript=None,
                                                    processing_time_ms=tr.processing_time_ms, status=tr.status,
                                                    error_message=tr.error_message)
    else:
        st.session_state["transcription"] = None
        st.session_state["corrected_text"] = st.session_state["text_input"].strip()
        st.session_state["transcription_meta"] = {"input_mode": "text", "file_name": None}

if do_search and not do_transcribe:
    if typed_text and typed_text != st.session_state.get("processed_text"):
        # Teks baru diketik lalu langsung klik tombol 2: pakai teks baru itu, bukan hasil sebelumnya.
        st.session_state["transcription"] = None
        st.session_state["corrected_text"] = typed_text
        st.session_state["transcription_meta"] = {"input_mode": "text", "file_name": None}
        st.session_state["processed_text"], st.session_state["processed_audio"] = typed_text, audio_sig
    elif audio_sig is not None and audio_sig != st.session_state.get("processed_audio"):
        stale_audio = True

tr = st.session_state.get("transcription")
if tr is not None and tr.status == "success":
    st.subheader("Hasil transkripsi")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Durasi audio", f"{tr.duration_sec:.1f} s")
    m2.metric("Waktu proses", f"{tr.processing_time_ms / 1000:.1f} s")
    m3.metric("Bahasa terdeteksi", f"{tr.language} ({tr.language_probability:.0%})" if tr.language else "-")
    m4.metric("Model", tr.model_name)
    st.session_state["corrected_text"] = st.text_area("Koreksi transkripsi bila diperlukan",
                                                       st.session_state["corrected_text"], height=80)
    if tr.avg_confidence is not None:
        st.caption(f"Indikator keyakinan model: {tr.avg_confidence:.2f} (rata-rata exp(avg_logprob) segmen Whisper). "
                   "Ini **bukan** probabilitas akurasi transkripsi; akurasi hanya diukur lewat WER pada dataset referensi.")
        if tr.avg_confidence < 0.5:
            st.warning("Indikator keyakinan model rendah (kemungkinan suara kurang jelas atau bising). "
                       "Periksa dan koreksi teks di atas sebelum mencari.")
    with st.expander("Segmen transkripsi"):
        st.dataframe(pd.DataFrame(tr.segments), width="stretch", hide_index=True)

current_text = (st.session_state.get("corrected_text") or "").strip()
if current_text:
    st.subheader("Hasil ekstraksi NLP")
    nlp = process_command(current_text)
    params = nlp.to_parameters()
    c1, c2 = st.columns([1, 1])
    with c1:
        st.json({k: params[k] for k in ("intent", "intent_confidence", "job_title", "job_category", "province", "city",
                                        "region_cities", "skills", "education_level", "experience_level",
                                        "years_of_experience", "employment_type", "work_mode")})
    with c2:
        st.json({k: params[k] for k in ("minimum_salary", "maximum_salary", "salary_period", "salary_period_assumed",
                                        "salary_basis", "currency", "search_keywords", "missing_fields", "warnings")})
    st.caption(f"Teks ternormalisasi: `{nlp.normalized_text}` · waktu NLP {nlp.processing_time_ms} ms")
    if nlp.intent != "search_job":
        st.warning("Perintah belum dikenali sebagai pencarian lowongan. Sebutkan posisi atau kata kunci pekerjaan.")

# ------------------------------------------------------------------ langkah 2
if do_search:
    if stale_audio:
        st.session_state["pipeline_result"] = None
        st.error("Audio baru belum ditranskripsi. Klik tombol 1 terlebih dahulu, periksa teksnya, lalu cari.")
    elif not current_text:
        st.error("Belum ada teks perintah. Lakukan transkripsi atau ketik perintah terlebih dahulu.")
    else:
        meta = st.session_state.get("transcription_meta") or {"input_mode": "text", "file_name": None}
        progress = st.progress(0.0, text="Memulai pipeline…")
        status_box = st.empty()
        log_lines: list[str] = []

        def on_progress(msg: str, frac: float) -> None:
            progress.progress(frac, text=msg)
            log_lines.append(msg)
            status_box.caption(" → ".join(log_lines[-4:]))

        pipeline = VoiceJobPipeline(repository=get_repo())
        tr_state = st.session_state.get("transcription")
        # Audio sudah ditranskripsi pada langkah 1: simpan transkripsinya DULU agar riwayat pencarian
        # (search_history.transcription_id) dan hasil NLP tertaut ke baris speech_transcriptions.
        tid = None
        if tr_state is not None and tr_state.status == "success":
            tid = get_repo().insert_transcription(
                input_type=meta["input_mode"], file_name=meta["file_name"], duration_sec=tr_state.duration_sec,
                model_name=tr_state.model_name, language=tr_state.language, transcript=tr_state.text,
                corrected_transcript=current_text if current_text != tr_state.text else None,
                processing_time_ms=tr_state.processing_time_ms, status=tr_state.status)
        result = pipeline.run(
            text=current_text, input_mode=meta["input_mode"], data_mode=st.session_state["data_mode"],
            sources=st.session_state["sources"], max_pages=int(st.session_state["max_pages"]),
            hard_filters=st.session_state["hard_filters"], exclude_expired=st.session_state["exclude_expired"],
            progress=on_progress, transcription_id=tid,
            transcription=tr_state if (tr_state is not None and tr_state.status == "success") else None,
        )
        st.session_state["pipeline_result"] = result
        progress.progress(1.0, text="Selesai")

result = st.session_state.get("pipeline_result")
if result is not None:
    st.subheader("Status pencarian dan scraping")
    if result.status == "success":
        ranked = result.ranking.ranked if result.ranking else []
        lowest_label = min(load_weights()["categories"], key=lambda c: c["min"])["label"]
        n = sum(1 for r in ranked if r.category_label != lowest_label)
        st.success(f"Pipeline selesai dalam {result.total_time_ms / 1000:.1f} s · {result.total_candidates} kandidat "
                   f"dinilai · {len(ranked)} lolos filter · {n} lowongan cukup relevan atau lebih. "
                   f"Buka halaman **Rekomendasi Lowongan**.")
        if n == 0:
            st.warning("Tidak ada lowongan yang cukup relevan dengan perintah ini pada data yang tersedia. Daftar di "
                       "halaman Rekomendasi hanya yang paling mendekati; coba mode live atau ubah posisi/lokasi.")
        if result.data_mode == "live":
            if result.live_fallback:
                st.warning(f"Live scraping tidak menghasilkan lowongan baru ({result.live_fetched_count} diambil). "
                           "Kandidat yang diperingkat berasal dari dataset yang sudah tersimpan, bukan hasil live. "
                           "Periksa status sumber di bawah, coba ulang, atau pilih mode offline di sidebar.")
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
