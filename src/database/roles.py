"""Master jabatan dan analisis lowongan yang tersimpan di SQLite."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from src.config import CONFIG_DIR
from src.database.connection import db_session, get_db_path, init_db
from src.database.maintenance import backup_sqlite
from src.products.categories import load_categories, padded, term_in, words

MIGRATION = "001_job_role_knowledge_base"
TIERS = ("MINIMUM", "STANDARD")
TITLE_PREFIX = re.compile(r"^(?:(?:senior|sr|junior|jr|lead|staff|staf|internship|intern|freelance) )+")
DECLARED_ROLE = re.compile(r"^\s*(?:posisi|jabatan|role|job title|position)\s*[:=-]\s*(.+)$", re.I | re.M)


def _seed(conn) -> None:
    with (CONFIG_DIR / "job_roles.yaml").open(encoding="utf-8") as source:
        seed = yaml.safe_load(source)
    categories = load_categories()
    for category, entry in seed["categories"].items():
        conn.execute("INSERT INTO job_categories (code, name) VALUES (?, ?)", (category, entry["name"]))
        for line in entry["roles"].strip().splitlines():
            name, workload, duty, skills, software, aliases, devices = line.split("|")
            code = words(name).replace(" ", "_")
            conn.execute("INSERT INTO job_roles (code, category_code, name, description, aliases) VALUES (?, ?, ?, ?, ?)",
                         (code, category, name, duty, aliases))
            for table, values in (("role_skills", skills), ("role_software_requirements", software)):
                conn.executemany(f"INSERT INTO {table} VALUES (?, ?)",
                                 [(code, item.strip()) for item in values.split(";") if item.strip()])
            profile = seed["workloads"][workload]
            conn.executemany(
                "INSERT INTO role_device_requirements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(code, tier, profile.get("computer", "either"), *values, profile["display"],
                  profile["connectivity"], profile["reason"])
                 for tier, values in zip(TIERS, profile["tiers"], strict=True)],
            )
            for device in filter(None, devices.split("; ")):
                product_category, keyword, terms, reason, *priority = seed["devices"][device]
                if categories.get(product_category) is None:
                    raise ValueError(f"Kategori perangkat seed tidak tersedia: {product_category}")
                conn.execute("INSERT INTO role_device_categories VALUES (?, ?, ?, ?, ?, ?)",
                             (code, product_category, keyword, terms, reason, priority[0] if priority else 90))


def _applied(conn) -> bool:
    table = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'").fetchone()
    return bool(table and conn.execute("SELECT 1 FROM schema_migrations WHERE name = ?", (MIGRATION,)).fetchone())


def migrate_roles(db_path: Path) -> None:
    """Migrasi satu kali, dengan backup sebelum DDL dan penanda dalam transaksi yang sama."""
    exists = db_path.is_file()
    if not exists:
        init_db(db_path)
    with db_session(db_path) as conn:
        if _applied(conn):
            return
        conn.execute("BEGIN IMMEDIATE")
        if _applied(conn):
            return
        backup = backup_sqlite(db_path, prefix="voicejob_before_job_roles") if exists else None
        schema = Path(__file__).with_name("role_schema.sql").read_text(encoding="utf-8")
        for statement in schema.split(";"):
            if statement.strip():
                conn.execute(statement)
        _seed(conn)
        conn.execute("INSERT INTO schema_migrations (name, backup_path) VALUES (?, ?)",
                     (MIGRATION, str(backup) if backup else None))


@dataclass(frozen=True)
class RoleAnalysis:
    status: str
    evidence: str = ""
    role: dict[str, Any] = field(default_factory=dict)
    requirements: tuple[dict, ...] = ()
    devices: tuple[dict, ...] = ()
    skills: tuple[str, ...] = ()
    software: tuple[str, ...] = ()
    observed_skills: tuple[str, ...] = ()
    observed_software: tuple[str, ...] = ()
    responsibilities: tuple[str, ...] = ()

    @property
    def has_tiers(self) -> bool:
        return tuple(row["tier"] for row in self.requirements) == TIERS


def _identify(roles: list[dict], title: str) -> tuple[dict, str]:
    candidates: list[tuple[int, int, dict, str]] = []
    unprefixed = TITLE_PREFIX.sub("", title)
    for role in roles:
        for alias in (role["name"], *role["aliases"].split(";")):
            label = words(alias)
            if not label:
                continue
            if label in (title, unprefixed):
                candidates.append((2 if title == label else 1, len(label), role, alias.strip()))
            elif len(label.split()) >= 2 and unprefixed.startswith(label + " "):
                candidates.append((0, len(label), role, alias.strip()))
    if not candidates:
        return {}, "unknown"
    strength, size, role, evidence = max(candidates, key=lambda entry: entry[:2])
    if any(other["code"] != role["code"] and (rank, length) == (strength, size)
           for rank, length, other, _ in candidates):
        return {}, "ambiguous"
    return role, evidence


class RoleRepository:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or get_db_path()
        migrate_roles(self.db_path)

    def analyze(self, job: dict[str, Any]) -> RoleAnalysis:
        from src.products.recommendation import job_skills

        title = words(str(job.get("job_title") or ""))
        description = str(job.get("job_description") or "")
        listed_skills = job_skills(job.get("required_skills"))
        narrative = padded(" ".join((description, str(job.get("qualifications") or ""), *listed_skills)))
        responsibilities = tuple(dict.fromkeys(
            item.strip(" \t•-*")[:350] for item in re.split(r"[\r\n]+|(?<=[.!?])\s+", description)
            if item.strip(" \t•-*")
        ))[:6]
        with db_session(self.db_path) as conn:
            conn.execute("BEGIN")
            roles = [dict(row) for row in conn.execute(
                """SELECT r.*, c.name AS category_name FROM job_roles r
                   JOIN job_categories c ON r.category_code = c.code WHERE r.active AND c.active"""
            )]
            mapping = conn.execute("SELECT role_code FROM job_role_mappings WHERE job_title_key = ?", (title,)).fetchone()
            if mapping:
                role = next((item for item in roles if item["code"] == mapping["role_code"]), {})
                evidence = "Pemetaan manual" if role else "inactive"
            else:
                role, evidence = _identify(roles, title)
                if role:
                    raw_title = str(job.get("job_title") or "")
                    alternatives = {matched["code"] for part in re.split(r"\s+(?:and|dan|[/&|+])\s+", raw_title, flags=re.I)
                                    if (matched := _identify(roles, words(part))[0])}
                    if len(alternatives) > 1:
                        role, evidence = {}, "ambiguous"
                declared = {words(value) for value in DECLARED_ROLE.findall(description) if words(value)}
                if evidence == "unknown" and len(declared) == 1:
                    role, evidence = _identify(roles, declared.pop())
                    if role:
                        evidence = f"Jabatan di deskripsi: {evidence}"
            if not role:
                return RoleAnalysis(evidence, observed_skills=listed_skills, responsibilities=responsibilities)

            def fetch(table: str, order: str) -> tuple[dict, ...]:
                return tuple(dict(row) for row in conn.execute(
                    f"SELECT * FROM {table} WHERE role_code = ? ORDER BY {order}", (role["code"],)
                ))

            skills = tuple(item["name"] for item in fetch("role_skills", "name"))
            software = tuple(item["name"] for item in fetch("role_software_requirements", "name"))
            available_software = (row[0] for row in conn.execute(
                """SELECT DISTINCT s.name FROM role_software_requirements s JOIN job_roles r ON r.code = s.role_code
                   JOIN job_categories c ON c.code = r.category_code WHERE r.active AND c.active ORDER BY s.name"""
            ))
            return RoleAnalysis(
                "matched", evidence, role, fetch("role_device_requirements", "tier"),
                fetch("role_device_categories", "priority DESC, rowid"), skills, software,
                tuple(dict.fromkeys((*listed_skills, *(term for term in skills if term_in(narrative, term))))),
                tuple(term for term in available_software if term_in(narrative, term)), responsibilities,
            )

    def master_rows(self, table: str) -> list[dict]:
        if table not in {"job_categories", "job_roles", "job_role_mappings"}:
            raise ValueError("Tabel master tidak tersedia.")
        with db_session(self.db_path) as conn:
            return [dict(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY 1")]
