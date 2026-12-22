"""Pengujian validasi modul Speech Recognition tanpa memuat model (cepat, offline)."""
from __future__ import annotations

import io
import struct
import wave

import numpy as np
import pytest

from src.perception.speech_recognition import AudioValidationError, SpeechRecognizer


def _wav_bytes(samples: np.ndarray, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((samples * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


@pytest.fixture
def recognizer():
    return SpeechRecognizer(model_size="tiny")


def test_empty_bytes_rejected(recognizer):
    with pytest.raises(AudioValidationError, match="kosong"):
        recognizer.validate_audio(b"", "a.wav")


def test_corrupt_file_rejected(recognizer):
    with pytest.raises(AudioValidationError, match="rusak"):
        recognizer.validate_audio(b"ini bukan audio" * 100, "rusak.wav")


def test_unsupported_extension_rejected(recognizer):
    with pytest.raises(AudioValidationError, match="Format"):
        recognizer.validate_audio(b"x" * 10, "dokumen.pdf")


def test_too_large_rejected(recognizer):
    recognizer.max_file_size_mb = 0.001
    with pytest.raises(AudioValidationError, match="melebihi"):
        recognizer.validate_audio(b"x" * 5000, "a.wav")


def test_silent_audio_rejected(recognizer):
    data = _wav_bytes(np.zeros(16000 * 2))
    with pytest.raises(AudioValidationError, match="hening"):
        recognizer.validate_audio(data, "silent.wav")


def test_too_short_rejected(recognizer):
    data = _wav_bytes(np.random.uniform(-0.5, 0.5, 1600))  # 0.1 detik
    with pytest.raises(AudioValidationError, match="pendek"):
        recognizer.validate_audio(data, "short.wav")


def test_valid_audio_decoded(recognizer):
    t = np.linspace(0, 2, 32000)
    data = _wav_bytes(0.3 * np.sin(2 * np.pi * 440 * t))
    audio, duration = recognizer.validate_audio(data, "tone.wav")
    assert abs(duration - 2.0) < 0.05 and audio.dtype == np.float32


def test_transcribe_bytes_never_raises_on_bad_input(recognizer):
    result = recognizer.transcribe_bytes(b"", "a.wav")
    assert result.status == "error" and result.text == "" and result.error_message


def test_unknown_model_size_rejected():
    with pytest.raises(ValueError):
        SpeechRecognizer(model_size="raksasa")
