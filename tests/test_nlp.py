"""Pengujian modul NLP: preprocessing, intent, entitas, gaji, lokasi."""
from __future__ import annotations

import pytest

from src.nlp.location_normalizer import extract_location_from_command, normalize_location_text
from src.nlp.preprocessing import normalize_text, tokenize
from src.nlp.processor import process_command
from src.nlp.salary_parser import parse_job_salary, parse_salary, to_monthly_idr, words_to_number


# ------------------------------------------------------------- preprocessing
def test_protected_terms_survive_normalization():
    text = normalize_text("Cari DevOps dengan CI/CD, C++ dan C# serta .NET dan Node.js!")
    assert "ci/cd" in text and "c++" in text and "c#" in text and ".net" in text and "node.js" in text


def test_tokenize_splits_number_units():
    assert tokenize("gaji 5jt") == ["gaji", "5", "jt"]


# ------------------------------------------------------------------ intent
@pytest.mark.parametrize("text,intent", [
    ("Carikan saya lowongan DevOps Engineer di Jakarta", "search_job"),
    ("Halo selamat pagi", "greeting"),
    ("Bagaimana cara menggunakan aplikasi ini?", "help"),
    ("Tes mikrofon satu dua tiga", "unknown"),
    ("Cari kerja", "search_job"),
])
def test_intent(text, intent):
    assert process_command(text).intent == intent


# ---------------------------------------------------------------- entities
def test_full_command_extraction():
    p = process_command("Carikan saya lowongan DevOps Engineer di Jakarta dengan skill Docker dan Kubernetes.").to_parameters()
    assert p["job_title"] == "DevOps Engineer"
    assert p["city"] == "Jakarta" and p["province"] == "DKI Jakarta"
    assert p["skills"] == ["Docker", "Kubernetes"]
    assert p["minimum_salary"] is None and p["work_mode"] is None


def test_unspecified_parameters_are_none():
    p = process_command("Cari kerja.").to_parameters()
    assert p["job_title"] is None and p["city"] is None and p["skills"] == []
    assert p["education_level"] is None and p["employment_type"] is None
    assert "job_title" in p["missing_fields"]


def test_mixed_language_and_abbreviations():
    p = process_command("Saya senior .NET developer cari kerja WFH di Tangsel").to_parameters()
    assert p["job_title"] == ".NET Developer"
    assert p["experience_level"] == "Senior"
    assert p["work_mode"] == "Remote"
    assert p["city"] == "Tangerang Selatan" and p["province"] == "Banten"


def test_internship_is_employment_type_not_experience():
    p = process_command("Carikan lowongan magang data scientist di Jakarta").to_parameters()
    assert p["employment_type"] == "Internship"
    assert p["experience_level"] is None


def test_years_of_experience_words():
    p = process_command("Cari pekerjaan Network Engineer di Surabaya dengan pengalaman dua tahun").to_parameters()
    assert p["years_of_experience"] == 2 and p["experience_level"] == "Junior"


# ------------------------------------------------------------------- salary
@pytest.mark.parametrize("words,expected", [
    (["lima", "juta"], 5_000_000),
    (["delapan", "juta"], 8_000_000),
    (["dua", "belas", "juta"], 12_000_000),
    (["satu", "setengah", "juta"], 1_500_000),
    (["dua", "puluh", "lima", "juta"], 25_000_000),
    (["lima", "ratus", "ribu"], 500_000),
    (["sejuta"], 1_000_000),
])
def test_words_to_number(words, expected):
    assert words_to_number(words) == expected


@pytest.mark.parametrize("text,lo,hi,cur", [
    ("gaji minimal lima juta", 5_000_000, None, "IDR"),
    ("gaji 5 juta", 5_000_000, None, "IDR"),
    ("gaji 5 jt", 5_000_000, None, "IDR"),
    ("gaji 5jt", 5_000_000, None, "IDR"),
    ("gaji rp5.000.000", 5_000_000, None, "IDR"),
    ("gaji 5-8 juta", 5_000_000, 8_000_000, "IDR"),
    ("gaji 5 sampai 8 juta", 5_000_000, 8_000_000, "IDR"),
    ("maksimal gaji 7 juta", None, 7_000_000, "IDR"),
    ("gaji 10k usd", 10_000, None, "USD"),
])
def test_parse_salary(text, lo, hi, cur):
    info = parse_salary(normalize_text(text))
    assert info.minimum_salary == lo
    assert info.maximum_salary == hi
    assert info.currency == cur


def test_umr_is_basis_not_amount():
    info = parse_salary("gaji umr")
    assert info.salary_basis == "umr" and info.minimum_salary is None


def test_salary_period_detection_and_assumption():
    assert parse_salary("gaji 60 juta per tahun").salary_period == "year"
    monthly = parse_salary("gaji 5 juta")
    assert monthly.salary_period == "month" and monthly.period_assumed is True


def test_job_salary_text_range():
    info = parse_job_salary("2 Juta - 5 Juta", None, "MONTH", "IDR")
    assert (info.minimum_salary, info.maximum_salary, info.salary_period) == (2_000_000, 5_000_000, "month")


def test_non_idr_not_converted():
    assert to_monthly_idr(10_000, "month", "USD") is None
    assert to_monthly_idr(120_000_000, "year", "IDR") == 10_000_000


# ----------------------------------------------------------------- location
@pytest.mark.parametrize("text,city,province", [
    ("jaksel", "Jakarta Selatan", "DKI Jakarta"),
    ("Jakbar", "Jakarta Barat", "DKI Jakarta"),
    ("tangsel", "Tangerang Selatan", "Banten"),
    ("jogja", "Yogyakarta", "DI Yogyakarta"),
    ("JKT", "Jakarta", "DKI Jakarta"),
    ("Cirebon Regency, West Java (Jawa Barat), Indonesia", "Cirebon", "Jawa Barat"),
    ("Central Jakarta, DKI Jakarta", "Jakarta Pusat", "DKI Jakarta"),
    ("Kab. Klungkung, Bali", "Klungkung", "Bali"),
])
def test_normalize_location_text(text, city, province):
    info = normalize_location_text(text)
    assert info.city == city and info.province == province


def test_jabodetabek_expands_to_cities():
    info = extract_location_from_command("cari kerja di jabodetabek")
    assert set(info.cities) == {"Jakarta", "Bogor", "Depok", "Tangerang", "Bekasi"}
    assert info.province is None


def test_unknown_city_is_kept_not_dropped():
    info = extract_location_from_command("cari kerja admin di sragen")
    assert info.city == "Sragen" and info.province == "Jawa Tengah"
    info2 = extract_location_from_command("cari kerja admin di wonosari")
    assert info2.city == "Wonosari"  # tidak ada di kamus, tetap disimpan


def test_foreign_location_detected():
    info = normalize_location_text("Singapore")
    assert info.country == "Singapore" and info.city is None
