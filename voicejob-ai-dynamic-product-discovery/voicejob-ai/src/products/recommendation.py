"""Pemetaan kebutuhan lowongan dan pemeringkatan produk berbasis bukti."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import yaml

from src.config import CONFIG_DIR
from src.products.normalization import specification_lines, words
from src.products.repository import ProductRepository


@dataclass(frozen=True)
class NeedMatch:
    need: str
    category: str
    job_evidence: tuple[str, ...]
    priority: int
    reason: str
    specifications: tuple[tuple[str, re.Pattern[str]], ...]


@dataclass(frozen=True)
class ProductRecommendation:
    product: dict[str, Any]
    match: NeedMatch
    specification_evidence: tuple[str, ...]


def job_skills(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = value
        value = parsed.split(",") if isinstance(parsed, str) else parsed
    if isinstance(value, (list, tuple)):
        return tuple(skill.strip() for skill in value if isinstance(skill, str) and skill.strip())
    return ()


@lru_cache(maxsize=1)
def load_rules() -> list[dict]:
    with (CONFIG_DIR / "job_product_rules.yaml").open(encoding="utf-8") as file:
        return yaml.safe_load(file)["rules"]


def _matches(terms: list[str], fields: list[str]) -> tuple[str, ...]:
    return tuple(term for term in terms if any(f" {words(term)} " in field for field in fields))


def job_needs(job: dict[str, Any]) -> list[NeedMatch]:
    title = f" {words(job.get('job_title') or '')} "
    skills = [f" {words(skill)} " for skill in job_skills(job.get("required_skills"))]
    narrative = [f" {words(job.get(field) or '')} " for field in ("job_description", "qualifications")]
    matches = []
    for rule in load_rules():
        role_hits = _matches(rule["roles"], [title])
        skill_hits = _matches(rule["terms"], skills)
        other_hits = _matches(rule["terms"], [title, *narrative])
        evidence = tuple(dict.fromkeys((*role_hits, *skill_hits, *other_hits)))
        if not evidence:
            continue
        for category, detail in rule["categories"].items():
            required = detail.get("requires_terms")
            if required and not _matches(required, [title, *skills, *narrative]):
                continue
            matches.append(NeedMatch(
                need=rule["need"],
                category=category,
                job_evidence=evidence,
                priority=detail["priority"] + 4 * bool(role_hits) + 3 * min(len(skill_hits), 3)
                + min(len(other_hits), 3),
                reason=detail["reason"],
                specifications=tuple((item["label"], re.compile(item["pattern"], re.IGNORECASE))
                                     for item in detail.get("specifications", [])),
            ))
    return matches


def recommend_products(needs: list[NeedMatch], repository: ProductRepository,
                       limit: int = 4) -> list[ProductRecommendation]:
    def sort_key(rec: ProductRecommendation) -> tuple:
        product = rec.product
        return (-rec.match.priority, -len(rec.specification_evidence), product["product_name"].casefold(),
                product["source_id"], product["source_product_id"])

    candidates = []
    for product in repository.for_categories({match.category for match in needs}):
        specs = "\n".join(specification_lines(product["specifications"]))
        product_matches = [
            ProductRecommendation(product, match, tuple(label for label, pattern in match.specifications
                                                        if pattern.search(specs)))
            for match in needs if match.category == product["category"]
        ]
        candidates.append(min(product_matches, key=sort_key))
    ranked = sorted(candidates, key=sort_key)
    # Beri tempat pada kebutuhan perangkat yang berbeda sebelum mengisi sisa kuota.
    first_by_category = {}
    for candidate in ranked:
        first_by_category.setdefault(candidate.product["category"], candidate)
    first = list(first_by_category.values())
    return (first + [rec for rec in ranked if rec is not first_by_category[rec.product["category"]]])[:limit]
