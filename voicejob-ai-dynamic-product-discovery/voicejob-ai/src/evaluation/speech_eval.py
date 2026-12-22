"""Evaluasi Speech Recognition dengan Word Error Rate (WER) menggunakan JiWER.

WER = (Substitusi + Penghapusan + Penyisipan) / Jumlah kata referensi x 100%

Dataset: data/test_dataset/speech_references.csv dengan kolom
    id, file_name, reference_text, condition, speaker_code, note
File audio berada di data/test_audio/<file_name>. Baris yang file-nya belum ada dilaporkan "Belum diuji".
"""
from __future__ import annotations

import csv
import re
import time
from pathlib import Path
from typing import Any

import jiwer

from src.config import get_path
from src.perception.speech_recognition import SpeechRecognizer

_TRANSFORM = jiwer.Compose([
    jiwer.ToLowerCase(),
    jiwer.RemovePunctuation(),
    jiwer.RemoveMultipleSpaces(),
    jiwer.Strip(),
    jiwer.ReduceToListOfListOfWords(),
])


_UNITS = ["nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan", "sepuluh", "sebelas"]


def _int_to_words_id(n: int) -> str:
    """Angka 0–999 menjadi kata bilangan Indonesia (dipakai menyamakan '5 juta' dengan 'lima juta')."""
    if n < 12:
        return _UNITS[n]
    if n < 20:
        return f"{_UNITS[n - 10]} belas"
    if n < 100:
        tens, rest = divmod(n, 10)
        return f"{_UNITS[tens]} puluh" + (f" {_UNITS[rest]}" if rest else "")
    hundreds, rest = divmod(n, 100)
    head = "seratus" if hundreds == 1 else f"{_UNITS[hundreds]} ratus"
    return head + (f" {_int_to_words_id(rest)}" if rest else "")


def normalize_for_wer(text: str) -> str:
    """Normalisasi referensi dan hipotesis sebelum WER: huruf kecil, tanda baca dibuang, angka 0–999 menjadi kata.

    Whisper sering menulis "5 juta" sementara referensi ditulis "lima juta"; tanpa penyamaan ini satu kata akan
    dihitung substitusi padahal ucapannya sama. Transformasi yang sama diterapkan ke kedua sisi (dicatat di Bab 3.3).
    """
    text = text.lower()
    text = re.sub(r"[^\w\s+#./]", " ", text)
    text = re.sub(r"(?<!\d)(\d{1,3})(?![\d.,])", lambda m: _int_to_words_id(int(m.group(1))), text)
    return re.sub(r"\s+", " ", text).strip()


def load_references(path: Path | None = None) -> list[dict[str, Any]]:
    path = path or (get_path("test_dataset_dir") / "speech_references.csv")
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def evaluate_speech(model_size: str | None = None, path: Path | None = None, limit: int | None = None,
                    progress=None) -> dict[str, Any]:
    rows = load_references(path)
    audio_dir = get_path("test_audio_dir")
    available = [r for r in rows if (audio_dir / r["file_name"]).exists()]
    missing = [r["file_name"] for r in rows if not (audio_dir / r["file_name"]).exists()]
    if limit:
        available = available[:limit]
    if not available:
        return {"status": "Belum diuji", "sample_size": 0, "missing_files": missing, "total_references": len(rows)}
    recognizer = SpeechRecognizer(model_size=model_size).load()
    refs, hyps, details = [], [], []
    per_condition: dict[str, dict[str, list]] = {}
    total_time = 0.0
    total_audio = 0.0
    for i, row in enumerate(available, start=1):
        if progress:
            progress(f"Transkripsi {i}/{len(available)}: {row['file_name']}", i / len(available))
        result = recognizer.transcribe_file(audio_dir / row["file_name"])
        ref = normalize_for_wer(row["reference_text"])
        hyp = normalize_for_wer(result.text or "")
        wer = jiwer.wer(ref, hyp, reference_transform=_TRANSFORM, hypothesis_transform=_TRANSFORM) if ref else None
        refs.append(ref)
        hyps.append(hyp)
        total_time += result.processing_time_ms / 1000
        total_audio += result.duration_sec or 0
        cond = (row.get("condition") or "normal").strip().lower()
        per_condition.setdefault(cond, {"refs": [], "hyps": []})
        per_condition[cond]["refs"].append(ref)
        per_condition[cond]["hyps"].append(hyp)
        details.append({"id": row.get("id"), "file_name": row["file_name"], "condition": cond, "reference": ref,
                        "hypothesis": hyp, "wer": round(wer, 4) if wer is not None else None,
                        "processing_time_ms": result.processing_time_ms, "duration_sec": result.duration_sec,
                        "status": result.status})
    overall = jiwer.process_words(refs, hyps, reference_transform=_TRANSFORM, hypothesis_transform=_TRANSFORM)
    cond_summary = {}
    for cond, data in per_condition.items():
        cond_summary[cond] = {"wer": round(jiwer.wer(data["refs"], data["hyps"], reference_transform=_TRANSFORM,
                                                      hypothesis_transform=_TRANSFORM), 4), "n": len(data["refs"])}
    return {
        "status": "Diuji",
        "model": recognizer.model_size,
        "sample_size": len(available),
        "wer": round(overall.wer, 4),
        "wer_percent": round(overall.wer * 100, 2),
        "substitutions": overall.substitutions,
        "deletions": overall.deletions,
        "insertions": overall.insertions,
        "hits": overall.hits,
        "reference_words": overall.hits + overall.substitutions + overall.deletions,
        "avg_processing_time_sec": round(total_time / len(available), 2),
        "real_time_factor": round(total_time / total_audio, 3) if total_audio else None,
        "per_condition": cond_summary,
        "missing_files": missing,
        "details": details,
    }
