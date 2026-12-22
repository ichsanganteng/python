"""Pembaca dataset tabular anggota tim (CSV / JSON / JSONL / XLSX) menjadi daftar dict berisi string."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

SUPPORTED_SUFFIXES = {".csv", ".json", ".jsonl", ".xlsx"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_XLSX_UNCOMPRESSED = 100 * 1024 * 1024


def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and value != value:  # NaN
        return None
    if isinstance(value, str):
        value = value.strip()
        return value if value else None
    return value


def read_tabular(path: Path, *, max_bytes: int = MAX_UPLOAD_BYTES, max_rows: int = 100_000,
                 suffixes: set[str] | None = None) -> list[dict[str, Any]]:
    """Baca file dataset. Nilai kosong menjadi None; nama kolom dipangkas dan diubah ke huruf kecil."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"File dataset tidak ditemukan: {path}")
    suffix = path.suffix.lower()
    allowed = suffixes or SUPPORTED_SUFFIXES
    if suffix not in allowed:
        raise ValueError(f"Format {suffix} tidak didukung. Gunakan salah satu dari: {', '.join(sorted(allowed))}")
    if path.stat().st_size > max_bytes:
        raise ValueError(f"Ukuran file melebihi batas {max_bytes / 1_048_576:g} MB.")
    rows: list[dict[str, Any]] = []

    def append(raw: dict) -> None:
        if len(rows) >= max_rows:
            raise ValueError(f"File memuat lebih dari {max_rows} baris; batas sekali impor {max_rows}.")
        rows.append({str(k).strip().lower(): _clean(v) for k, v in raw.items() if k is not None})

    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            _validate_header(reader.fieldnames or [])
            for raw in reader:
                append(raw)
    elif suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            for key in ("jobs", "products", "data", "items", "rows"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON harus berupa daftar objek, atau objek dengan kunci jobs/products/data/items/rows.")
        for raw in data:
            if isinstance(raw, dict):
                append(raw)
    elif suffix == ".jsonl":
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                raw = json.loads(line)
                if isinstance(raw, dict):
                    append(raw)
    else:  # .xlsx
        from openpyxl import load_workbook

        try:
            with ZipFile(path) as archive:
                if sum(item.file_size for item in archive.infolist()) > MAX_XLSX_UNCOMPRESSED:
                    raise ValueError("Ukuran XLSX setelah dekompresi melebihi 100 MB.")
        except BadZipFile as exc:
            raise ValueError("File XLSX tidak dapat dibaca.") from exc
        workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
        try:
            sheet = workbook.worksheets[0]
            if (sheet.max_column or 0) > 256:
                raise ValueError("File XLSX melebihi 256 kolom.")
            data_rows = sheet.values
            header = list(next(data_rows, ()))
            _validate_header(header)
            for values in data_rows:
                append(dict(zip(header, (str(value) if value is not None else None for value in values))))
            while rows and all(value is None for value in rows[-1].values()):
                rows.pop()
        finally:
            workbook.close()
    return rows


def _validate_header(header: list) -> None:
    names = [str(value).strip().lower() for value in header if value is not None and str(value).strip()]
    if len(set(names)) != len(names):
        raise ValueError("Nama kolom duplikat pada header.")
