"""Build the finished face and the wire centerline for one foam face.

Part space: leading edge at x = 0, trailing edge at x = chord, y up.
Machine space: x = 0 is the trailing-edge side of the block, y is unchanged.

The wire is the finished face shifted half a kerf into the waste. The foam
that remains then matches the finished face. For the molds, that face includes
a flat land behind the trailing edge (where the two blocks clamp) and a front
line that leaves the typed gap ahead of the nose.
"""

from __future__ import annotations

import math

from .geometry import Point, offset_polyline, rotate, to_machine, translate
from .model import MODE_BOTTOM, MODE_CORE, MODE_TOP, Airfoil

Surface = tuple[list[Point], list[Point]]


def place_surface(foil: Airfoil, chord: float, thickness_pct: float, foam_height: float, washout_deg: float) -> Surface:
    """Scale to millimetres, centre vertically in the block, then rotate washout about the trailing edge."""
    scale_y = chord * (1.0 + thickness_pct / 100.0)
    upper = [(x * chord, y * scale_y) for x, y in foil.upper]
    lower = [(x * chord, y * scale_y) for x, y in foil.lower]
    ys = [y for _, y in upper + lower]
    dy = foam_height / 2.0 - (min(ys) + max(ys)) / 2.0
    upper = translate(upper, 0.0, dy)
    lower = translate(lower, 0.0, dy)
    if abs(washout_deg) > 1e-9:
        theta = math.radians(washout_deg)
        pivot = upper[-1]
        upper = rotate(upper, pivot, theta)
        lower = rotate(lower, pivot, theta)
    return upper, lower


def closed_airfoil(upper: list[Point], lower: list[Point]) -> list[Point]:
    """CCW outline: trailing edge, over the top to the nose, back along the bottom."""
    return list(reversed(upper)) + lower[1:-1]


def build_face(
    upper: list[Point],
    lower: list[Point],
    *,
    chord: float,
    foam_width: float,
    te_margin: float,
    mode: str,
    kerf: float,
    front_gap: float,
) -> tuple[list[Point], list[Point], list[Point]]:
    """Return (airfoil, finished face, wire) in machine coordinates."""
    airfoil = to_machine(closed_airfoil(upper, lower), chord, te_margin)
    if mode == MODE_CORE:
        finished = list(airfoil)
        wire = _core_wire(upper, lower, chord, te_margin, kerf)
        return airfoil, finished, wire
    if mode not in (MODE_TOP, MODE_BOTTOM):
        raise ValueError(f"Unknown cut: {mode}")
    finished_part = _mold_finished(upper, lower, chord, foam_width, te_margin, mode, front_gap)
    distance = kerf / 2.0 if mode == MODE_TOP else -kerf / 2.0
    wire_part = offset_polyline(finished_part, distance, closed=False)
    finished = to_machine(finished_part, chord, te_margin)
    wire = to_machine(wire_part, chord, te_margin)
    return airfoil, finished, wire


def _core_wire(upper: list[Point], lower: list[Point], chord: float, te_margin: float, kerf: float) -> list[Point]:
    contour = closed_airfoil(upper, lower)
    # Left of this CCW walk points into the core. Negative distance moves the wire into the waste.
    offset = offset_polyline(contour, -kerf / 2.0, closed=True)
    back_x = chord + te_margin
    entry = (back_x, offset[0][1])
    part = [entry, *offset, offset[0], entry]
    return to_machine(part, chord, te_margin)


def _mold_finished(
    upper: list[Point],
    lower: list[Point],
    chord: float,
    foam_width: float,
    te_margin: float,
    mode: str,
    front_gap: float,
) -> list[Point]:
    surface = upper if mode == MODE_TOP else lower
    te = surface[-1]
    le = surface[0]
    y_te = te[1]
    y_front = (y_te - front_gap) if mode == MODE_TOP else y_te
    back_x = chord + te_margin
    front_x = chord + te_margin - foam_width
    # Travel from the back land, along the surface toward the nose, then out the front.
    points: list[Point] = [(back_x, y_te)]
    points.extend(reversed(surface))
    if mode == MODE_TOP:
        points.append((le[0], y_front))
    points.append((front_x, y_front))
    return points
