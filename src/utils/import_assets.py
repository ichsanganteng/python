"""Aset pendukung halaman Admin Data: penyimpanan file unggahan, template CSV/XLSX, dan paket backup unduhan."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from pathlib import Path

from src.config import PROJECT_ROOT, get_path
from src.utils.datasets import MAX_UPLOAD_BYTES

TEMPLATE_DIR = PROJECT_ROOT / "data" / "import" / "templates"
ALLOWED_UPLOAD_SUFFIXES = (".csv", ".xlsx", ".json", ".jsonl")


def safe_file_name(name: str) -> str:
    base = Path(name).name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "dataset"
    return base[:120]


def save_upload(data: bytes, original_name: str, kind: str) -> Path:
    """Simpan sumber unggahan di folder impor sesuai jenis dataset."""
    from src.database.role_import import FORMATS

    if kind not in ("jobs", "products", *FORMATS):
        raise ValueError("Jenis dataset tidak tersedia.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Ukuran file melebihi batas 25 MB.")
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise ValueError(f"Format {suffix or '(tanpa ekstensi)'} tidak didukung. Gunakan CSV, XLSX, JSON, atau JSONL.")
    import_dir = get_path("import_dir")
    directory = import_dir / kind if kind in {"jobs", "products"} else import_dir / "master" / kind
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    target = directory / f"{stamp}_{safe_file_name(Path(original_name).stem)}{suffix}"
    target.write_bytes(data)
    return target


def template_rows(kind: str) -> tuple[list[str], list[list[str]]]:
    """Header dan baris contoh dari template CSV proyek (sumber kebenaran: data/import/templates)."""
    if kind not in {"jobs", "products"}:
        from src.database.role_import import FORMATS

        spec = FORMATS[kind]
        return list(spec.columns), [list(spec.example)]
    path = TEMPLATE_DIR / f"{kind}_template.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = list(csv.reader(fh))
    return reader[0], reader[1:]


def template_csv_bytes(kind: str) -> bytes:
    header, rows = template_rows(kind)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def template_xlsx_bytes(kind: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    header, rows = template_rows(kind)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "data"
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")
    for index, name in enumerate(header, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = max(14, min(40, len(name) + 4))
    sheet.freeze_panes = "A2"
    notes = workbook.create_sheet("petunjuk")
    guides = {"jobs": ("job_title, job_url", "docs/JOB_DATA_SCHEMA.md"),
              "products": ("product_name, product_url", "docs/PRODUCT_DATA_SCHEMA.md")}
    if kind in guides:
        required, guide = guides[kind]
    else:
        from src.database.role_import import FORMATS

        required, guide = ", ".join(FORMATS[kind].required), "docs/JOB_HARDWARE.md"
    for line in (
        f"Template dataset {kind} VoiceJob AI. Baris contoh hanya ilustrasi format; ganti dengan data asli.",
        f"Lembar 'data' dibaca saat impor (baris 1 = header). Kolom wajib: {required}.",
        f"Format tiap kolom ada di {guide}.",
    ):
        notes.append([line])
    notes.column_dimensions["A"].width = 110
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def backup_file_for_download(kind: str) -> tuple[Path, bytes]:
    """Buat cadangan konsisten lalu kembalikan (path, bytes) untuk tombol unduh."""
    from src.database.maintenance import backup_sqlite

    db_path = get_path("database" if kind == "jobs" else "products_database")
    path = backup_sqlite(db_path, get_path("backup_dir"), prefix=f"{db_path.stem}_download")
    return path, path.read_bytes()
