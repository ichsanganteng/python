"""Modul Speech Recognition berbasis Faster-Whisper (CPU, int8).

Fitur:
- transkripsi Bahasa Indonesia dengan istilah pekerjaan berbahasa Inggris (initial_prompt domain),
- validasi file audio (ukuran, ekstensi, durasi, audio kosong/rusak),
- pengukuran waktu pemrosesan,
- penghapusan file audio sementara setelah diproses (privasi).
"""
from __future__ import annotations

import io
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from src.config import get_path, load_settings
from src.utils.logging_config import get_logger

logger = get_logger("speech")


class AudioValidationError(ValueError):
    """Audio tidak valid (kosong, rusak, terlalu besar, format tidak didukung)."""


@dataclass
class TranscriptionResult:
    text: str
    language: str | None
    language_probability: float | None
    duration_sec: float | None
    processing_time_ms: int
    model_name: str
    status: str  # success / empty / error
    segments: list[dict[str, Any]] = field(default_factory=list)
    error_message: str | None = None
    avg_confidence: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _load_audio_array(data: bytes) -> tuple[np.ndarray, float]:
    """Mendekode audio menjadi mono float32 16 kHz menggunakan PyAV (bundel faster-whisper)."""
    from faster_whisper.audio import decode_audio

    audio = decode_audio(io.BytesIO(data), sampling_rate=16000)
    duration = float(len(audio)) / 16000.0
    return audio, duration


class SpeechRecognizer:
    """Pembungkus Faster-Whisper dengan validasi input dan penanganan error yang eksplisit."""

    def __init__(self, model_size: str | None = None, device: str | None = None,
                 compute_type: str | None = None) -> None:
        cfg = load_settings()["speech"]
        self.model_size = model_size or cfg["default_model"]
        if self.model_size not in cfg["available_models"]:
            raise ValueError(f"Model tidak dikenal: {self.model_size}. Pilihan: {cfg['available_models']}")
        self.device = device or cfg["device"]
        self.compute_type = compute_type or cfg["compute_type"]
        self.language = cfg["language"]
        self.beam_size = int(cfg["beam_size"])
        self.vad_filter = bool(cfg["vad_filter"])
        self.initial_prompt = cfg.get("initial_prompt")
        self.max_file_size_mb = float(cfg["max_file_size_mb"])
        self.max_duration_sec = float(cfg["max_duration_sec"])
        self.allowed_extensions = set(cfg["allowed_extensions"])
        self._model = None

    # --------------------------------------------------------------- model
    def load(self) -> "SpeechRecognizer":
        """Memuat model (unduh otomatis ke folder models/ saat pertama kali)."""
        if self._model is None:
            from faster_whisper import WhisperModel

            t0 = time.perf_counter()
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                download_root=str(get_path("models_dir")),
            )
            logger.info("Model Whisper '%s' dimuat (%s/%s) dalam %.1fs",
                        self.model_size, self.device, self.compute_type, time.perf_counter() - t0)
        return self

    # ---------------------------------------------------------- validation
    def validate_audio(self, data: bytes, file_name: str | None = None) -> tuple[np.ndarray, float]:
        if not data:
            raise AudioValidationError("File audio kosong (0 byte).")
        size_mb = len(data) / (1024 * 1024)
        if size_mb > self.max_file_size_mb:
            raise AudioValidationError(
                f"Ukuran audio {size_mb:.1f} MB melebihi batas {self.max_file_size_mb:.0f} MB.")
        if file_name:
            ext = Path(file_name).suffix.lower()
            if ext and ext not in self.allowed_extensions:
                raise AudioValidationError(
                    f"Format {ext} tidak didukung. Gunakan: {', '.join(sorted(self.allowed_extensions))}.")
        try:
            audio, duration = _load_audio_array(data)
        except Exception as exc:  # file rusak / bukan audio
            raise AudioValidationError("File audio rusak atau tidak dapat didekode.") from exc
        if duration < 0.3 or audio.size == 0:
            raise AudioValidationError("Durasi audio terlalu pendek atau tidak berisi suara.")
        if duration > self.max_duration_sec:
            raise AudioValidationError(
                f"Durasi audio {duration:.0f} detik melebihi batas {self.max_duration_sec:.0f} detik.")
        if float(np.max(np.abs(audio))) < 1e-4:
            raise AudioValidationError("Audio hening (tidak terdeteksi suara).")
        return audio, duration

    # ---------------------------------------------------------- transcribe
    def transcribe_bytes(self, data: bytes, file_name: str | None = None) -> TranscriptionResult:
        """Transkripsi dari bytes audio. Tidak pernah melempar exception: status dicatat pada hasil."""
        t0 = time.perf_counter()
        try:
            audio, duration = self.validate_audio(data, file_name)
        except AudioValidationError as exc:
            logger.warning("Validasi audio gagal: %s", exc)
            return TranscriptionResult("", None, None, None, int((time.perf_counter() - t0) * 1000),
                                       self.model_size, "error", error_message=str(exc))
        try:
            self.load()
            segments_iter, info = self._model.transcribe(
                audio,
                language=self.language,
                beam_size=self.beam_size,
                vad_filter=self.vad_filter,
                initial_prompt=self.initial_prompt,
                condition_on_previous_text=False,
            )
            segments = []
            probs = []
            for seg in segments_iter:
                segments.append({"start": round(seg.start, 2), "end": round(seg.end, 2), "text": seg.text.strip(),
                                 "avg_logprob": round(seg.avg_logprob, 3), "no_speech_prob": round(seg.no_speech_prob, 3)})
                probs.append(float(np.exp(seg.avg_logprob)))
            text = " ".join(s["text"] for s in segments).strip()
            elapsed = int((time.perf_counter() - t0) * 1000)
            status = "success" if text else "empty"
            if not text:
                logger.info("Transkripsi kosong (tidak ada ucapan terdeteksi), durasi %.1fs", duration)
            return TranscriptionResult(
                text=text, language=info.language, language_probability=round(float(info.language_probability), 3),
                duration_sec=round(duration, 2), processing_time_ms=elapsed, model_name=self.model_size,
                status=status, segments=segments,
                avg_confidence=round(sum(probs) / len(probs), 3) if probs else None,
                error_message=None if text else "Tidak ada ucapan yang terdeteksi pada audio.",
            )
        except Exception as exc:  # kegagalan model / runtime
            logger.exception("Transkripsi gagal")
            return TranscriptionResult("", None, None, None, int((time.perf_counter() - t0) * 1000),
                                       self.model_size, "error", error_message=f"Transkripsi gagal: {exc}")

    def transcribe_file(self, path: str | Path) -> TranscriptionResult:
        path = Path(path)
        if not path.exists():
            return TranscriptionResult("", None, None, None, 0, self.model_size, "error",
                                       error_message=f"File tidak ditemukan: {path.name}")
        return self.transcribe_bytes(path.read_bytes(), path.name)


def transcribe_temporary(recognizer: SpeechRecognizer, data: bytes, file_name: str | None = None) -> TranscriptionResult:
    """Menulis audio ke file sementara, mentranskripsi, lalu menghapus file tersebut.

    Dipakai ketika sumber audio perlu dibuktikan tidak disimpan permanen (kebijakan privasi).
    """
    suffix = Path(file_name).suffix if file_name else ".wav"
    tmp_dir = get_path("test_audio_dir") / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(suffix=suffix, dir=tmp_dir)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return recognizer.transcribe_file(tmp_path)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            logger.warning("File audio sementara tidak dapat dihapus: %s", Path(tmp_path).name)
