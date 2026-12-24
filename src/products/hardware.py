"""Tier perangkat dari bukti spesifikasi yang dapat dibaca pada listing."""
from __future__ import annotations

import re
from dataclasses import dataclass

from src.products.normalization import listing_specifications

CAPACITY = r"(\d{1,6}(?:[.,]\d+)?)\s*(gib|gb|tib|tb)\b"
DDR = r"(?:ddr[345]|lpddr[345]x?)"
MEMORY = re.compile(rf"\b(?:ram|(?:system )?memory|memori)\b(?!\s+(?:card|storage))\s*[:=]?\s*(?:{DDR}\s+)?{CAPACITY}|"
                    rf"\b{CAPACITY}\s*(?:ram|{DDR})\b", re.I)
SSD_TYPE = r"(?:ssd|nvme|solid.state drive)"
SSD = re.compile(rf"\b{SSD_TYPE}\b\s*[:=]?\s*(?:(?:{SSD_TYPE}|m\.2|pcie|sata)\s+)*{CAPACITY}|"
                 rf"\b{CAPACITY}\s*(?:(?:m\.2|pcie|sata)\s+)*{SSD_TYPE}\b", re.I)
VRAM = re.compile(rf"\b(?:vram|dedicated gpu memory)\s*[:=]?\s*{CAPACITY}|\b{CAPACITY}\s*(?:vram|gddr[3-7]x?)\b", re.I)
CPU = re.compile(r"\b(?:cinebench\s+)?r23[\s_/-]+multi(?:[\s_-]*core)?\s*[:=]?\s*(\d{1,3}(?:[,.]\d{3})+|\d{1,6})\b", re.I)
VARIANTS = re.compile(
    r"\b(?:up to|hingga|max(?:imum)?|opsional|optional|varian|variants?|configurable|expandable|upgradeable)\b"
    r"|\d+\s*(?:(?:gb|gib|tb|tib)\s*)?(?:[/+]|\batau\b|\bor\b)\s*\d+\s*(?:gb|gib|tb|tib)\b",
    re.I,
)
GPU_MODEL = re.compile(r"\b(?:geforce|rtx|gtx|radeon\s+(?:pro|rx)|dedicated gpu|gpu dedicated)\b", re.I)
GPU_WITH_MEMORY = re.compile(rf"\b(?:rtx|gtx|radeon\s+(?:rx|pro))\s*\d{{3,4}}\s*(?:(?:ti|super|xt|xtx)\s+)?"
                             rf"{CAPACITY}(?!\s*(?:ram|ddr[345]|lpddr[45]x?|ssd|nvme|hdd)\b)", re.I)
CPU_MODEL = re.compile(r"\b(?:core\s+(?:i[3579][ -]?\d{3,5}[a-z]{0,3}|ultra\s+[3579]\s+\d{3}[a-z]{0,3})|"
                       r"ryzen\s+[3579][ -]+\d{4}[a-z]{0,3}|apple\s+m[1-9](?:\s+(?:pro|max|ultra))?)\b", re.I)
