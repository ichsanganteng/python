"""Fitur Import XLSX/CSV lewat halaman Admin Data: alur UI, transaksi/rollback, riwayat, persistensi lintas proses, regresi."""
from __future__ import annotations

import csv
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.config import load_settings
from src.database.job_import import commit_jobs, import_jobs, prepare_jobs
from src.database.repository import Repository
from src.products.dataset_import import commit_products, import_products, prepare_products
from src.products.repository import ProductRepository
from src.products.service import recommend_for_job

ROOT = Path(__file__).resolve().parents[1]
PAGE = str(ROOT / "app" / "pages" / "admin_data.py")
PRODUCT_HEADER = ["product_name", "source_product_id", "marketplace", "category", "brand", "price", "currency",
                  "specifications", "product_url", "image_url", "scraped_at"]
JOB_HEADER = ["job_title", "company_name", "city", "province", "job_type", "required_skills", "salary_min", "salary_max",
              "currency", "job_description", "qualifications", "posted_date", "job_url"]


def _xlsx(path: Path, header: list[str], rows: list[list]) -> Path:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(header)
    for row in rows:
        ws.append(row)
    wb.save(path)
    return path


def _csv(path: Path, header: list[str], rows: list[list]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def _laptop_rows(n: int = 1, start: int = 0) -> list[list]:
    return [[f"Lenovo ThinkPad E14 Gen {i} Laptop Bisnis 16GB", f"TP-{i}", "Toko Uji", "laptop", "Lenovo", 13499000 + i, "IDR",
             "RAM: 16 GB; SSD: 512 GB", f"https://toko.test/thinkpad-{i}", f"https://toko.test/img-{i}.jpg",
             "2026-12-20T10:00:00+07:00"] for i in range(start, start + n)]


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """Arahkan seluruh path (database, backup, log impor, folder impor) ke folder sementara."""
    monkeypatch.setenv("VOICEJOB_DB_PATH", str(tmp_path / "voicejob.db"))
    monkeypatch.setenv("VOICEJOB_PRODUCTS_DB_PATH", str(tmp_path / "products.db"))
    monkeypatch.setenv("VOICEJOB_ADMIN_PASSWORD", "rahasia-tim")
    load_settings.cache_clear()
    settings = load_settings()
    for key, folder in (("backup_dir", "backups"), ("import_logs_dir", "logs_import"), ("import_dir", "import"), ("logs_dir", "logs")):
        settings["paths"][key] = str(tmp_path / folder)
    from app.components import state

    repo = Repository(db_path=tmp_path / "voicejob.db")
    monkeypatch.setattr(state, "get_repo", lambda: repo)
    yield tmp_path, repo
    load_settings.cache_clear()


def _run_import_via_ui(kind: str, file_path: Path, source: str = "tim_uji", *, update: bool = False) -> AppTest:
    server_dir = file_path.parent / "import"
    server_dir.mkdir(exist_ok=True)
    staged_path = server_dir / file_path.name
    if file_path.is_file():
        shutil.copyfile(file_path, staged_path)
    at = AppTest.from_file(PAGE, default_timeout=180).run()
    at.text_input(key="admin_password_input").set_value("rahasia-tim").run()
    assert not at.exception, [e.value for e in at.exception]
    at.text_input(key=f"{kind}_source").set_value(source)
    at.text_input(key=f"{kind}_path").set_value(str(staged_path))
    if update:
        at.checkbox(key=f"{kind}_update").check()
    at.button(key=f"{kind}_check").click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _confirm(at: AppTest, kind: str) -> AppTest:
    at.checkbox(key=f"{kind}_confirm").check().run()
    at.button(key=f"{kind}_commit").click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _count_in_new_process(db: Path, table: str) -> int:
    """Hitung baris dari proses Python terpisah: membuktikan data ada di file SQLite, bukan di memori aplikasi."""
    code = f"import sqlite3; print(sqlite3.connect(r'{db}').execute('select count(*) from {table}').fetchone()[0])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    return int(out.stdout.strip())


def test_catalog_filters_three_levels_and_keeps_legacy_search(isolated):
    tmp_path, _ = isolated
    load_settings()["paths"]["live_cache_dir"] = str(tmp_path / "live_cache")
    path = _csv(tmp_path / "product_taxonomy.csv", PRODUCT_HEADER, _laptop_rows() + [
        ["Network Switch", "NET1", "Toko Uji", "Security & Surveillance", "Brand A", 1000, "IDR", "",
         "https://toko.test/switch", "", "2026-12-20"],
        ["Smart Door Lock", "LOCK1", "Toko Uji", "Security & Surveillance", "Brand A", 1000, "IDR", "",
         "https://toko.test/lock", "", "2026-12-20"],
    ])
    assert import_products(path, source="tim_uji").inserted == 3
    catalog = AppTest.from_file(str(ROOT / "app" / "pages" / "product_catalog.py"), default_timeout=180).run()
    catalog.selectbox(key="offline_catalog_root").set_value("security_surveillance").run()
    catalog.selectbox(key="offline_catalog_security_surveillance").set_value("security_network_cyber").run()
    catalog.selectbox(key="offline_catalog_security_network_cyber").set_value("security_networking").run()
    assert not catalog.exception, [error.value for error in catalog.exception]
    rows, = [table.value for table in catalog.dataframe if "Produk" in table.value.columns]
    assert list(rows["Produk"]) == ["Network Switch"]
    catalog.selectbox(key="offline_catalog_root").set_value("laptop").run()
    rows, = [table.value for table in catalog.dataframe if "Produk" in table.value.columns]
    assert list(rows["Produk"]) == [_laptop_rows()[0][0]]


# --------------------------------------------------------------------------------------- alur UI produk (XLSX)
def test_ui_import_products_xlsx_preview_confirm_persist(isolated):
    tmp_path, repo = isolated
    xlsx = _xlsx(tmp_path / "produk.xlsx", PRODUCT_HEADER, _laptop_rows(3) + [
        ["Monitor Dell 24 inch", "M1", "Toko Uji", "monitor", "Dell", "gratis", "IDR", "", "https://toko.test/dell", "", ""]])
    at = _run_import_via_ui("products", xlsx)
    labels = {m.label: m.value for m in at.metric}
    assert labels["Baris dibaca"] == "4" and labels["Valid"] == "3" and labels["Ditolak validasi"] == "1"
    assert labels["Akan ditambahkan"] == "3" and labels["Akan diperbarui"] == "0"
    assert any("Preview" in m.value for m in at.markdown)
    assert not (tmp_path / "products.db").exists(), "tidak boleh menulis sebelum konfirmasi"
    at = _confirm(at, "products")
    assert any("Import selesai; sebagian" in w.value for w in at.warning)  # 1 baris ditolak -> partial
    summary = {m.label: m.value for m in at.metric}
    assert summary["Ditambahkan"] == "3" and summary["Total produk"] == "3"
    assert _count_in_new_process(tmp_path / "products.db", "products") == 3
    history = repo.fetch_import_history()
    assert len(history) == 1 and history[0]["data_type"] == "products" and history[0]["inserted"] == 3
    assert history[0]["channel"] == "ui" and history[0]["status"] == "partial" and history[0]["backup_path"] is None
    # integrasi rekomendasi: produk hasil impor dipakai modul rekomendasi offline
    result = recommend_for_job({"job_title": "Software Engineer", "required_skills": ["Docker"]}, "offline")
    assert result.status == "success" and result.cards[0].name.startswith("Lenovo ThinkPad")
    # impor ulang file yang sama: tidak menggandakan, katalog lama dicadangkan dulu
    at2 = _run_import_via_ui("products", xlsx, update=True)
    assert {m.label: m.value for m in at2.metric}["Akan diperbarui"] == "3"
    at2 = _confirm(at2, "products")
    summary2 = {m.label: m.value for m in at2.metric}
    assert summary2["Ditambahkan"] == "0" and summary2["Tidak berubah"] == "3" and summary2["Total produk"] == "3"
    assert any(p.name.startswith("products-") for p in (tmp_path / "backups").glob("*.db"))


# --------------------------------------------------------------------------------------- alur UI lowongan (CSV)
def test_ui_import_jobs_csv_flow_and_search_integration(isolated):
    tmp_path, repo = isolated
    csv_path = _csv(tmp_path / "lowongan.csv", JOB_HEADER, [
        ["IT Support Staff", "PT Uji", "Bandung", "Jawa Barat", "Full-time", "Troubleshooting; Mikrotik", 5000000, 7000000, "IDR",
         "Troubleshooting komputer dan jaringan kantor", "S1", "2026-12-15", "https://portal.test/loker/1"],
        ["Data Analyst", "PT Uji", "Jakarta", "DKI Jakarta", "Full-time", "SQL", 8000000, "", "IDR", "Dashboard", "S1",
         "2026-12-15", "https://portal.test/loker/2"],
        ["Rusak", "PT Uji", "Jakarta", "DKI Jakarta", "Full-time", "", "", "", "", "", "", "2026-12-15", "bukan-url"],
    ])
    at = _run_import_via_ui("jobs", csv_path, source="tim_b")
    labels = {m.label: m.value for m in at.metric}
    assert labels["Baris dibaca"] == "3" and labels["Valid"] == "2" and labels["Ditolak validasi"] == "1"
    assert repo.count_jobs() == 0
    at = _confirm(at, "jobs")
    summary = {m.label: m.value for m in at.metric}
    assert summary["Ditambahkan"] == "2" and summary["Total lowongan"] == "2"
    assert _count_in_new_process(tmp_path / "voicejob.db", "jobs") == 2
    assert any(p.name.startswith("voicejob_before_import") for p in (tmp_path / "backups").glob("*.db"))
    jobs = {j["job_url"]: j for j in repo.fetch_jobs()}
    assert jobs["https://portal.test/loker/1"]["data_mode"] == "offline"
    assert "tim_b" in {s["source_code"] for s in repo.list_sources()}
    # integrasi pencarian: pipeline offline menemukan lowongan hasil impor
    from src.pipeline.orchestrator import VoiceJobPipeline

    result = VoiceJobPipeline(repository=repo).run(text="Cari lowongan IT Support di Bandung", data_mode="offline")
    assert result.status == "success" and result.ranking.ranked[0].scored.job["job_url"] == "https://portal.test/loker/1"
    # integrasi rekomendasi produk dari lowongan hasil impor (kebutuhan terdeteksi dari deskripsi)
    from src.products.recommendation import job_needs

    assert {n.category for n in job_needs(result.ranking.ranked[0].scored.job)} >= {"laptop", "network"}


# --------------------------------------------------------------------------------------- validasi file di UI
def test_ui_rejects_missing_columns_empty_file_and_bad_path(isolated):
    tmp_path, _ = isolated
    wrong = _csv(tmp_path / "salah.csv", ["judul", "link"], [["a", "b"]])
    at = _run_import_via_ui("products", wrong)
    assert any("Kolom wajib tidak ada" in e.value for e in at.error)
    empty = _csv(tmp_path / "kosong.csv", PRODUCT_HEADER, [])
    at = _run_import_via_ui("products", empty)
    assert any("File kosong" in e.value for e in at.error)
    at = _run_import_via_ui("jobs", tmp_path / "tidak_ada.csv")
    assert any("File tidak ditemukan" in e.value for e in at.error)
    bad_source = _csv(tmp_path / "ok.csv", PRODUCT_HEADER, _laptop_rows(1))
    at = _run_import_via_ui("products", bad_source, source="Toko Uji!")
    assert any("Kode sumber" in e.value for e in at.error)
    assert not [b for b in at.button if b.key == "products_commit"], "tanpa rencana valid tidak ada tombol konfirmasi"


def test_ui_directs_product_file_to_product_import_tab(isolated):
    tmp_path, _ = isolated
    products = _csv(tmp_path / "produk.csv", PRODUCT_HEADER, _laptop_rows(1))
    page = _run_import_via_ui("jobs", products)
    assert any("Buka tab Import Produk" in error.value for error in page.error)
    assert not (tmp_path / "products.db").exists()


def test_ui_delete_history_keeps_main_data(isolated):
    tmp_path, repo = isolated
    at = _confirm(_run_import_via_ui("products", _csv(tmp_path / "p.csv", PRODUCT_HEADER, _laptop_rows(2))), "products")
    assert repo.fetch_import_history() and _count_in_new_process(tmp_path / "products.db", "products") == 2
    at.checkbox(key="history_delete_confirm").check().run()
    at.button(key="history_delete").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert repo.fetch_import_history() == []
    assert _count_in_new_process(tmp_path / "products.db", "products") == 2, "menghapus riwayat tidak boleh menghapus data utama"


def test_ui_password_gate(isolated, monkeypatch):
    monkeypatch.setenv("VOICEJOB_ADMIN_PASSWORD", "rahasia-tim")
    at = AppTest.from_file(PAGE, default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.text_input(key="admin_password_input") is not None
    assert not [b for b in at.button if b.key == "products_check"]
    at.text_input(key="admin_password_input").set_value("salah").run()
    assert any("Kata sandi salah" in e.value for e in at.error)
    at.text_input(key="admin_password_input").set_value("rahasia-tim").run()
    assert at.session_state["admin_credential"]
    assert [b for b in at.button if b.key == "products_check"]


def test_ui_templates_and_backup_download(isolated):
    tmp_path, repo = isolated
    at = AppTest.from_file(PAGE, default_timeout=120).run()
    at.text_input(key="admin_password_input").set_value("rahasia-tim").run()
    assert not at.exception, [e.value for e in at.exception]
    from src.utils.import_assets import template_csv_bytes, template_xlsx_bytes
    from src.utils.datasets import read_tabular

    xlsx = tmp_path / "t.xlsx"
    xlsx.write_bytes(template_xlsx_bytes("products"))
    rows = read_tabular(xlsx)
    assert rows and {"product_name", "product_url"} <= set(rows[0])
    assert template_csv_bytes("jobs").decode("utf-8-sig").splitlines()[0].startswith("job_title,")
    at.button(key="backup_prepare_jobs").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert [d for d in at.get("download_button") if d.key == "backup_download_jobs"]
    assert list((tmp_path / "backups").glob("voicejob_download_*.db"))


# --------------------------------------------------------------------------------------- transaksi dan rollback
def test_commit_jobs_rolls_back_entire_batch_on_failure(isolated, monkeypatch):
    tmp_path, repo = isolated
    repo.upsert_jobs([{"job_id": "kalibrr-old", "job_title": "Lama", "source": "kalibrr",
                       "job_url": "https://www.kalibrr.com/c/x/jobs/old", "posted_date": "2026-12-01"}])
    csv_path = _csv(tmp_path / "jobs.csv", JOB_HEADER, [
        ["Analis A", "PT", "Jakarta", "DKI Jakarta", "Full-time", "", 1, 2, "IDR", "", "", "2026-12-15", "https://portal.test/a"],
        ["Analis B", "PT", "Jakarta", "DKI Jakarta", "Full-time", "", 1, 2, "IDR", "", "", "2026-12-15", "https://portal.test/b"],
        ["Analis C", "PT", "Jakarta", "DKI Jakarta", "Full-time", "", 1, 2, "IDR", "", "", "2026-12-15", "https://portal.test/c"],
    ])
    plan = prepare_jobs(csv_path, source="tim_c", repo=repo)
    assert len(plan.cleaned) == 3
    from src.database import repository as repository_module

    original = repository_module._dumps
    calls = {"n": 0}

    def flaky(value):
        calls["n"] += 1
        if calls["n"] == 2:  # gagal di tengah batch
            raise RuntimeError("disk penuh (simulasi)")
        return original(value)

    monkeypatch.setattr(repository_module, "_dumps", flaky)
    report = commit_jobs(plan, repo=repo, channel="ui")
    monkeypatch.setattr(repository_module, "_dumps", original)
    assert report.status == "failed" and "disk penuh" in report.error_message
    assert report.inserted == 0 and repo.count_jobs() == 1, "tidak boleh ada baris setengah ter-import"
    assert "tim_c" not in {item["source_code"] for item in repo.list_sources()}
    assert repo.fetch_jobs()[0]["job_title"] == "Lama"
    assert repo.fetch_import_history()[0]["status"] == "failed" and repo.fetch_import_history()[0]["inserted"] == 0
    assert Path(report.backup).is_file(), "backup tetap dibuat sebelum transaksi"


def test_commit_products_rolls_back_on_failure(isolated, monkeypatch):
    tmp_path, repo = isolated
    first = import_products(_csv(tmp_path / "p1.csv", PRODUCT_HEADER, _laptop_rows(2)), source="toko", history_repo=repo)
    assert first.inserted == 2
    from src.products import importer

    original = importer.normalize_product
    calls = {"n": 0}

    def flaky(row):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("baris rusak (simulasi)")
        return original(row)

    monkeypatch.setattr(importer, "normalize_product", flaky)
    plan = prepare_products(_csv(tmp_path / "p2.csv", PRODUCT_HEADER, _laptop_rows(4, start=10)), source="toko")
    report = commit_products(plan, history_repo=repo, channel="ui")
    assert report.status == "failed" and report.inserted == 0
    assert _count_in_new_process(tmp_path / "products.db", "products") == 2
    history = repo.fetch_import_history()
    assert history[0]["status"] == "failed" and history[1]["status"] == "success"


# --------------------------------------------------------------------------------------- volume besar dan sebagian gagal
def test_large_import_and_partial_failure(isolated):
    tmp_path, repo = isolated
    rows = _laptop_rows(5000)
    rows.insert(100, ["Produk Tanpa URL", "X", "Toko Uji", "laptop", "", 1000, "IDR", "", "bukan url", "", ""])
    rows.insert(200, ["Monitor Harga Salah", "Y", "Toko Uji", "monitor", "", "mahal", "IDR", "", "https://toko.test/y", "", ""])
    big = _csv(tmp_path / "besar.csv", PRODUCT_HEADER, rows)
    started = time.perf_counter()
    report = import_products(big, source="toko_besar", history_repo=repo, channel="ui")
    elapsed = time.perf_counter() - started
    assert report.status == "partial" and report.inserted == 5000 and len(report.invalid) == 2
    assert report.total_products_after == 5000
    assert elapsed < 120, f"impor 5.000 baris terlalu lama: {elapsed:.1f}s"
    assert _count_in_new_process(tmp_path / "products.db", "products") == 5000
    assert ProductRepository(tmp_path / "products.db").for_categories({"laptop"})[0]["currency"] == "IDR"
    with pytest.raises(ValueError, match="batas sekali impor"):
        prepare_products(big, source="toko_besar", max_rows=1000)


def test_cli_wrappers_import_xlsx_and_record_history(isolated):
    tmp_path, repo = isolated
    xlsx = _xlsx(tmp_path / "jobs.xlsx", JOB_HEADER, [
        ["Programmer", "PT X", "Bandung", "Jawa Barat", "Full-time", "Python", 7000000, 9000000, "IDR", "Python", "S1",
         "2026-12-15", "https://portal.test/x"]])
    report = import_jobs(xlsx, source="tim_x", repo=repo)
    assert report.inserted == 1 and report.status == "success" and repo.fetch_import_history()[0]["channel"] == "cli"
    dry = import_jobs(xlsx, source="tim_x", repo=repo, dry_run=True)
    assert dry.dry_run and repo.count_jobs() == 1 and len(repo.fetch_import_history()) == 1


def test_skip_existing_jobs_and_products_without_update_mode(isolated):
    tmp_path, repo = isolated
    job_path = _csv(tmp_path / "jobs.csv", ["job_id", "job_title", "job_url"], [
        ["test-1", "Sales Executive", "https://portal.test/sales"],
    ])
    original = prepare_jobs(job_path, source="tim_uji", repo=repo)
    assert commit_jobs(original, repo=repo).inserted == 1
    _csv(job_path, ["job_id", "job_title", "job_url"], [
        ["test-1", "Sales Manager", "https://portal.test/sales-new"],
    ])
    plan = prepare_jobs(job_path, source="tim_uji", repo=repo)
    assert plan.will_update == 1
    assert commit_jobs(plan, repo=repo, update_existing=False).skipped_existing == 1
    assert repo.fetch_jobs()[0]["job_title"] == "Sales Executive"
    assert commit_jobs(plan, repo=repo, update_existing=True).updated == 1
    assert repo.fetch_jobs()[0]["job_title"] == "Sales Manager"

    product_path = _csv(tmp_path / "p.csv", PRODUCT_HEADER, _laptop_rows(1))
    assert commit_products(prepare_products(product_path, source="fixture")).inserted == 1
    changed = _laptop_rows(1)
    changed[0][5] = 9900000
    _csv(product_path, PRODUCT_HEADER, changed)
    plan = prepare_products(product_path, source="fixture")
    assert commit_products(plan, update_existing=False).skipped_existing == 1
    catalog = ProductRepository(tmp_path / "products.db")
    assert catalog.for_categories({"laptop"})[0]["price"] != 9900000
    assert commit_products(plan, update_existing=True).updated == 1
    assert catalog.for_categories({"laptop"})[0]["price"] == 9900000


# --------------------------------------------------------------------------------------- persistensi
def test_data_persists_without_import_ui_and_after_restart(isolated):
    tmp_path, repo = isolated
    _confirm(_run_import_via_ui("products", _csv(tmp_path / "p.csv", PRODUCT_HEADER, _laptop_rows(2))), "products")
    _confirm(_run_import_via_ui("jobs", _csv(tmp_path / "j.csv", JOB_HEADER, [
        ["Programmer", "PT X", "Bandung", "Jawa Barat", "Full-time", "Python", 7000000, 9000000, "IDR", "Python", "S1",
         "2026-12-15", "https://portal.test/x"]])), "jobs")
    # "restart": proses Python baru tanpa Streamlit dan tanpa halaman Import membaca file SQLite yang sama
    assert _count_in_new_process(tmp_path / "products.db", "products") == 2
    assert _count_in_new_process(tmp_path / "voicejob.db", "jobs") == 1
    # tanpa halaman Import (hanya modul inti): rekomendasi dan katalog membaca database yang sama
    assert len(ProductRepository(tmp_path / "products.db").for_categories({"laptop"})) == 2
    assert Repository(db_path=tmp_path / "voicejob.db").count_jobs() == 1
    # menghapus riwayat tidak menghapus data
    repo.delete_import_history()
    assert _count_in_new_process(tmp_path / "products.db", "products") == 2
    with closing(sqlite3.connect(tmp_path / "products.db")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with closing(sqlite3.connect(tmp_path / "voicejob.db")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_main_navigation_includes_admin_page():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "admin_data.py" in main and "Admin Data" in main
