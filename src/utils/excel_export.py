"""Ekspor Microsoft Excel (.xlsx) dengan openpyxl untuk laporan VoiceJob AI yang dibaca manusia.

Setiap workbook: judul laporan, waktu ekspor (WIB), header berformat, lebar kolom menyesuaikan, auto-filter,
freeze panes, format angka/persen/tanggal yang benar, nilai kosong berlabel, dan lembar "Catatan" berisi
penjelasan kolom serta metodologi. CSV tetap menjadi format data mentah; modul ini melengkapinya.
"""
from __future__ import annotations

import io
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable, Sequence

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.utils.time_utils import JAKARTA_TZ, to_jakarta

EMPTY_TEXT = "Tidak tersedia"
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14, color="1F4E79")
META_FONT = Font(italic=True, color="555555")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# Nama format -> number_format Excel. "percent100" = nilai sumber 0..100 (dibagi 100 saat ditulis).
NUMBER_FORMATS = {
    "int": "#,##0",
    "float": "0.000",
    "float1": "0.0",
    "float2": "0.00",
    "percent": "0.00%",
    "percent100": "0.00%",
    "idr": '"Rp"#,##0',
    "money": "#,##0",
    "ms": '#,##0" ms"',
    "sec": '0.00" s"',
    "date": "DD/MM/YYYY",
    "datetime": "DD/MM/YYYY HH:MM",
    "text": "@",
}
NUMERIC_FORMATS = {"int", "float", "float1", "float2", "percent", "percent100", "idr", "money", "ms", "sec"}


@dataclass
class SheetSpec:
    """Satu worksheet: nama, data (DataFrame / list of dict), judul, catatan, dan format per kolom."""

    name: str
    data: Any
    title: str | None = None
    notes: list[str] = field(default_factory=list)
    formats: dict[str, str] = field(default_factory=dict)
    freeze: bool = True
    autofilter: bool = True
    empty_text: str = EMPTY_TEXT
    wrap_columns: Sequence[str] = ()


def _now_wib() -> datetime:
    return datetime.now(JAKARTA_TZ)


def safe_sheet_name(name: str, used: set[str] | None = None) -> str:
    bad = '[]:*?/\\'
    clean = "".join("-" if ch in bad else ch for ch in str(name)).strip() or "Sheet"
    clean = clean[:31]
    if used is not None:
        base, i = clean, 2
        while clean in used:
            suffix = f" ({i})"
            clean = base[: 31 - len(suffix)] + suffix
            i += 1
        used.add(clean)
    return clean


def _to_frame(data: Any) -> pd.DataFrame:
    if isinstance(data, pd.DataFrame):
        return data.reset_index(drop=True)
    if data is None:
        return pd.DataFrame()
    return pd.DataFrame(list(data))


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if value is pd.NaT or (hasattr(pd, "isna") and not isinstance(value, (list, dict, str)) and pd.isna(value) is True):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(value, str) and value.strip() == ""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not (isinstance(value, float) and math.isnan(value))


def _coerce(value: Any, fmt: str | None, empty_text: str, numeric_col: bool) -> Any:
    """Mengubah nilai Python/pandas menjadi nilai sel Excel yang tipenya benar."""
    if _is_missing(value):
        return None if numeric_col else empty_text
    if hasattr(value, "item") and not isinstance(value, (list, dict, str, bytes)):  # numpy scalar
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, bool):
        return "Ya" if value else "Tidak"
    if fmt == "percent100" and _is_number(value):
        return float(value) / 100.0
    if fmt in ("date", "datetime"):
        if isinstance(value, pd.Timestamp):
            value = value.to_pydatetime()
        if isinstance(value, datetime):
            if value.tzinfo is not None:
                value = value.astimezone(JAKARTA_TZ).replace(tzinfo=None)
            return value.date() if fmt == "date" else value
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            if fmt == "date":
                try:
                    return date.fromisoformat(value.strip()[:10])
                except ValueError:
                    return value
            parsed = to_jakarta(value)
            return parsed.replace(tzinfo=None) if parsed else value
        return value
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(JAKARTA_TZ).replace(tzinfo=None)
    if isinstance(value, (list, tuple, set)):
        return ", ".join(str(v) for v in value) if value else empty_text
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    if _is_number(value):
        return value
    text = str(value)
    return text if text.strip() else empty_text


def _column_is_numeric(series: pd.Series, fmt: str | None) -> bool:
    if fmt in NUMERIC_FORMATS:
        return True
    if fmt in ("date", "datetime", "text"):
        return False
    values = [v for v in series.tolist() if not _is_missing(v)]
    return bool(values) and all(_is_number(v) for v in values)


