"""Tampilan rekomendasi produk di Streamlit pada mode offline dan live, serta halaman Katalog Produk."""
from __future__ import annotations

from pathlib import Path

import pytest
import requests
from streamlit.testing.v1 import AppTest

from src.products.normalization import product_image_url, product_listing_url
from tests.test_data_mode_separation import catalog  # noqa: F401  (fixture)
from tests.test_live_products import FakeProvider, _product, _service

PAGES = Path(__file__).resolve().parents[1] / "app" / "pages"
SCRIPT = ("from app.components.job_detail import show_job_detail\n"
          "import streamlit as st\n"
          "st.session_state.setdefault('data_mode', {mode!r})\n"
          "show_job_detail({{'job_title': 'Software Engineer', 'required_skills': ['Docker'], 'job_description': 'Membangun API.'}})")


def test_offline_mode_shows_local_catalog_products(catalog):  # noqa: F811
    page = AppTest.from_string(SCRIPT.format(mode="offline"), default_timeout=30).run()
    assert not page.exception, [e.value for e in page.exception]
    texts = [t.value for t in page.text]
    assert "Laptop Katalog Lokal" in texts
    assert any("Dataset lokal aktif" in m.value for m in page.markdown)
    assert not page.button, "mode offline tidak menampilkan tombol coba ulang provider"
    assert any("Tautan pencarian manual" in s.value for s in page.subheader)
    links = [link.proto.url for link in page.get("link_button") if link.proto.label == "Buka listing asli"]
    assert links == ["https://katalog.test/laptop"]
    assert any(caption.value == "Gambar tidak tersedia" for caption in page.caption)
    assert any(item.value == "**Partial Match**" for item in page.markdown)


def test_live_mode_shows_provider_status_and_retry(catalog, tmp_path, monkeypatch):  # noqa: F811
    from app.components import state

    provider = FakeProvider(products=[_product("Laptop Live Provider", "https://live.example/laptop")])
    monkeypatch.setattr(state, "get_live_service", lambda: _service(tmp_path, provider))
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception, [e.value for e in page.exception]
    texts = [t.value for t in page.text]
    assert "Laptop Live Provider" in texts and "Laptop Katalog Lokal" in texts
    assert {"Katalog Lokal (SQLite)", "Hasil provider online"} <= {s.value for s in page.subheader}
    assert any("MODE LIVE" in m.value for m in page.markdown)
    assert [link.proto.url for link in page.get("link_button") if link.proto.label == "Buka listing asli"] == [
        "https://katalog.test/laptop", "https://live.example/laptop",
    ]
    assert any("https://img.example/x.jpg" in frame.proto.srcdoc for frame in page.get("iframe"))
    assert any(caption.value == "Spesifikasi listing tidak tersedia." for caption in page.caption)
    labels = [m.label for m in page.metric]
    assert {"Status pengambilan", "Produk ditemukan", "Produk ditampilkan", "Waktu pengambilan"} <= set(labels)
    assert any("Sumber fake" in str(df.value.to_dict()) for df in page.dataframe)
    retry = next(b for b in page.button if "Coba ulang" in b.label)
    calls_before = provider.calls
    retry.click().run()
    assert not page.exception, [e.value for e in page.exception]
    assert provider.calls > calls_before, "tombol coba ulang harus memanggil provider lagi (mengabaikan cache)"


def test_live_mode_failure_message_and_local_catalog(catalog, tmp_path, monkeypatch):  # noqa: F811
    from app.components import state

    monkeypatch.setattr(state, "get_live_service",
                        lambda: _service(tmp_path, FakeProvider("down", status="failed", error="Gangguan jaringan: putus")))
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception, [e.value for e in page.exception]
    assert any("Sumber down" in e.value for e in page.error)
    assert any("Coba ulang".casefold() in e.value.casefold() for e in page.error)
    assert "Laptop Katalog Lokal" in [t.value for t in page.text]
    assert [link.proto.url for link in page.get("link_button") if link.proto.label == "Buka listing asli"] == [
        "https://katalog.test/laptop",
    ]


def test_empty_live_search_keeps_job_requirements(catalog, tmp_path, monkeypatch):
    from app.components import state

    monkeypatch.setattr(state, "get_live_service", lambda: _service(tmp_path, FakeProvider("empty")))
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception
    assert {"**MINIMUM**", "**STANDARD**"} <= {m.value for m in page.markdown}
    assert any("belum menghasilkan listing produk yang cocok" in banner.value for banner in page.info)
    assert "Laptop Katalog Lokal" in [t.value for t in page.text]


