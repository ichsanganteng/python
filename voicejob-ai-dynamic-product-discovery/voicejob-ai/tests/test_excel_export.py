"""Pengujian modul ekspor Excel: struktur workbook, tipe data numerik/tanggal/persen, nilai kosong, keamanan rumus."""
from __future__ import annotations

import io
from datetime import date, datetime

import pandas as pd
from openpyxl import load_workbook

from src.utils.excel_export import EMPTY_TEXT, SheetSpec, build_workbook, notes_frame, safe_sheet_name, summary_frame


def _wb(data: bytes):
    return load_workbook(io.BytesIO(data))


def test_workbook_structure_formats_and_empty_values():
    df = pd.DataFrame([
        {"Posisi": "Data Analyst", "Skor (%)": 93.8, "Gaji": 6_000_000, "Diposting": "2026-12-01",
         "Diambil": "2026-12-13T08:57:34+00:00", "Catatan": None, "Skill": ["SQL", "Excel"], "Rasio": 0.5},
        {"Posisi": "Admin", "Skor (%)": None, "Gaji": None, "Diposting": None, "Diambil": None, "Catatan": "=HYPERLINK(1)",
         "Skill": [], "Rasio": None},
    ])
    data = build_workbook("Uji", [SheetSpec("Data Uji", df, title="Judul", notes=["n1"], formats={
        "Skor (%)": "percent100", "Gaji": "idr", "Diposting": "date", "Diambil": "datetime", "Rasio": "percent"})],
        notes=notes_frame([("Posisi", "judul")], ["metode"]), exported_at=datetime(2026, 12, 18, 13, 0))
    wb = _wb(data)
    assert wb.sheetnames == ["Data Uji", "Catatan"]
    ws = wb["Data Uji"]
    assert ws["A1"].value == "Judul" and "Laporan: Uji" in ws["A2"].value and "18/12/2026 13:00 WIB" in ws["A3"].value
    header_row = next(r for r in range(1, 12) if ws.cell(row=r, column=1).value == "Posisi")
    assert ws.freeze_panes == f"A{header_row + 1}" and ws.auto_filter.ref.startswith(f"A{header_row}:")
    headers = [ws.cell(row=header_row, column=c).value for c in range(1, 9)]
    assert headers == ["Posisi", "Skor (%)", "Gaji", "Diposting", "Diambil", "Catatan", "Skill", "Rasio"]
    r1 = header_row + 1
    assert ws.cell(row=r1, column=2).value == 0.938 and ws.cell(row=r1, column=2).number_format == "0.00%"
    assert ws.cell(row=r1, column=3).value == 6_000_000 and ws.cell(row=r1, column=3).number_format == '"Rp"#,##0'
    assert ws.cell(row=r1, column=4).value == datetime(2026, 12, 1) and ws.cell(row=r1, column=4).number_format == "DD/MM/YYYY"
    assert ws.cell(row=r1, column=5).value == datetime(2026, 12, 13, 15, 57, 34)  # dikonversi ke WIB
    assert ws.cell(row=r1, column=6).value == EMPTY_TEXT and ws.cell(row=r1, column=7).value == "SQL, Excel"
    r2 = header_row + 2
    assert ws.cell(row=r2, column=2).value is None and ws.cell(row=r2, column=3).value is None  # angka kosong tetap kosong
    assert ws.cell(row=r2, column=6).value == "=HYPERLINK(1)" and ws.cell(row=r2, column=6).data_type == "s"
    assert ws.column_dimensions["A"].width >= 12
    notes = wb["Catatan"]
    assert any("Nilai kosong" in str(c.value) for row in notes.iter_rows() for c in row)


def test_empty_frame_and_sheet_names():
    data = build_workbook("Kosong", [SheetSpec("Riwayat/evaluasi: 2026?", pd.DataFrame()),
                                      SheetSpec("Riwayat/evaluasi: 2026?", summary_frame([("a", 1), ("b", None)]))])
    wb = _wb(data)
    assert wb.sheetnames[0] == "Riwayat-evaluasi- 2026-" and wb.sheetnames[1].endswith("(2)")
    assert safe_sheet_name("x" * 40) == "x" * 31
    ws = wb[wb.sheetnames[1]]
    values = [c.value for row in ws.iter_rows() for c in row if c.value is not None]
    assert 1 in values and "b" in values  # angka kosong pada kolom numerik dibiarkan kosong, bukan diisi nol