def _write_sheet(ws, spec: SheetSpec, report_title: str, exported_at: datetime) -> None:
    df = _to_frame(spec.data)
    row = 1
    ws.cell(row=row, column=1, value=spec.title or spec.name).font = TITLE_FONT
    row += 1
    ws.cell(row=row, column=1, value=f"Laporan: {report_title}").font = META_FONT
    row += 1
    ws.cell(row=row, column=1, value=f"Diekspor: {exported_at:%d/%m/%Y %H:%M} WIB · {len(df)} baris data").font = META_FONT
    row += 1
    for note in spec.notes:
        ws.cell(row=row, column=1, value=note).font = META_FONT
        row += 1
    row += 1
    header_row = row
    if df.empty and not list(df.columns):
        ws.cell(row=header_row, column=1, value="Belum ada data untuk diekspor.").font = META_FONT
        return
    columns = [str(c) for c in df.columns]
    numeric_cols = {c: _column_is_numeric(df[orig], spec.formats.get(c)) for c, orig in zip(columns, df.columns)}
    for ci, col in enumerate(columns, start=1):
        cell = ws.cell(row=header_row, column=ci, value=col)
        cell.fill, cell.font, cell.border = HEADER_FILL, HEADER_FONT, BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    widths = {c: min(60, max(10, len(c) + 2)) for c in columns}
    wrap_cols = set(spec.wrap_columns)
    for ri, record in enumerate(df.itertuples(index=False, name=None), start=header_row + 1):
        for ci, (col, value) in enumerate(zip(columns, record), start=1):
            fmt = spec.formats.get(col)
            cell_value = _coerce(value, fmt, spec.empty_text, numeric_cols[col])
            cell = ws.cell(row=ri, column=ci, value=cell_value)
            if isinstance(cell_value, str) and cell_value.startswith(("=", "+", "-", "@")) and len(cell_value) > 1:
                cell.data_type = "s"  # teks dari data eksternal tidak boleh dieksekusi sebagai rumus
            if fmt in NUMBER_FORMATS and (fmt not in NUMERIC_FORMATS or _is_number(cell_value)):
                cell.number_format = NUMBER_FORMATS[fmt]
            elif fmt is None and isinstance(cell_value, datetime):
                cell.number_format = NUMBER_FORMATS["datetime"]
            elif fmt is None and isinstance(cell_value, date):
                cell.number_format = NUMBER_FORMATS["date"]
            elif fmt is None and isinstance(cell_value, float) and numeric_cols[col]:
                # Kolom int yang mengandung kosong menjadi float di pandas: bilangan bulat tetap tampil bulat.
                cell.number_format = ("#,##0" if cell_value.is_integer() else "0.000" if abs(cell_value) < 1000 else "#,##0.00")
            cell.border = BORDER
            if isinstance(cell_value, str):
                length = min(len(cell_value), 60)
                if len(cell_value) > 60 or col in wrap_cols:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                else:
                    cell.alignment = Alignment(vertical="top")
            else:
                cell.alignment = Alignment(vertical="top")
                length = len(f"{cell_value}") if cell_value is not None else 0
            if length + 2 > widths[col]:
                widths[col] = min(60, length + 2)
    for ci, col in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(ci)].width = widths[col]
    last_row = header_row + len(df)
    if spec.freeze:
        ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    if spec.autofilter and len(df) > 0:
        ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(columns))}{last_row}"


def notes_frame(column_notes: Iterable[tuple[str, str]], methodology: Iterable[str] = ()) -> pd.DataFrame:
    rows = [{"Kolom / Istilah": k, "Penjelasan": v} for k, v in column_notes]
    for i, line in enumerate(methodology, start=1):
        rows.append({"Kolom / Istilah": f"Metodologi {i}", "Penjelasan": line})
    rows.append({"Kolom / Istilah": "Nilai kosong", "Penjelasan": f"Teks kosong ditulis '{EMPTY_TEXT}'; angka yang tidak tersedia dibiarkan sebagai sel kosong (tidak diisi nol) agar perhitungan tetap benar."})
    rows.append({"Kolom / Istilah": "Zona waktu", "Penjelasan": "Seluruh waktu dalam Asia/Jakarta (WIB); tanggal berformat DD/MM/YYYY."})
    return pd.DataFrame(rows)


def summary_frame(items: Iterable[tuple[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame([{"Keterangan": k, "Nilai": v} for k, v in items])


def build_workbook(report_title: str, sheets: Sequence[SheetSpec], notes: pd.DataFrame | None = None,
                   exported_at: datetime | None = None) -> bytes:
    """Membangun workbook dan mengembalikan bytes .xlsx (siap untuk st.download_button atau ditulis ke file)."""
    exported_at = exported_at or _now_wib()
    wb = Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    for spec in sheets:
        ws = wb.create_sheet(safe_sheet_name(spec.name, used))
        _write_sheet(ws, spec, report_title, exported_at)
    if notes is not None:
        ws = wb.create_sheet(safe_sheet_name("Catatan", used))
        _write_sheet(ws, SheetSpec("Catatan", notes, title="Catatan kolom dan metodologi", autofilter=False,
                                   wrap_columns=("Penjelasan",)), report_title, exported_at)
    wb.properties.title = report_title
    wb.properties.creator = "VoiceJob AI"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_file_name(base: str, ext: str = "xlsx", when: datetime | None = None) -> str:
    when = when or _now_wib()
    return f"{base}_{when:%Y%m%d_%H%M}.{ext}"
