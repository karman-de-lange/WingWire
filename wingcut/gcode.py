"""Emit 4-axis G-code from carriage positions.

X, Y are the root carriage. A, Z are the tip carriage (A horizontal, Z vertical).
Rapids stay above the block. The plunge and the retract are feed moves.
"""

from __future__ import annotations

from dataclasses import dataclass

from .geometry import Point, dist

CLEARANCE_MM = 15.0


@dataclass(frozen=True)
class Move:
    """One position of both carriages. rapid=False is a feed, which cuts."""

    x: float
    y: float
    a: float
    z: float
    rapid: bool


def build_moves(
    root: list[Point],
    tip: list[Point],
    *,
    foam_height: float,
) -> list[Move]:
    """The positions the program visits, including an assumed start at the origin.

    The origin is not written as a G-code line. It is where the first rapid leaves from.
    """
    if not root or len(root) != len(tip):
        raise ValueError("G-code needs a paired root and tip path.")
    safe = foam_height + CLEARANCE_MM
    x0, y0 = root[0]
    a0, z0 = tip[0]
    moves = [
        Move(0.0, 0.0, 0.0, 0.0, True),
        Move(0.0, safe, 0.0, safe, True),
        Move(x0, safe, a0, safe, True),
        Move(x0, y0, a0, z0, False),
    ]
    px, py, pa, pz = x0, y0, a0, z0
    for (x, y), (a, z) in zip(root[1:], tip[1:]):
        if dist((x, y), (px, py)) < 1e-4 and dist((a, z), (pa, pz)) < 1e-4:
            continue
        moves.append(Move(x, y, a, z, False))
        px, py, pa, pz = x, y, a, z
    moves.append(Move(px, safe, pa, safe, False))
    return moves


def emit(
    root: list[Point],
    tip: list[Point],
    *,
    feed: float,
    foam_height: float,
    warmup_s: float,
    comments: list[str],
) -> str:
    moves = build_moves(root, tip, foam_height=foam_height)
    return format_program(moves, feed=feed, warmup_s=warmup_s, comments=comments)


def format_program(moves: list[Move], *, feed: float, warmup_s: float, comments: list[str]) -> str:
    """Format build_moves() output. The leading origin position is not a line of G-code."""
    if len(moves) < 5:
        raise ValueError("Program is too short to format.")
    lines = [f"({line})" for line in comments]
    lines.extend(["G21", "G90", "M3"])
    if warmup_s > 0:
        lines.append(f"G4 P{warmup_s:.0f}")
    path = moves[1:]
    lines.append(f"G0 Y{path[0].y:.3f} Z{path[0].z:.3f}")
    lines.append(f"G0 X{path[1].x:.3f} A{path[1].a:.3f}")
    lines.append(f"G1 Y{path[2].y:.3f} Z{path[2].z:.3f} F{feed:.1f}")
    for move in path[3:-1]:
        lines.append(
            f"G1 X{move.x:.3f} Y{move.y:.3f} Z{move.z:.3f} A{move.a:.3f} F{feed:.1f}"
        )
    end = path[-1]
    lines.append(f"G1 Y{end.y:.3f} Z{end.z:.3f} F{feed:.1f}")
    lines.append("M5")
    return "\n".join(lines) + "\n"
