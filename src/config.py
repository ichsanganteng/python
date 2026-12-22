"""Pemuat konfigurasi terpusat untuk VoiceJob AI.

Konfigurasi dibaca dari config/settings.yaml dan config/scoring_weights.yaml,
lalu dapat ditimpa oleh environment variable (prefix VOICEJOB_).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


def _load_dotenv() -> None:
    """Memuat file .env bila ada, tanpa menimpa variabel yang sudah diset."""
    try:
        from dotenv import load_dotenv

        load_dotenv(PROJECT_ROOT / ".env", override=False)
    except ImportError:  # python-dotenv opsional
        pass


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"File konfigurasi tidak ditemukan: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Format konfigurasi tidak valid: {path}")
    return data


def _apply_env_overrides(settings: dict[str, Any]) -> dict[str, Any]:
    env = os.environ
    if env.get("VOICEJOB_DB_PATH"):
        settings["paths"]["database"] = env["VOICEJOB_DB_PATH"]
    if env.get("VOICEJOB_PRODUCTS_DB_PATH"):
        settings["paths"]["products_database"] = env["VOICEJOB_PRODUCTS_DB_PATH"]
    if env.get("VOICEJOB_WHISPER_MODEL"):
        settings["speech"]["default_model"] = env["VOICEJOB_WHISPER_MODEL"]
    if env.get("VOICEJOB_WHISPER_DEVICE"):
        settings["speech"]["device"] = env["VOICEJOB_WHISPER_DEVICE"]
    if env.get("VOICEJOB_WHISPER_COMPUTE"):
        settings["speech"]["compute_type"] = env["VOICEJOB_WHISPER_COMPUTE"]
    if env.get("VOICEJOB_SCRAPER_RATE_LIMIT_SEC"):
        settings["scraper"]["rate_limit_sec"] = float(env["VOICEJOB_SCRAPER_RATE_LIMIT_SEC"])
    if env.get("VOICEJOB_SCRAPER_MAX_PAGES"):
        settings["scraper"]["max_pages_per_source"] = int(env["VOICEJOB_SCRAPER_MAX_PAGES"])
    return settings


@lru_cache(maxsize=1)
def load_settings() -> dict[str, Any]:
    """Mengembalikan konfigurasi aplikasi (cache)."""
    _load_dotenv()
    settings = _read_yaml(CONFIG_DIR / "settings.yaml")
    return _apply_env_overrides(settings)


@lru_cache(maxsize=1)
def load_weights() -> dict[str, Any]:
    """Mengembalikan konfigurasi bobot rekomendasi (cache)."""
    settings = load_settings()
    weights_path = PROJECT_ROOT / settings["recommendation"]["weights_file"]
    data = _read_yaml(weights_path)
    total = sum(data["weights"].values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"Total bobot harus 1.0, saat ini {total:.3f}")
    return data


def resolve_path(relative: str) -> Path:
    """Mengubah path relatif dari konfigurasi menjadi path absolut terhadap root proyek."""
    path = Path(relative)
    return path if path.is_absolute() else PROJECT_ROOT / path


def get_path(key: str) -> Path:
    """Mengambil path dari bagian paths di settings.yaml dan memastikan foldernya ada."""
    settings = load_settings()
    path = resolve_path(settings["paths"][key])
    target_dir = path.parent if path.suffix else path
    target_dir.mkdir(parents=True, exist_ok=True)
    return path


def get_log_level() -> str:
    return os.environ.get("VOICEJOB_LOG_LEVEL", "INFO").upper()