RESOLUTION = re.compile(r"\b(\d{3,4})\s*[x×]\s*(\d{3,4})\b", re.I)
RESOLUTION_LABELS = {
    r"\b(?:hd ready|720p)\b": (1280, 720), r"\b(?:fhd|full[ -]?hd|1080p)\b": (1920, 1080),
    r"\b(?:qhd|1440p)\b": (2560, 1440), r"\b(?:uhd|4k|2160p)\b": (3840, 2160),
}
SCREEN_SIZE = re.compile(r'\b(\d{1,2}(?:[.,]\d+)?)\s*(?:inch\b|inci\b|")', re.I)
SCREEN_RANGE = re.compile(r"\b(\d{1,2})\s*[-–]\s*(\d{1,2})\s*(?:inch|inci)\b", re.I)
PORTS = {
    "Ethernet": r"\b(?:ethernet|rj[ -]?45)\b",
    "Wi-Fi": r"\b(?:wi[ -]?fi|wlan|802\.11[a-z]*)\b",
    "USB-C": r"\busb[ -]?c\b",
    "USB": r"\busb\b(?![ -]?(?:c\b|to[- ]ethernet))",
    "USB cepat": r"\b(?:usb\s*(?:3(?:\.\d)?|4)(?!\d)|thunderbolt\s*[34])\b",
    "Keluaran layar": r"\b(?:hdmi|display\s?port|video out|keluaran layar)\b",
    "Virtualisasi": r"\b(?:vt-x|amd-v|virtualisasi|virtualization)\b",
}
PORT_REQUIREMENTS = {
    "Ethernet": PORTS["Ethernet"], "Wi-Fi": PORTS["Wi-Fi"], "USB-C": PORTS["USB-C"],
    "USB cepat": r"\busb cepat\b",
    "USB": r"\busb\b(?![ -]?(?:c\b|cepat|to[- ]ethernet))",
    "Keluaran layar": r"\b(?:keluaran layar|hdmi|display\s?port)\b",
    "Virtualisasi": PORTS["Virtualisasi"],
}
NON_DISPLAY = re.compile(r"\b(?:hdmi|displayport|external monitor|monitor eksternal|webcam|camera|kamera|video out)\b", re.I)
NEGATED = re.compile(r"\b(?:tanpa|tidak (?:ada|mendukung)|without|no|not supported|charge only|charging only|input only)\b", re.I)


@dataclass(frozen=True)
class HardwareFit:
    rank: int
    label: str
    details: tuple[str, ...] = ()

    @property
    def level(self) -> str:
        return {1: "Minimum", 2: "Standard"}.get(self.rank, "Partial Match")


def _capacity_values(pattern: re.Pattern, lines: tuple[str, ...]) -> set[float]:
    values = set()
    for line in lines:
        for match in pattern.finditer(line):
            number, unit = (value for value in match.groups() if value is not None)
            values.add(float(number.replace(",", ".")) * (1024 if unit.lower().startswith("t") else 1))
    return values


def _unambiguous(values: set) -> float | None:
    return next(iter(values)) if len(values) == 1 else None


def _resolutions(value: str) -> set[tuple[int, int]]:
    pixels = {(int(width), int(height)) for width, height in RESOLUTION.findall(value)
              if 800 <= int(width) <= 7680 and 480 <= int(height) <= 4320}
    return pixels or {size for pattern, size in RESOLUTION_LABELS.items() if re.search(pattern, value, re.I)}


def _display_fit(requirement: str, lines: tuple[str, ...]) -> tuple[list[str], list[str], list[str]]:
    supported, missing, below = [], [], []
    display_lines = [line for line in lines if not NON_DISPLAY.search(line)]
    required = _resolutions(requirement)
    if required:
        width, height = min(required)
        evidence = set().union(*(_resolutions(line) for line in display_lines))
        if len(evidence) != 1:
            missing.append(f"Layar {width}×{height}")
        else:
            actual = evidence.pop()
            target = supported if actual[0] >= width and actual[1] >= height else below
            target.append(f"Layar {actual[0]}×{actual[1]} (target {width}×{height})")
    if re.search(r"\bips\b", requirement, re.I):
        evidence = any(re.search(r"\bips\b(?![ -]level)", line, re.I) for line in display_lines)
        (supported if evidence else missing).append("Panel IPS")
    size = SCREEN_RANGE.search(requirement)
    if size:
        label = f"Layar {size[1]}–{size[2]} inci"
        values = {float(value.replace(",", ".")) for line in display_lines for value in SCREEN_SIZE.findall(line)}
        if len(values) != 1:
            missing.append(label)
        else:
            value = values.pop()
            (supported if int(size[1]) <= value <= int(size[2]) else below).append(f"Layar {value:g} inci (target {label})")
    if not (supported or missing or below):
        missing.append(f"Layar sesuai profil ({requirement})")
    return supported, missing, below


def _connectivity_fit(requirement: str, lines: tuple[str, ...]) -> tuple[list[str], list[str]]:
    supported, missing = [], []
    for clause in re.split(r",|\b(?:dan|serta)\b", requirement, flags=re.I):
        names = [name for name, pattern in PORT_REQUIREMENTS.items() if re.search(pattern, clause, re.I)]
        groups = [names] if re.search(r"\batau\b", clause, re.I) else [[name] for name in names]
        for group in filter(None, groups):
            evidence = [name for name in group if any(re.search(PORTS[name], line, re.I) for line in lines)]
            if evidence:
                supported.append(" / ".join(evidence))
            else:
                missing.append(" atau ".join(group))
    if not (supported or missing):
        missing.append(f"Konektivitas sesuai profil ({requirement})")
    return supported, missing