@pytest.mark.parametrize("failure", ["403", "timeout", "missing_key", "corrupt_cache"])
def test_live_keeps_both_sources_if_first_provider_unavailable(catalog, tmp_path, monkeypatch, failure):
    from app.components import state

    response = requests.Response()
    response.status_code = 403
    if failure == "403":
        first = FakeProvider("first", raise_exc=requests.HTTPError(response=response))
    elif failure == "timeout":
        first = FakeProvider("first", raise_exc=requests.Timeout())
    else:
        first = FakeProvider("first", configured=False)
    second = FakeProvider("second", products=[_product("Laptop Provider Kedua", "https://second.test/laptop")])
    service = _service(tmp_path, first, second)
    if failure == "corrupt_cache":
        service.cache.path.write_bytes(b"invalid database")
    monkeypatch.setattr(state, "get_live_service", lambda: service)
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception
    assert {"Laptop Katalog Lokal", "Laptop Provider Kedua"} <= {t.value for t in page.text}
    assert first.calls == (1 if failure in {"403", "timeout"} else 0)
    assert second.calls > 0


def test_live_deduplicates_the_same_listing_across_sources(catalog, tmp_path, monkeypatch):
    from app.components import state

    provider = FakeProvider(products=[_product("Laptop Provider", "https://katalog.test/laptop?utm_source=feed")])
    service = _service(tmp_path, provider)
    monkeypatch.setattr(state, "get_live_service", lambda: service)
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception
    assert [link.proto.url for link in page.get("link_button") if link.proto.label == "Buka listing asli"] == [
        "https://katalog.test/laptop",
    ]
    assert any("listing online juga tersedia" in caption.value for caption in page.caption)


def test_live_without_configured_providers_keeps_local_catalog(catalog, tmp_path, monkeypatch):
    from app.components import state

    provider = FakeProvider("no_key", configured=False)
    service = _service(tmp_path, provider)
    monkeypatch.setattr(state, "get_live_service", lambda: service)
    page = AppTest.from_string(SCRIPT.format(mode="live")).run()
    assert not page.exception and provider.calls == 0
    assert "Laptop Katalog Lokal" in [t.value for t in page.text]
    assert any(metric.value == "Tanpa provider" for metric in page.metric)


def test_tokopedia_listing_link_keeps_path_and_query():
    original = "https://www.tokopedia.com/toko/perangkat-asli?extParam=source"
    assert product_listing_url(original, tokopedia=True) == original
    for url in ("https://www.tokopedia.com", "https://www.tokopedia.com/toko", "https://www.tokopedia.com/search?q=laptop",
                "https://www.tokopedia.com/p/komputer", "javascript:alert(1)", "https://shop.test/toko/perangkat", None):
        assert product_listing_url(url, tokopedia=True) is None
    assert product_image_url("https://img.tokopedia.example/item.jpeg?x-expires=1700000000") is None


def test_product_catalog_page_renders():
    page = AppTest.from_file(str(PAGES / "product_catalog.py"), default_timeout=120).run()
    assert not page.exception, [e.value for e in page.exception]
    assert any("Katalog offline" in s.value for s in page.subheader)
    assert any("Provider produk online" in s.value for s in page.subheader)


def test_live_catalog_page_keeps_local_search_visible(catalog):
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(catalog)) as db, db:
        db.execute("UPDATE products SET category = NULL")
    page = AppTest.from_file(str(PAGES / "product_catalog.py"), default_timeout=120)
    page.session_state["data_mode"] = "live"
    page.run()
    assert not page.exception
    assert {"offline_catalog_query", "live_catalog_query"} <= {field.key for field in page.text_input}
    assert any("Laptop Katalog Lokal" in str(frame.value) for frame in page.dataframe)


def test_catalog_retains_online_search_when_local_filter_changes(catalog, tmp_path, monkeypatch):
    from app.components import state

    provider = FakeProvider(products=[_product("Laptop Live Provider", "https://live.example/laptop")])
    service = _service(tmp_path, provider)
    monkeypatch.setattr(state, "get_live_service", lambda: service)
    page = AppTest.from_file(str(PAGES / "product_catalog.py"), default_timeout=30)
    page.session_state["data_mode"] = "live"
    page.run()
    page.selectbox(key="live_catalog_root").select("laptop").run()
    page.text_input(key="live_catalog_query").set_value("laptop").run()
    next(button for button in page.button if button.label == "Cari produk live").click().run()
    assert not page.exception and provider.calls == 1
    assert any("Laptop Live Provider" in str(frame.value) for frame in page.dataframe)
    page.text_input(key="offline_catalog_query").set_value("Lokal").run()
    assert provider.calls == 1
    assert any("Laptop Live Provider" in str(frame.value) for frame in page.dataframe)
