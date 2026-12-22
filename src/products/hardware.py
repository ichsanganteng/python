"""Tier perangkat dari bukti spesifikasi yang dapat dibaca pada listing."""
from __future__ import annotations

import re
from dataclasses import dataclass

from src.products.normalization import specification_lines

CAPACITY = r"(\d{1,6}(?:\.\d+)?)\s*(gib|gb|tib|tb)\b"
MEMORY = re.compile(rf"\b(?:ram|system memory)\s*[:=]?\s*{CAPACITY}|\b{CAPACITY}\s*(?:ram|ddr[345]|lpddr[45]x?)\b", re.I)
SSD = re.compile(rf"\b(?:ssd|nvme)\s*[:=]?\s*{CAPACITY}|\b{CAPACITY}\s*(?:ssd|nvme)\b", re.I)
VRAM = re.compile(rf"\b(?:vram|dedicated gpu memory)\s*[:=]?\s*{CAPACITY}|\b{CAPACITY}\s*vram\b", re.I)
CPU = re.compile(r"\b(?:cinebench\s+)?r23[\s_/-]+multi(?:[\s_-]*core)?\s*[:=]?\s*(\d{1,3}(?:,\d{3})+|\d{1,6})\b", re.I)
VARIANTS = re.compile(r"\b(?:up to|hingga|max(?:imum)?|opsional|optional|varian|variants?|configurable)\b", re.I)
GPU_MODEL = re.compile(r"\b(?:geforce|rtx|gtx|radeon\s+(?:pro|rx))\b", re.I)


@dataclass(frozen=True)
class HardwareFit:
    rank: int
    label: str
    details: tuple[str, ...] = ()


def _capacity(pattern: re.Pattern, lines: tuple[str, ...]) -> float | None:
    values = set()
    for line in lines:
        for match in pattern.finditer(line):
            number, unit = (value for value in match.groups() if value is not None)
            values.add(float(number) * (1024 if unit.lower().startswith("t") else 1))
    return next(iter(values)) if len(values) == 1 else None


def assess_hardware(product: dict, requirements: tuple[dict, ...]) -> HardwareFit:
    """Nilai kapasitas inti. Produk dengan data kosong diberi status belum terverifikasi."""
    if not requirements:
        return HardwareFit(0, "")
    raw_specs = product.get("specifications")
    specs = specification_lines(raw_specs) if isinstance(raw_specs, str) else ()
    lines = (str(product.get("product_name") or ""), *specs)
    fixed = tuple(line for line in lines if not VARIANTS.search(line))
    scores = {int(match.group(1).replace(",", "")) for line in fixed for match in CPU.finditer(line)}
    facts = {
        "cpu_r23_multi": next(iter(scores)) if len(scores) == 1 else None,
        "ram_gb": _capacity(MEMORY, fixed),
        "ssd_gb": _capacity(SSD, fixed),
        "gpu_vram_gb": _capacity(VRAM, fixed) if any(GPU_MODEL.search(line) for line in fixed) else None,
    }
    labels = {"cpu_r23_multi": "CPU R23 multi", "ram_gb": "RAM GB", "ssd_gb": "SSD GB", "gpu_vram_gb": "VRAM dedicated GB"}
    for tier in reversed(requirements):
        needed = {key: value for key, value in facts.items() if tier[key] > 0}
        missing = [labels[key] for key, value in needed.items() if value is None]
        below = [f"{labels[key]} {value:g} < {tier[key]}" for key, value in needed.items()
                 if value is not None and value < tier[key]]
        if not (missing or below):
            return HardwareFit(2 if tier["tier"] == "STANDARD" else 1, f"Kapasitas inti memenuhi {tier['tier']}",
                               tuple(f"{labels[key]} {value:g}" for key, value in needed.items()))
        if tier is requirements[0]:
            if below:
                return HardwareFit(-1, f"Di bawah {tier['tier']}", tuple(below))
            return HardwareFit(0, "Spesifikasi inti belum terverifikasi", tuple(f"Belum tersedia: {key}" for key in missing))
    return HardwareFit(0, "Spesifikasi inti belum terverifikasi")
