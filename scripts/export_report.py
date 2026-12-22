"""Mengekspor dokumen Markdown proyek (laporan Bab 1-5, UAT_Report, proposal) ke DOCX dengan format skripsi.

Format: kertas A4, Times New Roman 12 pt, spasi 1,5, margin 4-3-3-3 cm (kiri-atas-kanan-bawah; sesuaikan
bila pedoman prodi berbeda, lihat --margin). Placeholder `[PLACEHOLDER ...]` disorot kuning agar mudah dicari.
Konversi ke PDF: buka DOCX di Microsoft Word lalu "Save as PDF", atau jalankan dengan --pdf bila Word terpasang
(memakai paket docx2pdf; pasang dengan: pip install docx2pdf).

Contoh:
    python scripts/export_report.py --input docs/report/laporan_bab1-5.md --output docs/report/Kelompok_XX_Laporan_AI.docx
    python scripts/export_report.py --input docs/uat/uat_instrument.md --output docs/uat/UAT_Report.docx --pdf
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
FONT = "Times New Roman"
INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\[PLACEHOLDER[^\]]*\]|\*[^*]+\*)")


def _set_base_style(doc: Document, margin_cm: tuple[float, float, float, float]) -> None:
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    left, top, right, bottom = margin_cm
    section.left_margin, section.top_margin = Cm(left), Cm(top)
    section.right_margin, section.bottom_margin = Cm(right), Cm(bottom)
    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(12)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(6)
    for level in range(1, 4):
        style = doc.styles[f"Heading {level}"]
        style.font.name = FONT
        style.font.size = Pt({1: 14, 2: 12, 3: 12}[level])
        style.font.bold = True
        style.font.color.rgb = None
        style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        style.paragraph_format.space_before = Pt(12)
        style.paragraph_format.line_spacing = 1.5


def _add_inline(paragraph, text: str) -> None:
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            paragraph.add_run(text[pos:m.start()])
        token = m.group(0)
        if token.startswith("**"):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif token.startswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(10.5)
        elif token.startswith("[PLACEHOLDER"):
            run = paragraph.add_run(token)
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        else:
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        pos = m.end()
    if pos < len(text):
        paragraph.add_run(text[pos:])


def _table_borders(table) -> None:
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def _flush_table(doc: Document, rows: list[list[str]]) -> None:
    rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c.strip()) for c in r)]
    if not rows:
        return
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    _table_borders(table)
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = table.cell(i, j)
            cell.text = ""
            para = cell.paragraphs[0]
            para.paragraph_format.line_spacing = 1.0
            para.paragraph_format.space_after = Pt(0)
            _add_inline(para, row[j].strip() if j < len(row) else "")
            for run in para.runs:
                run.font.size = Pt(10)
                if i == 0:
                    run.bold = True
    doc.add_paragraph()


def convert(md_path: Path, out_path: Path, margin_cm: tuple[float, float, float, float]) -> Path:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    doc = Document()
    _set_base_style(doc, margin_cm)
    table_rows: list[list[str]] = []
    in_code = False
    code_buf: list[str] = []
    for raw in lines:
        line = raw.rstrip()
        if line.startswith("```"):
            if in_code:
                para = doc.add_paragraph()
                run = para.add_run("\n".join(code_buf))
                run.font.name = "Consolas"
                run.font.size = Pt(9.5)
                para.paragraph_format.line_spacing = 1.0
                code_buf = []
            in_code = not in_code
            continue
        if in_code:
            code_buf.append(line)
            continue
        if line.startswith("|"):
            table_rows.append([c for c in line.strip().strip("|").split("|")])
            continue
        if table_rows:
            _flush_table(doc, table_rows)
            table_rows = []
        if not line.strip():
            continue
        if line.startswith("---"):
            doc.add_page_break()
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            level = len(m.group(1))
            heading = doc.add_heading(level=level)
            _add_inline(heading, m.group(2).strip())
            if level == 1:
                heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
            continue
        m = re.match(r"^\s*[-*]\s+(.*)", line)
        if m:
            para = doc.add_paragraph(style="List Bullet")
            _add_inline(para, m.group(1))
            continue
        m = re.match(r"^\s*(\d+)\.\s+(.*)", line)
        if m:
            para = doc.add_paragraph(style="List Number")
            _add_inline(para, m.group(2))
            continue
        if line.startswith(">"):
            para = doc.add_paragraph()
            para.paragraph_format.left_indent = Cm(1)
            _add_inline(para, line.lstrip("> ").strip())
            for run in para.runs:
                run.italic = True
            continue
        para = doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        _add_inline(para, line.strip())
    if table_rows:
        _flush_table(doc, table_rows)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Ekspor Markdown -> DOCX format skripsi")
    parser.add_argument("--input", default="docs/report/laporan_bab1-5.md")
    parser.add_argument("--output", default="docs/report/Kelompok_XX_Laporan_AI.docx")
    parser.add_argument("--margin", default="4,3,3,3", help="kiri,atas,kanan,bawah dalam cm (default 4,3,3,3)")
    parser.add_argument("--pdf", action="store_true", help="Konversi juga ke PDF (butuh Microsoft Word + paket docx2pdf)")
    args = parser.parse_args()
    margin = tuple(float(x) for x in args.margin.split(","))
    if len(margin) != 4:
        parser.error("--margin harus 4 angka: kiri,atas,kanan,bawah")
    md_path = (ROOT / args.input) if not Path(args.input).is_absolute() else Path(args.input)
    out_path = (ROOT / args.output) if not Path(args.output).is_absolute() else Path(args.output)
    convert(md_path, out_path, margin)  # type: ignore[arg-type]
    text = md_path.read_text(encoding="utf-8")
    n_ph = len(re.findall(r"\[PLACEHOLDER", text))
    print(f"DOCX dibuat: {out_path}")
    if n_ph:
        print(f"[PERINGATAN] Masih ada {n_ph} placeholder yang disorot kuning; isi dengan data aktual sebelum dikumpulkan.")
    if args.pdf:
        try:
            from docx2pdf import convert as to_pdf

            pdf_path = out_path.with_suffix(".pdf")
            to_pdf(str(out_path), str(pdf_path))
            print(f"PDF dibuat: {pdf_path}")
        except ImportError:
            print("[INFO] Paket docx2pdf belum terpasang (pip install docx2pdf) atau Word tidak tersedia; "
                  "buka DOCX di Word lalu Save as PDF.")
        except Exception as exc:  # Word tidak terpasang / COM gagal
            print(f"[INFO] Konversi PDF gagal ({exc.__class__.__name__}); buka DOCX di Word lalu Save as PDF.")
    sys.exit(0)


if __name__ == "__main__":
    main()
