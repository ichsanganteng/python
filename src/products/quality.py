"""Validasi, deduplikasi, dan pemeringkatan produk (dipakai jalur live dan impor dataset).

Tidak ada nilai yang dikarang: produk tanpa harga/gambar/spesifikasi tetap boleh tampil dengan
status apa adanya, tetapi produk tanpa nama atau URL valid ditolak.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable

from src.products.categories import load_categories, padded, term_in, words
from src.products.normalization import canonical_url, specification_lines, web_url
from src.products.recommendation import NeedMatch, validate_product_for_category

STOPWORDS = {
    "dan", "atau", "untuk", "yang", "dengan", "dalam", "pada", "dari", "ke", "di", "serta", "agar", "the", "and", "for",
    "with", "of", "to", "in", "on", "a", "an", "is", "are", "be", "as", "by", "at", "or", "kami", "anda", "kandidat",
    "pengalaman", "minimal", "tahun", "mampu", "memiliki", "menguasai", "bertanggung", "jawab", "pekerjaan", "lowongan",
    "perusahaan", "tim", "kerja", "baik", "serta", "lain", "lainnya", "secara", "seperti", "terkait", "lebih", "juga",
}


def product_field_issues(product: dict[str, Any]) -> list[str]:
    """Daftar masalah wajib: nama kosong, URL tidak valid, harga/mata uang berformat salah."""
    issues: list[str] = []
    if not str(product.get("product_name") or "").strip():
        issues.append("nama produk kosong")
    if web_url(product.get("product_url")) is None:
        issues.append("URL produk tidak valid")
    price = product.get("price")
    if price is not None:
        try:
            value = float(price)
            if not math.isfinite(value) or value <= 0:
                issues.append("harga harus angka positif")
        except (TypeError, ValueError):
            issues.append("harga bukan angka")
    currency = product.get("currency")
    if currency is not None and not (isinstance(currency, str) and len(currency) == 3 and currency.isalpha()):
        issues.append("mata uang harus kode 3 huruf")
    return issues


def dedupe_products(products: Iterable[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Buang duplikat berdasarkan ID sumber, URL kanonis, atau nama dan penjual."""
    kept: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_names: set[tuple[str, str]] = set()
    seen_ids: set[tuple[str, str]] = set()
    duplicates = 0
    for product in products:
        url = web_url(product.get("product_url"))
        key_url = canonical_url(url) if url else None
        marketplace = words(product.get("marketplace") or "")
        provider = product.get("provider")
        seller = words(product.get("seller_name") or "")
        key_name = (words(product.get("product_name") or ""), seller or marketplace)
        key_id = (marketplace, str(product["product_id"])) if marketplace and product.get("product_id") else None
        # Tokopedia IDs identify offers. A name shared by different offers is not evidence of duplication.
        use_name = provider != "tokopedia" or key_id is None
        if ((key_url and key_url in seen_urls) or (key_id and key_id in seen_ids)
                or (use_name and key_name in seen_names)):
            duplicates += 1
            continue
        if key_url:
            seen_urls.add(key_url)
        if key_id:
            seen_ids.add(key_id)
        if use_name:
            seen_names.add(key_name)
        kept.append(product)
    return kept, duplicates


def completeness(product: dict[str, Any]) -> tuple[float, list[str]]:
    filled: list[str] = []
    checks = (
        ("harga", product.get("price") is not None), ("mata uang", bool(product.get("currency"))),
        ("tautan produk", web_url(product.get("product_url")) is not None),
        ("gambar", web_url(product.get("image_url")) is not None),
        ("deskripsi/spesifikasi", bool(product.get("description")) or bool(specification_lines(product.get("specifications")))),
        ("merek", bool(product.get("brand"))),
    )
    for label, ok in checks:
        if ok:
            filled.append(label)
    return len(filled) / len(checks), filled


def significant_terms(text: str, limit: int = 40) -> list[str]:
    seen: list[str] = []
    for token in words(text).split():
        if len(token) >= 4 and token not in STOPWORDS and not token.isdigit() and token not in seen:
            seen.append(token)
        if len(seen) >= limit:
            break
    return seen


@dataclass
class ProductScore:
    total: float
    function_fit: float
    skill_fit: float
    description_fit: float
    completeness: float
    source_quality: float
    notes: list[str] = field(default_factory=list)


