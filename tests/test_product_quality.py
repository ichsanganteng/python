"""Validasi field produk, deduplikasi, dan pemeringkatan produk live."""
from __future__ import annotations

from src.products.quality import (
    dedupe_products, product_field_issues, score_product, source_category_matches, validate_candidate,
)
from src.products.recommendation import job_needs


def _laptop_need():
    needs = job_needs({"job_title": "Software Engineer", "required_skills": ["Docker"]})
    return next(n for n in needs if n.category == "laptop")


def test_product_field_issues():
    assert product_field_issues({"product_name": "", "product_url": "javascript:alert(1)", "price": -1, "currency": "rupiah"}) == [
        "nama produk kosong", "URL produk tidak valid", "harga harus angka positif", "mata uang harus kode 3 huruf"]
    assert product_field_issues({"product_name": "Laptop A", "product_url": "https://toko.example/a", "price": "abc"}) == ["harga bukan angka"]
    assert product_field_issues({"product_name": "Laptop A", "product_url": "https://toko.example/a"}) == []


def test_dedupe_by_canonical_url_then_name_and_marketplace():
    products = [
        {"product_name": "Laptop A", "product_url": "https://toko.example/a?utm_source=x", "marketplace": "Toko"},
        {"product_name": "Laptop A", "product_url": "https://TOKO.example/a/", "marketplace": "Toko"},
        {"product_name": "laptop  a", "product_url": "https://toko.example/a-lain", "marketplace": "toko"},
        {"product_name": "Laptop B", "product_url": "https://toko.example/b", "marketplace": "Toko"},
    ]
    kept, duplicates = dedupe_products(products)
    assert [p["product_name"] for p in kept] == ["Laptop A", "Laptop B"]
    assert duplicates == 2


def test_validate_candidate_uses_trusted_source_category_only_as_fallback():
    hp = {"product_name": "HP 240R G9 /Intel Core 5-120U/8GB/512GB SSD/14 FHD/Win 11", "product_url": "https://toko.example/hp",
          "extra": {"source_category": "Komputer & Laptop/Laptop/Bisnis"}}
    assert validate_candidate(hp, "laptop", " programmer ")[0] is True
    assert validate_candidate({**hp, "extra": {}}, "laptop", " programmer ")[0] is False
    capture = {"product_name": "USB Video Capture Card CCTV DVR", "product_url": "https://toko.example/c",
               "extra": {"source_category": "Komputer & Laptop/Laptop/Bisnis"}}
    assert validate_candidate(capture, "laptop", " programmer ")[0] is False
    assert source_category_matches("Jaringan/Switch", "network") is True
    assert source_category_matches("Periferal/Monitor", "laptop") is False


def test_score_rewards_function_fit_completeness_and_source_quality():
    need = _laptop_need()
    complete = {"product_name": "Lenovo ThinkPad E14 Laptop 16GB RAM 512GB SSD", "product_url": "https://toko.example/a",
                "price": 13000000, "currency": "IDR", "image_url": "https://toko.example/a.jpg", "brand": "Lenovo",
                "description": "Laptop bisnis dengan docker-ready RAM 16 GB", "specifications": None}
    bare = {"product_name": "Laptop Generic", "product_url": "https://toko.example/b"}
    s_complete = score_product(complete, need, "developer laptop 16gb ram ssd", " software engineer docker ", "", 3)
    s_bare = score_product(bare, need, "developer laptop 16gb ram ssd", " software engineer docker ", "", 1)
    assert s_complete.total > s_bare.total
    assert s_complete.function_fit > s_bare.function_fit
    assert s_complete.completeness > s_bare.completeness
    assert s_complete.source_quality > s_bare.source_quality
    assert any("menyebut" in note for note in s_complete.notes)
    assert any("belum tersedia" in note for note in s_bare.notes)