def assess_hardware(product: dict, requirements: tuple[dict, ...]) -> HardwareFit:
    """Nilai kapasitas inti. Produk dengan data kosong diberi status belum terverifikasi."""
    if not requirements:
        return HardwareFit(0, "")
    specs = listing_specifications(product)
    lines = tuple(part.strip() for line in (str(product.get("product_name") or ""), *specs)
                  for part in re.split(r"[;\r\n|]", line))
    fixed = tuple(line for line in lines if not (VARIANTS.search(line) or NEGATED.search(line)))
    scores = {int(re.sub(r"[,.]", "", match[1])) for line in fixed for match in CPU.finditer(line)}
    gpu = tuple(line for line in fixed if GPU_MODEL.search(line))
    facts = {
        "cpu_r23_multi": _unambiguous(scores),
        "ram_gb": _unambiguous(_capacity_values(MEMORY, fixed)),
        "ssd_gb": _unambiguous(_capacity_values(SSD, fixed)),
        "gpu_vram_gb": _unambiguous(_capacity_values(VRAM, fixed) | _capacity_values(GPU_WITH_MEMORY, gpu)) if gpu else None,
    }
    labels = {"cpu_r23_multi": "CPU R23 multi", "ram_gb": "RAM GB", "ssd_gb": "SSD GB", "gpu_vram_gb": "VRAM dedicated GB"}
    standard_gaps: list[str] = []
    for tier in sorted(requirements, key=lambda tier: tier["tier"] != "STANDARD"):
        needed = {key: value for key, value in facts.items() if tier[key] > 0}
        missing = [labels[key] for key, value in needed.items() if value is None]
        below = [f"{labels[key]} {value:g} < {tier[key]}" for key, value in needed.items()
                 if value is not None and value < tier[key]]
        confirmed = [f"{labels[key]} {value:g} (target {tier[key]})" for key, value in needed.items()
                     if value is not None and value >= tier[key]]
        if display := tier.get("display"):
            base_display = display.split(";")[0]
            display_ok, display_unknown, display_below = _display_fit(base_display, fixed)
            confirmed += display_ok
            missing += display_unknown
            below += display_below
            if tier["tier"] == "STANDARD":
                for label, expected, evidence in (
                    ("Kalibrasi warna layar", r"akurasi warna|berwarna akurat", r"factory.calibrated|kalibrasi pabrik"),
                    ("Cakupan sRGB", r"srgb", r"\d{2,3}\s*%\s*srgb"),
                ):
                    if re.search(expected, display, re.I):
                        (confirmed if any(re.search(evidence, line, re.I) for line in fixed) else missing).append(label)
        if connectivity := tier.get("connectivity"):
            connectivity_ok, connectivity_unknown = _connectivity_fit(connectivity.split(";")[0], fixed)
            confirmed += connectivity_ok
            missing += connectivity_unknown
        gaps = [*below, *(f"Belum terverifikasi: {key}" for key in missing)]
        if not gaps:
            rank = 2 if tier["tier"] == "STANDARD" else 1
            return HardwareFit(rank, f"Memenuhi persyaratan {tier['tier']}", (*confirmed, *standard_gaps))
        if tier["tier"] == "STANDARD" and len(requirements) > 1:
            standard_gaps = [f"Standard · {gap}" for gap in gaps]
        elif below:
            return HardwareFit(-1, f"Di bawah {tier['tier']}", tuple(gaps))
        else:
            model = next((match[0] for line in fixed if (match := CPU_MODEL.search(line))), None)
            model_details = (f"Model CPU pada listing: {model}",) if model and facts["cpu_r23_multi"] is None else ()
            return HardwareFit(0, "Spesifikasi belum terverifikasi",
                               (*(f"Terverifikasi: {value}" for value in confirmed), *model_details, *gaps))
    return HardwareFit(0, "Spesifikasi belum terverifikasi", tuple(standard_gaps))
