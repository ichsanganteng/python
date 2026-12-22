"""Evaluasi modul NLP: Intent Accuracy, Precision/Recall/F1 per entitas, exact match per entitas.

Dataset uji: data/test_dataset/nlp_test_commands.csv dengan kolom:
    id, text, intent, job_title, city, province, skills, education_level, experience_level,
    years_of_experience, employment_type, work_mode, minimum_salary, maximum_salary, currency, note
Nilai kosong berarti ground truth "tidak disebutkan" (None). skills dipisah ';'.
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from sklearn.metrics import accuracy_score, precision_recall_fscore_support

from src.config import get_path
from src.nlp.processor import process_command

ENTITY_FIELDS = ["job_title", "city", "province", "education_level", "experience_level", "years_of_experience",
                 "employment_type", "work_mode", "minimum_salary", "maximum_salary", "currency"]


def _norm(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    if s == "" or s.lower() in ("none", "null", "-"):
        return None
    try:
        f = float(s.replace(",", "."))
        return str(int(f)) if f.is_integer() else str(f)
    except ValueError:
        return s.lower()


def load_dataset(path: Path | None = None) -> list[dict[str, Any]]:
    path = path or (get_path("test_dataset_dir") / "nlp_test_commands.csv")
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def evaluate_nlp(path: Path | None = None) -> dict[str, Any]:
    rows = load_dataset(path)
    if not rows:
        return {"status": "Belum diuji", "sample_size": 0}
    y_true, y_pred = [], []
    entity_stats = {f: {"tp": 0, "fp": 0, "fn": 0, "exact": 0, "total": 0} for f in ENTITY_FIELDS}
    skill_tp = skill_fp = skill_fn = 0
    details = []
    for row in rows:
        result = process_command(row["text"])
        params = result.to_parameters()
        y_true.append(row["intent"].strip())
        y_pred.append(result.intent)
        row_detail = {"id": row.get("id"), "text": row["text"], "intent_true": row["intent"], "intent_pred": result.intent,
                      "errors": []}
        for f in ENTITY_FIELDS:
            truth = _norm(row.get(f))
            pred = _norm(params.get(f))
            st = entity_stats[f]
            st["total"] += 1
            if truth == pred:
                st["exact"] += 1
                if truth is not None:
                    st["tp"] += 1
            else:
                row_detail["errors"].append(f"{f}: harap '{truth}' dapat '{pred}'")
                if pred is not None:
                    st["fp"] += 1
                if truth is not None:
                    st["fn"] += 1
        truth_skills = {s.strip().lower() for s in (row.get("skills") or "").split(";") if s.strip()}
        pred_skills = {s.lower() for s in (params.get("skills") or [])}
        skill_tp += len(truth_skills & pred_skills)
        skill_fp += len(pred_skills - truth_skills)
        skill_fn += len(truth_skills - pred_skills)
        if truth_skills != pred_skills:
            row_detail["errors"].append(f"skills: harap {sorted(truth_skills)} dapat {sorted(pred_skills)}")
        details.append(row_detail)

    intent_acc = accuracy_score(y_true, y_pred)
    labels = sorted(set(y_true) | set(y_pred))
    p, r, f1, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average="macro", zero_division=0)
    per_entity = {}
    micro_tp = micro_fp = micro_fn = 0
    for f, st in entity_stats.items():
        prec = st["tp"] / (st["tp"] + st["fp"]) if (st["tp"] + st["fp"]) else 0.0
        rec = st["tp"] / (st["tp"] + st["fn"]) if (st["tp"] + st["fn"]) else 0.0
        f1e = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        per_entity[f] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1e, 4),
                         "exact_match": round(st["exact"] / st["total"], 4) if st["total"] else 0.0,
                         "support": st["tp"] + st["fn"]}
        micro_tp += st["tp"]; micro_fp += st["fp"]; micro_fn += st["fn"]
    sp = skill_tp / (skill_tp + skill_fp) if (skill_tp + skill_fp) else 0.0
    sr = skill_tp / (skill_tp + skill_fn) if (skill_tp + skill_fn) else 0.0
    per_entity["skills"] = {"precision": round(sp, 4), "recall": round(sr, 4),
                            "f1": round(2 * sp * sr / (sp + sr), 4) if (sp + sr) else 0.0,
                            "exact_match": round(sum(1 for d in details if not any(e.startswith("skills") for e in d["errors"])) / len(details), 4),
                            "support": skill_tp + skill_fn}
    micro_tp += skill_tp; micro_fp += skill_fp; micro_fn += skill_fn
    mp = micro_tp / (micro_tp + micro_fp) if (micro_tp + micro_fp) else 0.0
    mr = micro_tp / (micro_tp + micro_fn) if (micro_tp + micro_fn) else 0.0
    full_exact = sum(1 for d in details if not d["errors"] and d["intent_true"] == d["intent_pred"]) / len(details)
    return {
        "status": "Diuji",
        "sample_size": len(rows),
        "intent_accuracy": round(intent_acc, 4),
        "intent_precision_macro": round(p, 4),
        "intent_recall_macro": round(r, 4),
        "intent_f1_macro": round(f1, 4),
        "entity_precision_micro": round(mp, 4),
        "entity_recall_micro": round(mr, 4),
        "entity_f1_micro": round(2 * mp * mr / (mp + mr), 4) if (mp + mr) else 0.0,
        "command_exact_match": round(full_exact, 4),
        "per_entity": per_entity,
        "details": details,
    }
