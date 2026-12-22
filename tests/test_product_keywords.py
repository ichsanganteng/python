"""Kata kunci produk dibuat dinamis dari analisis lowongan (bukan sekadar nama jabatan)."""
from __future__ import annotations

from src.products.categories import words
from src.products.keywords import generate_product_keywords
from src.products.recommendation import job_needs

IT_SUPPORT = {
    "job_title": "IT Support",
    "job_description": "Troubleshooting komputer, instalasi perangkat lunak, pemeliharaan jaringan, konfigurasi perangkat, TCP/IP.",
    "qualifications": "Menguasai Mikrotik dan kabel LAN.",
    "required_skills": ["Troubleshooting", "TCP/IP", "Mikrotik"],
}


def test_keywords_are_specific_unique_and_limited():
    needs = job_needs(IT_SUPPORT)
    keywords = generate_product_keywords(IT_SUPPORT, needs, max_total=6, max_per_category=2)
    assert 1 <= len(keywords) <= 6
    texts = [words(k.keyword) for k in keywords]
    assert len(texts) == len(set(texts)), "kata kunci tidak boleh duplikat"
    assert all(len(t.split()) >= 2 for t in texts), "kata kunci harus spesifik (lebih dari satu kata)"
    assert all(t != "it support" for t in texts), "kata kunci tidak boleh hanya mengulang jabatan"
    assert {k.category for k in keywords} <= {n.category for n in needs}
    per_category: dict[str, int] = {}
    for k in keywords:
        per_category[k.category] = per_category.get(k.category, 0) + 1
    assert max(per_category.values()) <= 2


def test_keywords_follow_job_evidence():
    keywords = generate_product_keywords(IT_SUPPORT, job_needs(IT_SUPPORT))
    assert any("mikrotik" in k.keyword for k in keywords), "bukti 'mikrotik' pada lowongan harus memunculkan kata kunci router mikrotik"
    assert any(k.category == "network_tools" for k in keywords), "pemeliharaan jaringan + kabel LAN memunculkan alat instalasi jaringan"
    generic = {"job_title": "IT Support"}
    generic_keywords = generate_product_keywords(generic, job_needs(generic))
    assert {k.category for k in generic_keywords} == {"laptop"}
    assert all("mikrotik" not in k.keyword for k in generic_keywords)


def test_keywords_bilingual_and_ordered_by_priority():
    job = {"job_title": "Software Engineer", "required_skills": ["Docker", "Git"], "job_description": "Membangun API."}
    keywords = generate_product_keywords(job, job_needs(job))
    languages = {k.language for k in keywords}
    assert {"id", "en"} <= languages
    priorities = [k.priority for k in keywords]
    assert priorities == sorted(priorities, reverse=True)
    assert keywords[0].category == "laptop"
    assert any("16gb" in k.keyword for k in keywords), "bukti docker memicu pengubah 'laptop ram 16gb ssd'"


def test_no_needs_no_keywords():
    assert generate_product_keywords({"job_title": "Perawat"}, []) == []
