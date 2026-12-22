"""Halaman Evaluasi Model: menjalankan dan menampilkan metrik aktual tiap modul (tidak ada angka fiktif)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import get_repo, init_state, settings  # noqa: E402
from app.components.ui import SheetSpec, export_buttons, hero, inject_css, notes_frame, summary_frame  # noqa: E402
from src.config import get_path  # noqa: E402

inject_css()
init_state()
hero("Evaluasi Model AI dan Scraper", "Seluruh angka berasal dari eksekusi aktual pada dataset uji. "
                                      "Modul tanpa dataset uji berstatus “Belum diuji”.")
repo = get_repo()
PALETTE = ["#1f4e79", "#2e8b57", "#b7791f", "#b23a48"]

tab_nlp, tab_speech, tab_rec, tab_scr, tab_hist = st.tabs(
    ["NLP", "Speech Recognition (WER)", "Recommendation", "Web Scraping", "Riwayat evaluasi"])

# ------------------------------------------------------------------ NLP
with tab_nlp:
    st.markdown("**Metrik:** Intent Accuracy, Precision/Recall/F1 (macro) intent, Precision/Recall/F1 (micro) entitas, "
                "exact match per entitas dan per perintah. Dataset pengembangan (`nlp_test_commands.csv`) dipakai saat "
                "menyusun aturan; dataset holdout (`nlp_test_commands_holdout.csv`) tidak dipakai untuk tuning.")
    ds = st.radio("Dataset", ["nlp_test_commands.csv", "nlp_test_commands_holdout.csv"], horizontal=True)
    if st.button("Jalankan evaluasi NLP", key="run_nlp"):
        from src.evaluation.nlp_eval import evaluate_nlp

        with st.spinner("Mengevaluasi…"):
            res = evaluate_nlp(get_path("test_dataset_dir") / ds)
        st.session_state["eval_nlp"] = (ds, res)
        if res["status"] == "Diuji":
            for k in ("intent_accuracy", "intent_f1_macro", "entity_precision_micro", "entity_recall_micro",
                      "entity_f1_micro", "command_exact_match"):
                repo.insert_evaluation("nlp", k, res[k], ds, res["sample_size"])
    if st.session_state.get("eval_nlp"):
        ds_name, res = st.session_state["eval_nlp"]
        st.caption(f"Dataset: {ds_name} · {res['sample_size']} perintah")
        c = st.columns(4)
        c[0].metric("Intent Accuracy", f"{res['intent_accuracy']:.2%}")
        c[1].metric("Intent F1 (macro)", f"{res['intent_f1_macro']:.3f}")
        c[2].metric("Entity F1 (micro)", f"{res['entity_f1_micro']:.3f}")
        c[3].metric("Exact match perintah", f"{res['command_exact_match']:.2%}")
        pe = pd.DataFrame(res["per_entity"]).T.reset_index().rename(columns={"index": "Entitas"})
        st.dataframe(pe, width="stretch", hide_index=True)
        fig = px.bar(pe.melt(id_vars="Entitas", value_vars=["precision", "recall", "f1"]), x="Entitas", y="value",
                     color="variable", barmode="group", color_discrete_sequence=PALETTE, title="Precision/Recall/F1 per entitas")
        fig.update_layout(yaxis_range=[0, 1.05], legend_title=None, height=380)
        st.plotly_chart(fig, width="stretch")
        errs = [d for d in res["details"] if d["errors"] or d["intent_true"] != d["intent_pred"]]
        with st.expander(f"Perintah dengan kesalahan ({len(errs)})"):
            st.dataframe(pd.DataFrame(errs), width="stretch", hide_index=True)
        detail_df = pd.DataFrame([{**{k: v for k, v in d.items() if k != "errors"}, "errors": "; ".join(d["errors"])}
                                  for d in res["details"]])
        nlp_summary = summary_frame([("Dataset", ds_name), ("Jumlah perintah", res["sample_size"]),
                                     ("Intent Accuracy", res["intent_accuracy"]), ("Intent Precision (macro)", res["intent_precision_macro"]),
                                     ("Intent Recall (macro)", res["intent_recall_macro"]), ("Intent F1 (macro)", res["intent_f1_macro"]),
                                     ("Entity Precision (micro)", res["entity_precision_micro"]), ("Entity Recall (micro)", res["entity_recall_micro"]),
                                     ("Entity F1 (micro)", res["entity_f1_micro"]), ("Exact match perintah", res["command_exact_match"])])
        export_buttons(
            detail_df, f"evaluasi_nlp_{ds_name.replace('.csv', '')}", key="dl_eval_nlp", report_title=f"Evaluasi NLP VoiceJob AI ({ds_name})",
            sheets=[SheetSpec("Summary", nlp_summary, title="Ringkasan metrik NLP", autofilter=False),
                    SheetSpec("Metrics", pe, title="Precision / Recall / F1 / exact match per entitas",
                              formats={"precision": "percent", "recall": "percent", "f1": "percent", "exact_match": "percent"}),
                    SheetSpec("Detail", detail_df, title="Prediksi per perintah uji")],
            notes=notes_frame([("Intent Accuracy", "Proporsi perintah yang intent-nya diprediksi benar."),
                               ("Precision/Recall/F1 (macro)", "Rata-rata tak berbobot antar label intent."),
                               ("Entity P/R/F1 (micro)", "Dihitung dari total TP/FP/FN seluruh entitas (job_title, city, province, education, experience, years, employment_type, work_mode, salary, currency, skills)."),
                               ("exact_match", "Proporsi perintah yang nilai entitas tersebut (termasuk kosong) sama persis dengan ground truth."),
                               ("errors", "Daftar entitas yang meleset: 'entitas: harap X dapat Y'.")],
                              ["Dataset pengembangan dipakai saat menyusun aturan; dataset holdout tidak dipakai untuk tuning dan menjadi angka utama laporan."]),
            csv_label="⬇️ CSV detail NLP", xlsx_label="⬇️ Excel (.xlsx) laporan evaluasi NLP")

# ------------------------------------------------------------------ Speech
with tab_speech:
    st.markdown("**WER** = (Substitusi + Penghapusan + Penyisipan) / Jumlah kata referensi × 100%. "
                "Referensi: `data/test_dataset/speech_references.csv`; audio di `data/test_audio/`.")
    from src.evaluation.speech_eval import load_references

    refs = load_references()
    audio_dir = get_path("test_audio_dir")
    available = [r for r in refs if (audio_dir / r["file_name"]).exists()]
    st.caption(f"Referensi: {len(refs)} kalimat · file audio tersedia: {len(available)} · "
               f"kondisi: {sorted({r['condition'] for r in refs})}")
    if not available:
        st.warning("Status: **Belum diuji**. Rekam 30 sampel audio sesuai `speech_references.csv` ke folder "
                   "`data/test_audio/` (rekaman anggota kelompok atas persetujuan bersama), lalu jalankan evaluasi.")
    model = st.selectbox("Model", settings()["speech"]["available_models"],
                         index=settings()["speech"]["available_models"].index(settings()["speech"]["default_model"]))
    if st.button("Jalankan evaluasi WER", disabled=not available):
        from src.evaluation.speech_eval import evaluate_speech

        prog = st.progress(0.0)
        res = evaluate_speech(model_size=model, progress=lambda m, f: prog.progress(f, text=m))
        st.session_state["eval_speech"] = res
        if res["status"] == "Diuji":
            repo.insert_evaluation("speech", "wer", res["wer"], f"speech_references.csv ({model})", res["sample_size"],
                                   details={k: res[k] for k in ("substitutions", "deletions", "insertions", "per_condition")})
    if st.session_state.get("eval_speech") and st.session_state["eval_speech"]["status"] == "Diuji":
        res = st.session_state["eval_speech"]
        c = st.columns(4)
        c[0].metric("WER", f"{res['wer_percent']:.2f}%")
        c[1].metric("S / D / I", f"{res['substitutions']} / {res['deletions']} / {res['insertions']}")
        c[2].metric("Rata-rata waktu proses", f"{res['avg_processing_time_sec']} s")
        c[3].metric("Real-time factor", res["real_time_factor"])
        pc = pd.DataFrame([{"Kondisi": k, "WER": v["wer"], "n": v["n"]} for k, v in res["per_condition"].items()])
        st.plotly_chart(px.bar(pc, x="Kondisi", y="WER", text="n", title="WER per kondisi audio",
                               color_discrete_sequence=PALETTE), width="stretch")
        sp_detail = pd.DataFrame(res["details"])
        st.dataframe(sp_detail, width="stretch", hide_index=True)
        sp_summary = summary_frame([("Model", res["model"]), ("Jumlah sampel audio", res["sample_size"]), ("WER", res["wer"]),
                                    ("Substitusi", res["substitutions"]), ("Penghapusan", res["deletions"]), ("Penyisipan", res["insertions"]),
                                    ("Kata referensi", res["reference_words"]), ("Rata-rata waktu proses (s)", res["avg_processing_time_sec"]),
                                    ("Real-time factor", res["real_time_factor"]), ("File belum tersedia", len(res["missing_files"]))])
        export_buttons(
            sp_detail, f"evaluasi_speech_{res['model']}", key="dl_eval_speech", report_title=f"Evaluasi Speech Recognition (WER) model {res['model']}",
            sheets=[SheetSpec("Summary", sp_summary, title="Ringkasan WER", autofilter=False),
                    SheetSpec("Metrics", pc, title="WER per kondisi audio", formats={"WER": "percent"}),
                    SheetSpec("Detail", sp_detail, title="Referensi vs hipotesis per file",
                              formats={"wer": "percent", "processing_time_ms": "ms", "duration_sec": "sec"})],
            notes=notes_frame([("WER", "(Substitusi + Penghapusan + Penyisipan) / jumlah kata referensi; dihitung JiWER setelah normalisasi huruf kecil, tanda baca, dan angka 0–999 menjadi kata."),
                               ("Real-time factor", "Total waktu transkripsi / total durasi audio; <1 berarti lebih cepat dari durasi audio."),
                               ("condition", "Kondisi perekaman (normal, noise, cepat, lambat, istilah Inggris, pendek, panjang).")]),
            csv_label="⬇️ CSV detail WER", xlsx_label="⬇️ Excel (.xlsx) laporan WER")

# ------------------------------------------------------------------ Recommendation
with tab_rec:
    st.markdown("**Precision@K, Recall@K, NDCG@K** pada dataset relevansi berlabel manual "
                "(`relevance_queries.csv`, `relevance_labels.csv`), dibandingkan dengan baseline TF-IDF + cosine murni.")
    if st.button("Jalankan evaluasi rekomendasi"):
        from src.evaluation.recommendation_eval import evaluate_recommendation

        res = evaluate_recommendation(repo=repo)
        st.session_state["eval_rec"] = res
        if res["status"] == "Diuji":
            for grp in ("weighted", "baseline_tfidf"):
                for k, v in res[grp].items():
                    if v is not None:
                        repo.insert_evaluation("recommendation", f"{grp}_{k}", v, "relevance_labels.csv", res["sample_size"])
    res = st.session_state.get("eval_rec")
    if res is None:
        st.caption("Belum dijalankan.")
    elif res["status"] != "Diuji":
        st.warning(f"Status: **Belum diuji**. {res.get('note', '')}")
    else:
        comp = pd.DataFrame({"Metrik": list(res["weighted"].keys()), "Weighted Scoring": list(res["weighted"].values()),
                             "Baseline TF-IDF": [res["baseline_tfidf"][k] for k in res["weighted"]]})
        st.dataframe(comp, width="stretch", hide_index=True)
        fig = px.bar(comp.melt(id_vars="Metrik"), x="Metrik", y="value", color="variable", barmode="group",
                     color_discrete_sequence=PALETTE, title=f"Perbandingan metode ({res['sample_size']} query)")
        st.plotly_chart(fig, width="stretch")
        st.caption(f"Rata-rata waktu ranking: {res['avg_processing_time_ms']} ms")
        with st.expander("Per query"):
            st.json(res["per_query"])
        pq_rows = []
        for q in res["per_query"]:
            row = {"query_id": q["query_id"], "command": q["command"], "n_candidates": q["n_candidates"],
                   "n_relevant": q["n_relevant"], "time_ms": q["time_ms"]}
            row.update({f"weighted {k}": v for k, v in q["weighted"].items()})
            row.update({f"baseline {k}": v for k, v in q["baseline"].items()})
            pq_rows.append(row)
        pq_df = pd.DataFrame(pq_rows)
        rec_summary = summary_frame([("Jumlah query", res["sample_size"]), ("Pasangan berlabel", res["labeled_pairs"]),
                                     ("Rata-rata waktu ranking (ms)", res["avg_processing_time_ms"])])
        export_buttons(
            pq_df, "evaluasi_rekomendasi", key="dl_eval_rec", report_title="Evaluasi Recommendation Engine VoiceJob AI",
            sheets=[SheetSpec("Summary", rec_summary, title="Ringkasan evaluasi rekomendasi", autofilter=False),
                    SheetSpec("Metrics", comp, title="Weighted Scoring vs baseline TF-IDF (rata-rata antar query)",
                              formats={"Weighted Scoring": "float", "Baseline TF-IDF": "float"}),
                    SheetSpec("Detail", pq_df, title="Metrik per query", formats={"time_ms": "ms"})],
            notes=notes_frame([("precision@K", "Proporsi K teratas yang berlabel relevan (relevansi ≥ 1)."),
                               ("recall@K", "Proporsi lowongan relevan yang masuk K teratas."),
                               ("ndcg@K", "Discounted cumulative gain ternormalisasi memakai label 0/1/2."),
                               ("Baseline", "Peringkat TF-IDF + cosine similarity murni tanpa pembobotan kriteria.")],
                              ["Hanya pasangan (query, lowongan) yang dilabeli manual yang dinilai; label berasal dari relevance_labels.csv."]),
            csv_label="⬇️ CSV per query", xlsx_label="⬇️ Excel (.xlsx) laporan evaluasi rekomendasi")

# ------------------------------------------------------------------ Scraper
with tab_scr:
    st.markdown("**Parsing success rate, valid record rate, duplicate rate, data completeness, average response time** "
                "dihitung dari tabel `scraping_logs` dan dataset mentah aktual.")
    if st.button("Hitung metrik scraper"):
        from src.evaluation.scraper_eval import evaluate_scraper

        res = evaluate_scraper(repo)
        st.session_state["eval_scr"] = res
        if res["status"] == "Diuji":
            for k in ("parsing_success_rate", "valid_record_rate", "duplicate_rate", "data_completeness_avg", "avg_response_ms"):
                if res.get(k) is not None:
                    repo.insert_evaluation("scraper", k, res[k], "scraping_logs", res["sample_size"])
    res = st.session_state.get("eval_scr")
    if res is None:
        st.caption("Belum dijalankan.")
    elif res["status"] != "Diuji":
        st.warning("Status: **Belum diuji** (belum ada log scraping).")
    else:
        c = st.columns(5)
        c[0].metric("Parsing success", f"{res['parsing_success_rate']}%")
        c[1].metric("Valid record", f"{res['valid_record_rate']}%")
        c[2].metric("Duplicate rate", f"{res['duplicate_rate']}%")
        c[3].metric("Completeness", f"{res['data_completeness_avg']}%")
        c[4].metric("Avg response", f"{res['avg_response_ms']} ms")
        st.dataframe(pd.DataFrame(res["per_source"]).T.reset_index().rename(columns={"index": "Sumber"}),
                     width="stretch", hide_index=True)
        comp = pd.DataFrame({"Atribut": list(res["completeness_per_field"].keys()),
                             "Kelengkapan (%)": list(res["completeness_per_field"].values())})
        st.plotly_chart(px.bar(comp, x="Atribut", y="Kelengkapan (%)", color_discrete_sequence=PALETTE,
                               title="Kelengkapan atribut dataset bersih"), width="stretch")
        st.caption(f"Alasan tidak valid: {res['invalid_reasons']} · kedaluwarsa: {res['expired_count']} · "
                   f"bersih: {res['cleaned_count']} dari {res['sample_size']} mentah")
        per_src = pd.DataFrame(res["per_source"]).T.reset_index().rename(columns={"index": "Sumber"})
        scr_summary = summary_frame([("Record mentah tersimpan", res["sample_size"]), ("Total eksekusi scraping", res["total_runs"]),
                                     ("Parsing success rate (%)", res["parsing_success_rate"]), ("Valid record rate (%)", res["valid_record_rate"]),
                                     ("Duplicate rate (%) - file tersimpan", res["duplicate_rate"]), ("Invalid rate (%)", res["invalid_rate"]),
                                     ("Valid record rate (%) - per eksekusi", res["run_valid_record_rate"]),
                                     ("Duplicate rate (%) - per eksekusi", res["run_duplicate_rate"]),
                                     ("Kelengkapan atribut rata-rata (%)", res["data_completeness_avg"]),
                                     ("Rata-rata respons (ms)", res["avg_response_ms"]), ("Kedaluwarsa", res["expired_count"]),
                                     ("Record bersih", res["cleaned_count"]),
                                     ("Alasan tidak valid", ", ".join(f"{k}: {v}" for k, v in res["invalid_reasons"].items()) or "-")])
        export_buttons(
            per_src, "evaluasi_scraper", key="dl_eval_scr", report_title="Evaluasi Web Scraper VoiceJob AI",
            sheets=[SheetSpec("Summary", scr_summary, title="Ringkasan metrik scraper", autofilter=False),
                    SheetSpec("Metrics", per_src, title="Metrik per sumber", formats={"parsing_success_rate": "percent100", "avg_response_ms": "ms"}),
                    SheetSpec("Detail", comp, title="Kelengkapan atribut dataset bersih", formats={"Kelengkapan (%)": "percent100"})],
            notes=notes_frame([("parsing_success_rate", "Halaman daftar berhasil diparsing / halaman diminta × 100%."),
                               ("valid_record_rate", "Record valid / record mentah × 100% (file tersimpan sudah dideduplikasi per URL)."),
                               ("duplicate_rate", "Duplikat URL/fingerprint / record mentah × 100%; versi 'per eksekusi' dihitung dari scraping_logs."),
                               ("data_completeness", "Rata-rata persentase atribut terisi pada dataset bersih."),
                               ("avg_response_ms", "Rata-rata waktu respons HTTP sumber.")]),
            csv_label="⬇️ CSV metrik per sumber", xlsx_label="⬇️ Excel (.xlsx) laporan evaluasi scraper")

# ------------------------------------------------------------------ Riwayat
with tab_hist:
    evals = repo.fetch_evaluations()
    if evals:
        df = pd.DataFrame(evals)
        shown = df[["evaluation_id", "created_at", "module", "metric_name", "metric_value", "dataset_name", "sample_size"]]
        st.dataframe(shown, width="stretch", hide_index=True)
        export_buttons(
            shown, "riwayat_evaluasi_voicejob", key="dl_eval_hist", report_title="Riwayat hasil evaluasi VoiceJob AI",
            sheets=[SheetSpec("Riwayat evaluasi", shown, title=f"{len(shown)} baris evaluation_results",
                              formats={"created_at": "datetime", "metric_value": "float"})],
            notes=notes_frame([("module", "speech / nlp / recommendation / scraper."),
                               ("metric_name / metric_value", "Nama dan nilai metrik yang disimpan saat evaluasi dijalankan (skala 0–1 untuk rasio, ms untuk waktu)."),
                               ("dataset_name / sample_size", "Dataset uji dan jumlah sampel yang dipakai.")]),
            csv_label="⬇️ CSV riwayat evaluasi", xlsx_label="⬇️ Excel (.xlsx) riwayat evaluasi")
    else:
        st.caption("Belum ada hasil evaluasi tersimpan.")
    logs = sorted(get_path("logs_dir").glob("evaluation_*.json"))
    if logs:
        st.caption("File detail evaluasi: " + ", ".join(p.name for p in logs[-6:]))
