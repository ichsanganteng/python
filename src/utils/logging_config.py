"""Konfigurasi logging terpusat. Log tidak boleh memuat isi audio, data pribadi, atau credential."""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from src.config import get_log_level, get_path

_CONFIGURED = False


def get_logger(name: str) -> logging.Logger:
    """Mengembalikan logger bernama dengan handler file (logs/app.log) dan konsol."""
    global _CONFIGURED
    if not _CONFIGURED:
        logs_dir = get_path("logs_dir")
        fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        root = logging.getLogger("voicejob")
        root.setLevel(get_log_level())
        if not root.handlers:
            file_handler = RotatingFileHandler(
                logs_dir / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(fmt)
            root.addHandler(file_handler)
            console = logging.StreamHandler(sys.stderr)
            console.setFormatter(fmt)
            console.setLevel(logging.WARNING)
            root.addHandler(console)
        _CONFIGURED = True
    return logging.getLogger(f"voicejob.{name}")
