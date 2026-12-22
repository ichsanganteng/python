"""Tampilan rekomendasi produk di Streamlit pada mode offline dan live, serta halaman Katalog Produk."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from tests.test_data_mode_separation import catalog  # noqa: F401  (fixture)
from tests.test_live_products import FakeProvider, _product, _service

PAGES = Path(__file__).resolve().parents[1] / "app" / "pages"
SCRIPT = ("from app.components.job_detail import show_job_detail\n"
          "import streamlit as st\n"
          "st.session_state.setdefault('data_mode', {mode!r})\n"
          "show_job_detail({{'job_title': 'Software Engineer', 'required_skills': ['Docker'], 'job_description': 'Membangun API.'}})")


def test_offline_mode_shows_local_catalog_products(catalog):  # noqa: F811
    page = AppTest.from_string(SCRIPT.format(mode="offline")).run()
    assert not page.exception, [e.value for e in page.exception]
    texts = [t.value for t in page.text]
    assert "Laptop Katalog Lokal" in texts
    assert any("Dataset lokal aktif" in m.value for m in page.markdown)
    assert not page.button, "mode offline tidak menampilkan tombol coba ulang provider"
    assert any("Tautan pencarian manual" in s.value for s in page.subheader)


def test_live_mode_shows_provider_status_and_retry(catalog, tmp_path, monkeypatch):  # noqa: F811
    from app.components import state

    provider = FakeProvider(products=[_product("Laptop Live Provider", "https://live.example/laptop")])
    monkeypatch.setattr(state, "get_live_service", lambda: _service(tmp_path, provider))
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception, [e.value for e in page.exception]
    texts = [t.value for t in page.text]
    assert "Laptop Live Provider" in texts and "Laptop Katalog Lokal" not in texts
    assert any("Live data aktif" in m.value for m in page.markdown)
    labels = [m.label for m in page.metric]
    assert {"Status pengambilan", "Produk ditemukan", "Produk ditampilkan", "Waktu pengambilan"} <= set(labels)
    assert any("Sumber fake" in str(df.value.to_dict()) for df in page.dataframe)
    retry = next(b for b in page.button if "Coba ulang" in b.label)
    calls_before = provider.calls
    retry.click().run()
    assert not page.exception, [e.value for e in page.exception]
    assert provider.calls > calls_before, "tombol coba ulang harus memanggil provider lagi (mengabaikan cache)"


def test_live_mode_failure_message_and_offline_hint(catalog, tmp_path, monkeypatch):  # noqa: F811
    from app.components import state

    monkeypatch.setattr(state, "get_live_service",
                        lambda: _service(tmp_path, FakeProvider("down", status="failed", error="Gangguan jaringan: putus")))
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception, [e.value for e in page.exception]
    assert any("Sumber down" in e.value for e in page.error)
    assert any("mode offline" in e.value for e in page.error)
    assert "Laptop Katalog Lokal" not in [t.value for t in page.text]


def test_product_catalog_page_renders():
    page = AppTest.from_file(str(PAGES / "product_catalog.py"), default_timeout=120).run()
    assert not page.exception, [e.value for e in page.exception]
    assert any("Katalog offline" in s.value for s in page.subheader)
    assert any("Provider produk online" in s.value for s in page.subheader)