def score_product(product: dict[str, Any], need: NeedMatch, keyword: str, job_text_value: str,
                  job_description: str = "", source_quality: int = 2) -> ProductScore:
    """Skor 0–100: fungsi (40), skill (20), deskripsi (10), kelengkapan (20), kualitas sumber (10)."""
    config = load_categories()
    definition = config.get(product.get("category")) or config.get(need.category)
    name = padded(product.get("product_name") or "")
    body = padded(" ".join([product.get("description") or "", *specification_lines(product.get("specifications"))]))
    full = f"{name} {body}"
    notes: list[str] = []

    # 1. Kesesuaian fungsi: jenis perangkat + kata kunci pencarian pada nama produk.
    function_fit = 0.0
    if definition is not None and definition.name_matches(name):
        function_fit += 20
        hit = next((term for term in definition.name_terms if term_in(name, term)), None)
        if hit:
            notes.append(f"nama produk menyebut '{hit}'")
    keyword_terms = [t for t in words(keyword).split() if t not in STOPWORDS and len(t) >= 2]
    if keyword_terms:
        matched = [t for t in keyword_terms if f" {t} " in name]
        function_fit += 20 * len(matched) / len(keyword_terms)
        if matched:
            notes.append(f"cocok dengan kata kunci '{' '.join(matched)}'")

    # 2. Kesesuaian skill: bukti lowongan muncul pada teks produk; spesifikasi yang dicari aturan ditemukan.
    skill_fit = 0.0
    evidence_hits = [e for e in need.job_evidence if term_in(full, e)]
    skill_fit += min(12.0, 6.0 * len(evidence_hits))
    spec_hits = [label for label, pattern in need.specifications if pattern.search(full)]
    skill_fit += min(8.0, 4.0 * len(spec_hits))
    if evidence_hits:
        notes.append(f"menyebut skill lowongan: {', '.join(evidence_hits[:2])}")
    if spec_hits:
        notes.append(f"spesifikasi sesuai: {', '.join(spec_hits[:2])}")

    # 3. Kesesuaian deskripsi pekerjaan: istilah penting deskripsi muncul pada produk.
    description_fit = 0.0
    terms = significant_terms(job_description)
    if terms:
        hits = [t for t in terms if f" {t} " in full]
        description_fit = min(10.0, 10.0 * len(hits) / min(len(terms), 8))
        if hits:
            notes.append(f"terkait deskripsi pekerjaan: {', '.join(hits[:3])}")

    # 4. Kelengkapan informasi produk.
    ratio, filled = completeness(product)
    completeness_score = 20 * ratio
    missing = {"harga", "gambar", "deskripsi/spesifikasi"} - set(filled)
    if missing:
        notes.append("belum tersedia: " + ", ".join(sorted(missing)))

    # 5. Kualitas sumber data (3 = API resmi, 2 = toko resmi dengan data terstruktur, 1 = agregator).
    source_score = {3: 10.0, 2: 7.0, 1: 5.0}.get(int(source_quality), 5.0)

    total = round(function_fit + skill_fit + description_fit + completeness_score + source_score, 1)
    return ProductScore(total, round(function_fit, 1), round(skill_fit, 1), round(description_fit, 1),
                        round(completeness_score, 1), source_score, notes)


def source_category_matches(source_category: str | None, category: str) -> bool:
    """Benar bila label kategori sumber (mis. 'Komputer & Laptop/Laptop/Bisnis') memetakan ke kategori yang sama."""
    if not source_category:
        return False
    config = load_categories()
    segments = [seg.strip() for seg in str(source_category).replace(">", "/").split("/") if seg.strip()]
    for segment in reversed(segments):
        code = config.alias_lookup(segment)
        if code:
            return code == category
    return False


def validate_candidate(product: dict[str, Any], category: str, job_text_value: str) -> tuple[bool, str]:
    """Validasi field wajib lalu fungsi produk. Nama yang tidak menyebut jenis perangkat tetap lolos bila
    sumber menempatkannya pada kategori katalog yang sama (mis. laptop HP '240R G9' dari halaman kategori Laptop),
    selama tidak memuat istilah pengecualian."""
    issues = product_field_issues(product)
    if issues:
        return False, "; ".join(issues)
    ok, reason = validate_product_for_category(product, category, job_text_value)
    if ok or not reason.startswith("nama produk tidak menyebut"):
        return ok, reason
    source_category = (product.get("extra") or {}).get("source_category") or product.get("source_category")
    definition = load_categories().get(category)
    name = padded(product.get("product_name") or "")
    if definition is not None and source_category_matches(source_category, category) and not definition.excluded(name):
        return True, "ok (kategori sumber)"
    return ok, reason
