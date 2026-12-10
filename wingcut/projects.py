"""Named wing projects.

Older FoamCutter files in ``projects/`` use a different set of keys. Opening one
translates those keys. Saving writes the current job, and only when asked.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .model import JobSpec

REPO = Path(__file__).resolve().parents[1]
PROJECTS_DIR = REPO / "projects"

_CUT_MODES = {
    "full (closed)": "core",
    "whole core": "core",
    "core": "core",
    "upper only": "top",
    "top mold": "top",
    "top": "top",
    "lower only": "bottom",
    "bottom mold": "bottom",
    "bottom": "bottom",
}


@dataclass
class ProjectDocument:
    spec: JobSpec
    auto_width: bool
    le_margin: float
    view: str | None = None
    show_travel: bool | None = None
    notes: list[str] = field(default_factory=list)
    legacy: bool = False


def projects_dir() -> Path:
    return PROJECTS_DIR


def project_files() -> list[Path]:
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"), key=lambda path: path.stem.lower())


def dump_project(spec: JobSpec, *, auto_width: bool, le_margin: float, view: str, show_travel: bool) -> dict:
    data = spec.to_json()
    data["auto_width"] = auto_width
    data["le_margin"] = le_margin
    data["view"] = view
    data["show_travel"] = show_travel
    if auto_width:
        data["foam_width"] = 0.0
        data["le_margin"] = le_margin
    return data


def load_document(data: dict, *, repo: Path | None = None) -> ProjectDocument:
    if not isinstance(data, dict):
        raise ValueError("Project file is not a JSON object.")
    root = repo or REPO
    if _is_legacy(data):
        return _load_legacy(data, root)
    spec = JobSpec.from_json(data)
    spec.points = int(round(float(spec.points)))
    if spec.source == "file":
        spec.dat_path = resolve_dat(spec.dat_path, root)
    auto_width = bool(data["auto_width"]) if "auto_width" in data else spec.foam_width <= 0
    le_margin = _num(data, "le_margin", spec.le_margin)
    if auto_width:
        spec.foam_width = 0.0
        spec.le_margin = le_margin
    else:
        spec.le_margin = 0.0
    view = data.get("view")
    travel = data.get("show_travel")
    return ProjectDocument(
        spec=spec,
        auto_width=auto_width,
        le_margin=le_margin,
        view=view if isinstance(view, str) else None,
        show_travel=bool(travel) if travel is not None else None,
        legacy=False,
    )


def resolve_dat(path: str, repo: Path | None = None) -> str:
    """Find an airfoil file that moved off an old machine, or a bare file name."""
    text = (path or "").strip()
    if not text:
        return ""
    root = repo or REPO
    candidate = Path(text)
    if candidate.is_file():
        return str(candidate)
    name = Path(text.replace("\\", "/")).name
    for folder in (root, root / "Airfoils", Path.cwd()):
        direct = folder / text if folder == Path.cwd() or not candidate.is_absolute() else None
        options = [folder / name]
        if direct is not None:
            options.insert(0, folder / text)
        for option in options:
            if option.is_file():
                return str(option)
    return text


def _is_legacy(data: dict) -> bool:
    if "source" in data:
        return False
    return any(key in data for key in ("airfoil_type", "span_length", "feedrate", "selected_dat", "naca_code"))


def _load_legacy(data: dict, repo: Path) -> ProjectDocument:
    notes: list[str] = []
    kind = str(data.get("airfoil_type", "")).strip().lower()
    if kind.startswith("naca"):
        source = "naca"
    elif kind.startswith("file") or str(data.get("selected_dat", "")).strip():
        source = "file"
    else:
        source = "naca"

    span = _legacy_span(data, notes)
    root_offset = _num(data, "root_offset", 150.0)
    tower = _legacy_tower(data, span, root_offset, notes)
    foam_width = _optional(data, "foam_width")
    auto_width = foam_width is None or foam_width <= 0
    kerf = _legacy_kerf(data)
    tip_back = _optional(data, "offset_a")
    te_margin = _num(data, "offset_x", 10.0 if tip_back is None else tip_back)
    mode = _CUT_MODES.get(str(data.get("cut_mode", "Full (closed)")).strip().lower(), "core")
    dat_path = resolve_dat(str(data.get("selected_dat", "")), repo) if source == "file" else ""

    spec = JobSpec(
        source=source,
        naca=str(data.get("naca_code", "2412")).strip() or "2412",
        dat_path=dat_path,
        points=max(8, int(round(_num(data, "num_points", 100)))),
        root_chord=_num(data, "root_chord", 200.0),
        tip_chord=_num(data, "tip_chord", 150.0),
        span=span,
        washout=_num(data, "washout", 0.0),
        root_thickness_pct=_num(data, "root_thickness_change", 0.0),
        tip_thickness_pct=_num(data, "tip_thickness_change", 0.0),
        mode=mode,
        kerf=kerf,
        front_gap=2.0,
        te_margin=te_margin,
        le_margin=0.0 if not auto_width else 15.0,
        foam_height=_num(data, "foam_height", 50.0),
        foam_width=0.0 if auto_width else foam_width,
        tower_separation=tower,
        root_offset=root_offset,
        feed=_num(data, "feedrate", 200.0),
        warmup_s=5.0,
        side=_legacy_side(data),
    )
    _legacy_notes(data, te_margin, notes)
    return ProjectDocument(
        spec=spec,
        auto_width=auto_width,
        le_margin=15.0,
        notes=notes,
        legacy=True,
    )


def _legacy_span(data: dict, notes: list[str]) -> float:
    span = _optional(data, "span_length")
    depth = _optional(data, "foam_depth")
    if span is None:
        return 600.0 if depth is None else depth
    if depth is not None and abs(depth - span) > 0.1:
        notes.append(f"Old block depth was {depth:g} mm. Span here is {span:g} mm.")
    return span


def _legacy_tower(data: dict, span: float, root_offset: float, notes: list[str]) -> float:
    slider = _optional(data, "slider_separation")
    if slider is not None and slider > 0:
        return slider
    wire = _optional(data, "wire_length")
    if wire is not None and wire > 0 and wire + 1e-6 >= max(span, span + root_offset):
        return wire
    if wire is not None and wire > span:
        return wire
    if wire is not None:
        notes.append(f"Old wire length {wire:g} mm is not the tower gap. Tower separation is 900 mm.")
    else:
        notes.append("Tower separation was not in this file. Using 900 mm.")
    return 900.0


def _legacy_kerf(data: dict) -> float:
    if "kerf_enable" in data and not _as_bool(data.get("kerf_enable"), default=True):
        return 0.0
    kerf = _optional(data, "kerf")
    if kerf is None:
        return 0.0
    units = str(data.get("kerf_units", "mm")).strip().lower()
    if units.startswith("in"):
        kerf *= 25.4
    return max(0.0, kerf)


def _legacy_side(data: dict) -> str:
    side = str(data.get("wing_type", "")).strip().lower()
    if side == "left":
        return "left"
    return "right"


def _legacy_notes(data: dict, te_margin: float, notes: list[str]) -> None:
    offset_y = _optional(data, "offset_y") or 0.0
    offset_z = _optional(data, "offset_z") or 0.0
    if abs(offset_y) > 0.05 or abs(offset_z) > 0.05:
        notes.append(
            f"The old file shifted the root section by {offset_y:g} mm and the tip by {offset_z:g} mm. "
            "Those shifts are not applied. The section sits in the middle of the block."
        )
    offset_a = _optional(data, "offset_a")
    if offset_a is not None and abs(offset_a - te_margin) > 0.05:
        notes.append(
            f"The old tip back offset was {offset_a:g} mm. Both faces use the back land of {te_margin:g} mm."
        )
    holes = str(data.get("lightning_holes", "")).strip()
    spars = str(data.get("spars", "")).strip()
    if holes or spars:
        notes.append("Lightning holes and spars from the old file are not in this cut.")


def _num(data: dict, key: str, default: float) -> float:
    value = _optional(data, key)
    return default if value is None else value


def _optional(data: dict, key: str) -> float | None:
    if key not in data or data[key] in (None, ""):
        return None
    try:
        return float(data[key])
    except (TypeError, ValueError):
        return None


def _as_bool(value, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return default
