"""Halaman Admin Data Management: impor dataset lowongan/produk (XLSX/CSV/JSON), riwayat impor, statistik, template, backup.

Alur impor: Unggah/pilih file -> Validasi -> Preview -> Konfirmasi -> Transaksi SQLite (backup otomatis) -> Ringkasan.
Data hasil impor ditulis langsung ke tabel utama (`jobs` di data/voicejob.db, `products` di data/products.db) dan
tidak pernah hanya disimpan di session state. Riwayat impor dicatat di tabel audit `import_history`.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from app.components.state import get_repo, init_state  # noqa: E402
from app.components.ui import hero, inject_css  # noqa: E402
from src.config import PROJECT_ROOT, get_path  # noqa: E402
from src.database.job_import import commit_jobs, prepare_jobs  # noqa: E402
from src.database.maintenance import database_report  # noqa: E402
from src.database.role_import import FORMATS, commit_master, prepare_master, prepare_master_rows  # noqa: E402
from src.database.roles import RoleRepository  # noqa: E402
from src.products.categories import load_categories, save_category, save_source_alias  # noqa: E402
from src.products.dataset_import import commit_products, prepare_products  # noqa: E402
from src.products.repository import ProductRepository  # noqa: E402
from src.utils.import_assets import (  # noqa: E402
    ALLOWED_UPLOAD_SUFFIXES, backup_file_for_download, save_upload, template_csv_bytes, template_xlsx_bytes,
)
from src.utils.time_utils import format_wib  # noqa: E402

inject_css()
init_state()
hero("Admin Data Management", "Impor dataset XLSX/CSV ke SQLite utama, riwayat impor, statistik database, template, dan cadangan.")

# ------------------------------------------------------------------ akses
password = os.environ.get("VOICEJOB_ADMIN_PASSWORD", "")
if not password.strip():
    st.warning("Akses admin dinonaktifkan. Konfigurasikan VOICEJOB_ADMIN_PASSWORD di server.")
    st.stop()
credential = sha256(password.encode()).digest()
if not compare_digest(st.session_state.get("admin_credential", b""), credential):
    entered = st.text_input("Kata sandi admin", type="password", key="admin_password_input")
    if entered and compare_digest(entered.encode(), password.encode()):
        st.session_state["admin_credential"] = credential
        st.rerun()
    if entered:
        st.error("Kata sandi salah.")
    st.stop()
if st.button("Keluar dari sesi admin"):
    admin_prefixes = ("admin_", "jobs_", "products_", "master_", "backup_", "history_delete", *FORMATS)
    for key in list(st.session_state):
        if key.startswith(admin_prefixes):
            del st.session_state[key]
    st.rerun()

repo = get_repo()
roles = RoleRepository(repo.db_path)
tab_jobs, tab_products, tab_categories, tab_roles, tab_history, tab_stats, tab_assets = st.tabs(
    ["Import Lowongan", "Import Produk", "Kategori Produk", "Master Jabatan", "Riwayat Import",
     "Statistik Database", "Template & Backup"])


def _resolve_file(kind: str, uploaded, typed_path: str) -> Path | None:
    if uploaded is not None:
        return save_upload(uploaded.getvalue(), uploaded.name, kind)
    typed = (typed_path or "").strip().strip('"')
    if not typed:
        return None
    root = get_path("import_dir").resolve()
    path = Path(typed)
    if not path.is_absolute():
        project_path = (PROJECT_ROOT / path).resolve()
        path = project_path if project_path.is_relative_to(root) else root / path
    path = path.resolve()
    if not path.is_relative_to(root):
        raise ValueError("Pilih file dari direktori impor server atau unggah dataset.")
    if not path.is_file():
        raise ValueError("File tidak ditemukan di direktori impor server.")
    if path.suffix.lower() not in ALLOWED_UPLOAD_SUFFIXES:
        raise ValueError(f"Format {path.suffix} tidak didukung. Gunakan CSV, XLSX, JSON, atau JSONL.")
    return path


def _import_section(kind: str) -> None:
    label = "lowongan" if kind == "jobs" else "produk"
    update_existing = st.checkbox("Perbarui data yang sudah ada", key=f"{kind}_update")
    table = "jobs (data/voicejob.db)" if kind == "jobs" else "products (data/products.db)"
    st.caption(f"Data {label} yang dikonfirmasi ditulis permanen ke tabel utama `{table}` dalam satu transaksi, "
               "setelah database dicadangkan otomatis ke `backups/`. Tidak ada data yang ditulis sebelum konfirmasi.")
    col1, col2 = st.columns([1, 2])
    source = col1.text_input("Kode sumber", value=st.session_state.get(f"{kind}_source", "tim"), key=f"{kind}_source",
                             help="Huruf kecil/angka/garis bawah, mis. tim_a, tokopedia, kampus. Menjadi kolom source / source_id.")
    uploaded = col2.file_uploader(f"Unggah file {label} (CSV, XLSX, JSON, JSONL; maks. 25 MB)",
                                  type=[s.strip(".") for s in ALLOWED_UPLOAD_SUFFIXES], key=f"{kind}_upload")
    typed_path = st.text_input(f"Atau path file di server (mis. data/import/{kind}/namafile.csv)", key=f"{kind}_path")
    b1, b2 = st.columns(2)
    if b1.button("1️⃣ Periksa & preview", key=f"{kind}_check", type="secondary", width="stretch"):
        st.session_state.pop(f"{kind}_confirm", None)
        st.session_state.pop(f"{kind}_report", None)
        st.session_state.pop(f"{kind}_plan", None)
        try:
            path = _resolve_file(kind, uploaded, typed_path)
            if path is None:
                st.error("Pilih file unggahan atau isi path file di server.")
            else:
                with st.spinner("Memvalidasi file…"):
                    if kind == "jobs":
                        plan = prepare_jobs(path, source=source, repo=repo)
                    else:
                        plan = prepare_products(path, source=source)
                st.session_state[f"{kind}_plan"] = plan
        except UnicodeError:
            st.error("Encoding file tidak didukung. Simpan CSV atau JSON sebagai UTF-8.")
        except ValueError as exc:
            st.session_state.pop(f"{kind}_plan", None)
            st.error(f"File tidak dapat diproses: {exc}")
        except Exception:  # file rusak / format tidak terbaca
            st.session_state.pop(f"{kind}_plan", None)
            st.error("Gagal membaca file. Periksa format dataset dan ketersediaan database.")
    if b2.button("Batalkan / bersihkan", key=f"{kind}_reset", width="stretch"):
        st.session_state.pop(f"{kind}_plan", None)
        st.session_state.pop(f"{kind}_report", None)

    plan = st.session_state.get(f"{kind}_plan")
    if plan is not None:
        st.markdown("**Hasil validasi**")
        st.caption(f"{Path(plan.file).name} · sumber {plan.source}")
        m = st.columns(6)
        m[0].metric("Baris dibaca", plan.read)
        m[1].metric("Valid", plan.valid if kind == "products" else len(plan.cleaned))
        m[2].metric("Ditolak validasi", len(plan.invalid))
        m[3].metric("Duplikat", plan.duplicates if kind == "jobs" else plan.duplicates_in_file)
        m[4].metric("Akan ditambahkan", plan.will_insert)
        m[5].metric("Akan diperbarui", plan.will_update if update_existing else 0)
        if not update_existing:
            st.caption(f"{plan.will_update} baris yang sudah ada akan dilewati.")
        if kind == "products" and plan.url_conflicts:
            st.caption(f"{plan.url_conflicts} baris memakai URL yang sudah tersimpan untuk ID produk lain.")
        if kind == "jobs" and plan.rejected_by_cleaner:
            st.caption(f"Ditolak cleaner (lokasi luar negeri, URL/judul kosong): {plan.rejected_by_cleaner}")
        if kind == "products":
            st.metric("Valid, belum terpetakan", plan.unmapped)
            if plan.unmapped:
                with st.expander("Preview baris valid yang belum terpetakan"):
                    st.dataframe(plan.preview_rows(unmapped_only=True), hide_index=True, width="stretch")
            with st.expander("Ringkasan hasil mapping"):
                st.dataframe([{"Kategori": plan.config.path_label(None if code == "tanpa_kategori" else code),
                               "Kode": code, "Jumlah": count} for code, count in plan.predicted_categories.items()],
                             hide_index=True, width="stretch")
        if plan.invalid:
            with st.expander(f"Baris ditolak ({len(plan.invalid)}) — perbaiki file lalu periksa ulang", expanded=False):
                rejected = [{"Baris file": i["row"], "Nama": i.get("job_title") or i.get("product_name"),
                             "URL": i.get("job_url") or i.get("product_url"), "Alasan": " · ".join(i["reasons"]),
                             **({"Kategori sumber": i.get("source_category"),
                                 "Subkategori sumber": i.get("source_subcategory")} if kind == "products" else {})}
                            for i in plan.invalid]
                st.dataframe(pd.DataFrame(rejected), width="stretch", hide_index=True)
        if plan.issues:
            with st.expander("Detail deduplikasi dan pembersihan"):
                st.dataframe(pd.DataFrame([{**item, "reasons": " · ".join(item["reasons"])}
                                           for item in plan.issues]), hide_index=True)
        preview = plan.preview_rows(50)
        st.markdown(f"**Preview {min(50, len(preview))} baris pertama yang lolos validasi** (dari "
                    f"{len(plan.cleaned) if kind == 'jobs' else len(plan.staged)})")
        if preview:
            st.dataframe(pd.DataFrame(preview), width="stretch", hide_index=True)
        else:
            st.warning("Tidak ada baris yang lolos validasi; tidak ada yang dapat diimpor.")
        confirmed = st.checkbox("Saya sudah memeriksa preview dan ingin menulis data ini ke database utama",
                                key=f"{kind}_confirm")
        if st.button("2️⃣ Konfirmasi import", key=f"{kind}_commit", type="primary", disabled=not confirmed or not preview):
            with st.status("Menulis ke database (backup → transaksi)…", expanded=False) as status:
                if kind == "jobs":
                    report = commit_jobs(plan, repo=repo, channel="ui", update_existing=update_existing)
                else:
                    report = commit_products(plan, history_repo=repo, channel="ui", update_existing=update_existing)
                status.update(label=f"Impor {report.status}", state="complete" if report.status != "failed" else "error")
            st.session_state[f"{kind}_report"] = report
            st.session_state.pop(f"{kind}_plan", None)
            st.rerun()

    report = st.session_state.get(f"{kind}_report")
    if report is not None:
        st.markdown("**Ringkasan hasil import**")
        if report.status == "failed":
            st.error("Impor gagal. Periksa ulang dataset dan lihat laporan impor di server.")
        elif report.status == "partial":
            st.warning("Import selesai; sebagian baris ditolak (lihat angka di bawah dan laporan JSON).")
        else:
            st.success("Import berhasil. Data tersimpan permanen di SQLite utama.")
        if kind == "jobs":
            duplicate = report.duplicates + report.duplicate_existing
            skipped = report.skipped_existing + report.duplicates
            failed = len(report.invalid) + sum(report.rejected_by_cleaner.values())
            total_label, total = "Total lowongan", report.total_jobs_after
        else:
            duplicate = report.duplicates_in_file + report.duplicate_url + report.skipped_existing + report.unchanged + report.updated
            skipped = report.duplicates_in_file + report.duplicate_url + report.skipped_existing + report.unchanged
            failed = len(report.invalid) + report.rejected_by_normalizer
            total_label, total = "Total produk", report.total_products_after
        if report.status == "failed":
            failed = report.read - skipped
        for column, (metric, value) in zip(st.columns(6), (
            ("Dibaca", report.read), ("Ditambahkan", report.inserted), ("Diperbarui", report.updated),
            ("Duplikat", duplicate), ("Dilewati", skipped), ("Gagal", failed),
        )):
            column.metric(metric, value)
        st.metric(total_label, total if total is not None else "-")
        if kind == "jobs":
            st.metric("Ditolak cleaner", sum(report.rejected_by_cleaner.values()))
        else:
            st.metric("Tidak berubah", report.unchanged)
            if report.status != "failed" and st.session_state.get("workspace_navigation"):
                st.page_link(Path(__file__).with_name("product_catalog.py"), label="Buka Katalog Produk",
                             icon=":material/shopping_cart:")
        if report.invalid or report.issues:
            with st.expander("Detail kesalahan per baris"):
                st.dataframe(pd.DataFrame([{**item, "reasons": " · ".join(item["reasons"])}
                                           for item in (*report.invalid, *report.issues)]), hide_index=True)
        backup_name = Path(report.backup).name if report.backup else '-'
        report_name = Path(report.report_path).name if report.report_path else '-'
        st.caption(f"Backup · `{backup_name}` | Laporan · `{report_name}` | Riwayat #{report.history_id or '-'}")


def _master_report(report) -> None:
    levels = {"success": st.success, "partial": st.warning, "failed": st.error}
    messages = {"success": "Data master tersimpan di SQLite.", "partial": "Impor selesai dengan baris yang ditolak.",
                "failed": "Impor master gagal."}
    levels[report.status](messages[report.status])
    for col, (label, value) in zip(st.columns(6), (
        ("Dibaca", report.read), ("Ditambahkan", report.inserted), ("Diperbarui", report.updated),
        ("Duplikat", report.duplicate), ("Dilewati", report.skipped), ("Gagal", report.failed),
    )):
        col.metric(label, value)
    if report.issues:
        st.dataframe(pd.DataFrame(report.issues), hide_index=True)
    if report.backup:
        st.caption(f"Cadangan · {Path(report.backup).name}")


def _master_import() -> None:
    kind = st.selectbox("Jenis data master", tuple(FORMATS), format_func=lambda value: FORMATS[value].label)
    update = st.checkbox("Perbarui data master yang sudah ada", key=f"{kind}_update")
    upload = st.file_uploader("Unggah data master CSV atau XLSX", type=["csv", "xlsx"], key=f"{kind}_upload")
    path_input = st.text_input("Path file master di server (opsional)", key=f"{kind}_path")
    plan_key, report_key = f"{kind}_master_plan", f"{kind}_master_report"
    if st.button("Periksa & preview master", key=f"{kind}_preview"):
        st.session_state.pop(plan_key, None)
        st.session_state.pop(report_key, None)
        st.session_state.pop(f"{kind}_master_confirm", None)
        try:
            path = _resolve_file(kind, upload, path_input)
            if path is None:
                raise ValueError("Pilih file atau masukkan path dataset.")
            st.session_state[plan_key] = prepare_master(roles, kind, path, update_existing=update)
        except UnicodeError:
            st.error("Encoding file master tidak didukung. Simpan CSV sebagai UTF-8.")
        except ValueError as exc:
            st.error(f"File master tidak dapat diproses. {exc}")
        except Exception:
            st.error("File master tidak dapat diproses. Periksa format dataset dan ketersediaan database.")
    plan = st.session_state.get(plan_key)
    if plan:
        st.caption(f"Preview {plan.file_name} · {len(plan.rows)} baris · {len(plan.issues)} ditolak.")
        st.caption("Baris existing dapat diperbarui." if plan.update_existing else "Baris existing akan dilewati.")
        if plan.preview:
            st.dataframe(pd.DataFrame(plan.preview[:50]), hide_index=True)
        if plan.issues:
            st.dataframe(pd.DataFrame(plan.issues), hide_index=True)
        confirmed = st.checkbox("Konfirmasi penulisan data master", key=f"{kind}_master_confirm")
        if st.button("Impor data master", key=f"{kind}_master_commit", disabled=not confirmed or not plan.preview):
            st.session_state[report_key] = commit_master(roles, plan)
            st.session_state.pop(plan_key)
            st.rerun()
    if report := st.session_state.get(report_key):
        _master_report(report)


def _master_editor() -> None:
    kind = st.selectbox("Kelola master", ("job_categories", "job_roles", "job_role_mappings"),
                        format_func=lambda value: FORMATS[value].label)
    spec = FORMATS[kind]
    key = spec.keys[0]
    records = {item[key]: item for item in roles.master_rows(kind)}
    selected = st.selectbox("Pilih data", ("", *records), key=f"{kind}_select",
                            format_func=lambda value: records[value].get("name", value) if value else "Tambah data")
    values = records.get(selected, {})
    with st.form(f"edit_{kind}_{selected}"):
        row = {}
        for column in spec.columns:
            value = values.get(column, spec.defaults.get(column, ""))
            if column == "active":
                row[column] = int(st.checkbox("Aktif", value=bool(value)))
            elif column in {"category_code", "role_code"}:
                linked = roles.master_rows("job_categories" if column == "category_code" else "job_roles")
                codes = {item["code"]: item["name"] for item in linked}
                choices = ("", *codes)
                row[column] = st.selectbox(column, choices, index=choices.index(value) if value in choices else 0,
                                           format_func=lambda code: codes.get(code, "Pilih dari master"))
            else:
                row[column] = st.text_input(column, value=str(value), disabled=bool(selected and column == key))
        if st.form_submit_button("Simpan perubahan master"):
            try:
                plan = prepare_master_rows(roles, kind, "Editor admin", [row], update_existing=True)
                if plan.issues:
                    st.error(plan.issues[0]["alasan"])
                else:
                    st.session_state["master_editor_report"] = commit_master(roles, plan)
                    st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    if report := st.session_state.get("master_editor_report"):
        _master_report(report)


with tab_jobs:
    _import_section("jobs")
with tab_products:
    _import_section("products")

with tab_categories:
    registry = load_categories()
    catalog = ProductRepository(get_path("products_database"))
    st.subheader("Hierarki kategori produk")
    st.dataframe(catalog.category_stats(), hide_index=True, width="stretch")
    st.caption("Kategori baru memakai kode tetap. Status nonaktif juga berlaku pada turunannya.")

    editable = [code for code, category in registry.categories.items() if not category.legacy]
    chosen = st.selectbox("Kategori yang akan dikelola", [None, *editable], key="products_tax_category",
                          format_func=lambda code: registry.path_label(code) if code else "Tambah kategori")
    definition = registry.get(chosen)
    excluded_parents = registry.descendants(chosen) if chosen else set()
    parents = [None, *(code for code in editable if code not in excluded_parents)]
    current_parent = definition.parent if definition else None
    with st.form(f"products_tax_form_{chosen}"):
        code = st.text_input("Kode kategori", value=chosen or "", disabled=chosen is not None)
        label = st.text_input("Label kategori", value=definition.label if definition else "")
        parent = st.selectbox("Induk", parents, index=parents.index(current_parent),
                              format_func=lambda code: registry.path_label(code) if code else "Kategori utama")
        active = st.checkbox("Aktif", value=definition.active if definition else True)
        terms = st.text_area("Istilah fungsi produk", value="\n".join(definition.name_terms) if definition else "",
                             help="Satu istilah per baris. Kosongkan untuk kategori yang berfungsi sebagai kelompok.")
        exclusions = st.text_area("Istilah pengecualian", value="\n".join(definition.exclude_terms) if definition else "",
                                  help="Satu istilah per baris.")
        if st.form_submit_button("Simpan kategori"):
            try:
                save_category(chosen or code.strip(), label=label, parent=parent, active=active,
                              terms=tuple(line.strip() for line in terms.splitlines() if line.strip()),
                              exclude_terms=tuple(line.strip() for line in exclusions.splitlines() if line.strip()),
                              create=chosen is None)
            except (ValueError, OSError, sqlite3.Error) as exc:
                st.error(str(exc))
            else:
                st.session_state["products_tax_notice"] = "Kategori disimpan."
                st.rerun()

    st.subheader("Alias kategori sumber")
    with st.expander("Alias bawaan pada definisi kategori"):
        st.dataframe([{"Alias": alias, "Kategori": registry.path_label(category.code), "Kode": category.code}
                      for category in registry.categories.values() for alias in category.aliases],
                     hide_index=True, width="stretch")
    st.dataframe([{"Alias": alias, "Tujuan": registry.path_label(target) if target else "Berdasarkan fungsi"}
                  for alias, target in sorted(registry.source_aliases.items())], hide_index=True, width="stretch")
    existing_alias = st.selectbox("Alias yang akan dikelola", [None, *sorted(registry.source_aliases)],
                                  key="products_tax_alias_choice",
                                  format_func=lambda alias: alias or "Tambah alias")
    targets = [None, *(code for code in registry.categories if registry.is_active(code))]
    current_target = registry.source_aliases.get(existing_alias or "")
    with st.form(f"products_tax_alias_form_{existing_alias}"):
        alias = st.text_input("Nama kategori atau subkategori dari sumber", value=existing_alias or "",
                              disabled=existing_alias is not None)
        target = st.selectbox("Kategori tujuan", targets, index=targets.index(current_target) if current_target in targets else 0,
                              format_func=lambda code: registry.path_label(code) if code else "Pulihkan bawaan / hapus alias kustom")
        if st.form_submit_button("Simpan alias"):
            try:
                save_source_alias(existing_alias or alias, target)
            except (ValueError, OSError, sqlite3.Error) as exc:
                st.error(str(exc))
            else:
                st.session_state["products_tax_notice"] = "Alias disimpan."
                st.rerun()
    if notice := st.session_state.pop("products_tax_notice", None):
        st.success(notice)

    st.subheader("Kategori sumber belum terpetakan")
    st.caption("Katalog offline")
    st.dataframe(catalog.unmapped_sources(), hide_index=True, width="stretch")
    if product_plan := st.session_state.get("products_plan"):
        st.caption("Preview impor produk saat ini")
        st.dataframe(product_plan.unmapped_rows(), hide_index=True, width="stretch")
    elif product_report := st.session_state.get("products_report"):
        st.caption("Hasil impor produk terakhir pada sesi ini")
        st.dataframe(product_report.unmapped_sources, hide_index=True, width="stretch")
with tab_roles:
    with st.expander("Impor file master", expanded=True):
        _master_import()
    with st.expander("Tambah, ubah atau nonaktifkan kategori dan jabatan"):
        _master_editor()

with tab_history:
    history = repo.fetch_import_history(limit=200)
    if history:
        frame = pd.DataFrame(history)
        frame["created_at"] = frame["created_at"].apply(format_wib)
        st.dataframe(frame[["import_id", "created_at", "data_type", "file_name", "source_code", "channel", "rows_read",
                            "rows_valid", "rows_invalid", "rows_duplicate", "inserted", "updated", "unchanged", "skipped",
                            "failed", "status", "backup_path", "message"]], width="stretch", hide_index=True)
    else:
        st.info("Belum ada riwayat impor.")
    st.caption("Riwayat adalah tabel audit `import_history`. Menghapusnya tidak menghapus lowongan/produk yang sudah diimpor.")
    confirm_delete = st.checkbox("Saya mengerti data utama tidak terpengaruh", key="history_delete_confirm")
    if st.button("Hapus semua riwayat import", key="history_delete", disabled=not confirm_delete):
        removed = repo.delete_import_history()
        st.success(f"{removed} baris riwayat dihapus. Data lowongan dan produk tidak berubah.")
        st.rerun()

with tab_stats:
    report = database_report()
    jobs_db, products_db = report["jobs_database"], report["products_database"]
    c = st.columns(4)
    c[0].metric("Lowongan (jobs)", jobs_db.get("tables", {}).get("jobs", 0) if jobs_db.get("exists") else 0)
    c[1].metric("Produk (products)", products_db.get("rows", 0) if products_db.get("exists") else 0)
    c[2].metric("voicejob.db", f"{(jobs_db.get('size_bytes') or 0) / 1_048_576:.2f} MB")
    c[3].metric("products.db", f"{(products_db.get('size_bytes') or 0) / 1_048_576:.2f} MB")
    left, right = st.columns(2)
    with left:
        st.markdown("**Lowongan per sumber**")
        st.dataframe(pd.DataFrame([{"Sumber": k, "Jumlah": v} for k, v in (jobs_db.get("jobs_by_source") or {}).items()]),
                     width="stretch", hide_index=True)
        st.markdown("**Lowongan per mode data**")
        st.dataframe(pd.DataFrame([{"Mode": k, "Jumlah": v} for k, v in (jobs_db.get("jobs_by_data_mode") or {}).items()]),
                     width="stretch", hide_index=True)
    with right:
        st.markdown("**Produk per kategori**")
        st.dataframe(pd.DataFrame([{"Kategori": k, "Jumlah": v} for k, v in (products_db.get("by_category") or {}).items()]),
                     width="stretch", hide_index=True)
        st.markdown("**Produk per sumber**")
        st.dataframe(pd.DataFrame([{"Sumber": k, "Jumlah": v} for k, v in (products_db.get("by_source") or {}).items()]),
                     width="stretch", hide_index=True)
    st.caption(f"Cadangan terbaru: {', '.join(b['file'] for b in report['backups'][:5]) or '-'}")
    st.text(f"Kategori pekerjaan · {jobs_db.get('tables', {}).get('job_categories', 0)}")
    st.text(f"Jabatan · {jobs_db.get('tables', {}).get('job_roles', 0)}")

with tab_assets:
    st.markdown("**Template dataset** (baris contoh hanya ilustrasi format; isi dengan data asli)")
    t = st.columns(4)
    t[0].download_button("Template lowongan (XLSX)", template_xlsx_bytes("jobs"), "jobs_template.xlsx",
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="tpl_jobs_xlsx")
    t[1].download_button("Template lowongan (CSV)", template_csv_bytes("jobs"), "jobs_template.csv", "text/csv", key="tpl_jobs_csv")
    t[2].download_button("Template produk (XLSX)", template_xlsx_bytes("products"), "products_template.xlsx",
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="tpl_products_xlsx")
    t[3].download_button("Template produk (CSV)", template_csv_bytes("products"), "products_template.csv", "text/csv",
                         key="tpl_products_csv")
    st.caption("Skema kolom: docs/JOB_DATA_SCHEMA.md dan docs/PRODUCT_DATA_SCHEMA.md.")
    template_kind = st.selectbox("Template data master", tuple(FORMATS),
                                 format_func=lambda value: FORMATS[value].label)
    for col, suffix, content, mime in (
        (t[0], "xlsx", template_xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        (t[1], "csv", template_csv_bytes, "text/csv"),
    ):
        col.download_button(f"Template master ({suffix.upper()})", content(template_kind),
                            f"{template_kind}_template.{suffix}", mime, key=f"tpl_master_{suffix}")
    st.divider()
    st.markdown("**Unduh cadangan database** (snapshot konsisten dibuat saat tombol ditekan dan disimpan juga di `backups/`)")
    b = st.columns(2)
    for col, kind, label in ((b[0], "jobs", "voicejob.db"), (b[1], "products", "products.db")):
        if col.button(f"Siapkan cadangan {label}", key=f"backup_prepare_{kind}"):
            path, data = backup_file_for_download(kind)
            st.session_state[f"backup_ready_{kind}"] = (path.name, data)
        ready = st.session_state.get(f"backup_ready_{kind}")
        if ready:
            col.download_button(f"Unduh {ready[0]} ({len(ready[1]) / 1_048_576:.1f} MB)", ready[1], ready[0],
                                "application/x-sqlite3", key=f"backup_download_{kind}")
    st.caption(f"Folder cadangan: `{get_path('backup_dir')}`. Jangan membagikan cadangan yang memuat data pribadi tanpa izin.")
