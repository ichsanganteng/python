"""Penyimpanan dataset mentah dan bersih ke CSV/JSON (data/raw, data/cleaned) dengan deduplikasi berbasis URL."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from src.config import get_path
from src.utils.logging_config import get_logger

logger = get_logger("scraper.exporter")

RAW_BASENAME = "jobs_raw"
CLEAN_BASENAME = "jobs_cleaned"


def _load_existing(path_json: Path) -> list[dict[str, Any]]:
    if not path_json.exists():
        return []
    try:
        with path_json.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        logger.warning("File %s rusak; dibuat ulang.", path_json.name)
        return []


def _merge_by_key(existing: list[dict[str, Any]], new: Iterable[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for rec in existing:
        k = rec.get(key)
        if k:
            merged[k] = rec
    for rec in new:
        k = rec.get(key)
        if k:
            merged[k] = rec  # record terbaru menimpa yang lama
    return list(merged.values())


def _write(records: list[dict[str, Any]], directory: Path, basename: str) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    path_json = directory / f"{basename}.json"
    path_csv = directory / f"{basename}.csv"
    with path_json.open("w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False, indent=1, default=str)
    df = pd.DataFrame(records)
    for col in df.columns:
        df[col] = df[col].apply(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
    df.to_csv(path_csv, index=False, encoding="utf-8-sig")
    return {"json": path_json, "csv": path_csv}


def save_raw(records: Iterable[dict[str, Any]], append: bool = True) -> dict[str, Path]:
    """Menyimpan record mentah ke data/raw/jobs_raw.{json,csv}."""
    directory = get_path("raw_dir")
    new = list(records)
    existing = _load_existing(directory / f"{RAW_BASENAME}.json") if append else []
    merged = _merge_by_key(existing, new, "job_url")
    paths = _write(merged, directory, RAW_BASENAME)
    logger.info("Dataset mentah disimpan: %d record (%d baru)", len(merged), len(new))
    return paths


def save_cleaned(records: Iterable[dict[str, Any]], append: bool = True) -> dict[str, Path]:
    """Menyimpan record bersih ke data/cleaned/jobs_cleaned.{json,csv}."""
    directory = get_path("cleaned_dir")
    new = list(records)
    existing = _load_existing(directory / f"{CLEAN_BASENAME}.json") if append else []
    merged = _merge_by_key(existing, new, "job_url")
    paths = _write(merged, directory, CLEAN_BASENAME)
    logger.info("Dataset bersih disimpan: %d record (%d baru)", len(merged), len(new))
    return paths


def load_cleaned() -> list[dict[str, Any]]:
    """Memuat dataset bersih (dipakai mode offline)."""
    return _load_existing(get_path("cleaned_dir") / f"{CLEAN_BASENAME}.json")


def load_raw() -> list[dict[str, Any]]:
    return _load_existing(get_path("raw_dir") / f"{RAW_BASENAME}.json")


def save_quality_report(report: dict[str, Any], name: str = "data_quality_report.json") -> Path:
    path = get_path("cleaned_dir") / name
    history = _load_existing(path) if path.exists() else []
    history.append(report)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(history, fh, ensure_ascii=False, indent=1, default=str)
    return path
