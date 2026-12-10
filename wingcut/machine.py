"""Tower compensation. The wire is a straight line between the two carriages.

The foam faces sit inboard of the towers. Carriage travel is solved so the
wire passes through the requested point on each foam face:

    P(f) = (1 - f) * P_root_carriage + f * P_tip_carriage

with f = 0 at the root tower and f = 1 at the tip tower.
"""

from __future__ import annotations

from .geometry import Point


def validate(separation: float, root_offset: float, span: float) -> None:
    if separation <= 0:
        raise ValueError("Tower separation must be positive.")
    if root_offset < 0:
        raise ValueError("Root offset must be zero or positive.")
    if span <= 0:
        raise ValueError("Span must be positive.")
    if root_offset + span > separation + 1e-6:
        room = separation - root_offset
        raise ValueError(
            f"The block is {span:.1f} mm long and starts {root_offset:.1f} mm from the root tower, "
            f"but the towers are only {separation:.1f} mm apart. "
            f"Shorten the span or the offset (room left is {room:.1f} mm)."
        )


def carriages(
    root_face: list[Point],
    tip_face: list[Point],
    separation: float,
    root_offset: float,
    span: float,
) -> tuple[list[Point], list[Point]]:
    """Invert the wire line. Returns (root carriage, tip carriage) paired point for point."""
    if len(root_face) != len(tip_face):
        raise ValueError(
            f"Root and tip paths have different point counts ({len(root_face)} and {len(tip_face)})."
        )
    validate(separation, root_offset, span)
    if abs(root_offset) < 1e-9 and abs(span - separation) < 1e-6:
        return list(root_face), list(tip_face)
    o = root_offset / separation
    t = (root_offset + span) / separation
    alpha, beta, gamma, delta = 1.0 - o, o, 1.0 - t, t
    det = alpha * delta - beta * gamma
    if abs(det) < 1e-9:
        raise ValueError("Tower geometry cannot be solved. Check separation, offset, and span.")
    root_c: list[Point] = []
    tip_c: list[Point] = []
    for (xr, yr), (xt, yt) in zip(root_face, tip_face):
        root_c.append(((delta * xr - beta * xt) / det, (delta * yr - beta * yt) / det))
        tip_c.append(((-gamma * xr + alpha * xt) / det, (-gamma * yr + alpha * yt) / det))
    return root_c, tip_c


def project(
    root_carriage: list[Point],
    tip_carriage: list[Point],
    separation: float,
    root_offset: float,
    span: float,
) -> tuple[list[Point], list[Point]]:
    """Wire position at the two foam faces, from carriage positions. Inverse of carriages()."""
    o = root_offset / separation
    t = (root_offset + span) / separation
    root_face: list[Point] = []
    tip_face: list[Point] = []
    for (xr, yr), (xt, yt) in zip(root_carriage, tip_carriage):
        root_face.append(((1.0 - o) * xr + o * xt, (1.0 - o) * yr + o * yt))
        tip_face.append(((1.0 - t) * xr + t * xt, (1.0 - t) * yr + t * yt))
    return root_face, tip_face
