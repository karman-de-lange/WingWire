"""Shared numbers for a wing job and the picture of one cut."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict

Point = tuple[float, float]

MODE_CORE = "core"
MODE_TOP = "top"
MODE_BOTTOM = "bottom"
MODES = (MODE_CORE, MODE_TOP, MODE_BOTTOM)

MODE_LABELS = {
    MODE_CORE: "Whole core",
    MODE_TOP: "Top mold",
    MODE_BOTTOM: "Bottom mold",
}

SIDE_RIGHT = "right"
SIDE_LEFT = "left"
SIDES = (SIDE_RIGHT, SIDE_LEFT)


@dataclass
class Airfoil:
    name: str
    upper: list[Point]  # LE -> TE, chord units, y up
    lower: list[Point]


@dataclass
class JobSpec:
    source: str = "naca"
    naca: str = "2412"
    dat_path: str = ""
    points: int = 80
    root_chord: float = 200.0
    tip_chord: float = 150.0
    side: str = SIDE_RIGHT
    span: float = 600.0
    washout: float = 0.0
    tip_shift: float = 0.0  # mm toward the leading edge, after washout. 0 keeps the trailing edges in line.
    root_thickness_pct: float = 0.0
    tip_thickness_pct: float = 0.0
    mode: str = MODE_CORE
    kerf: float = 0.8
    front_gap: float = 2.0
    te_margin: float = 12.0
    le_margin: float = 15.0
    foam_height: float = 50.0
    foam_width: float = 0.0  # 0 = fit the chord plus the margins
    tower_separation: float = 900.0
    root_offset: float = 150.0
    feed: float = 200.0
    warmup_s: float = 5.0

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict) -> "JobSpec":
        known = {f.name for f in cls.__dataclass_fields__.values()}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class FaceGeom:
    """One foam face, in machine millimetres. x = 0 is the trailing-edge side of the block."""

    airfoil: list[Point]
    finished: list[Point]
    wire: list[Point]
    kerf_edges: list[list[Point]] = field(default_factory=list)
    mate_finished: list[Point] = field(default_factory=list)
    le: Point = (0.0, 0.0)
    te: Point = (0.0, 0.0)


@dataclass
class CutPlan:
    summary: str
    gcode: str
    warnings: list[str]
    error: str | None
    foam_width: float
    foam_height: float
    mode: str
    root: FaceGeom | None
    tip: FaceGeom | None
    carriage_root: list[Point] = field(default_factory=list)
    carriage_tip: list[Point] = field(default_factory=list)
    moves: list = field(default_factory=list)
    span: float = 0.0
    root_offset: float = 0.0
    tower_separation: float = 0.0
    side: str = SIDE_RIGHT
