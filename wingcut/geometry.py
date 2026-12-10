"""Point helpers. Offsets keep one output point per input point so root and tip stay paired."""

from __future__ import annotations

import math

Point = tuple[float, float]


def dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def translate(points: list[Point], dx: float, dy: float) -> list[Point]:
    return [(x + dx, y + dy) for x, y in points]


def rotate(points: list[Point], pivot: Point, radians: float) -> list[Point]:
    """Rotate about pivot. Positive radians is nose-down when the nose is left of the pivot."""
    c = math.cos(radians)
    s = math.sin(radians)
    px, py = pivot
    out: list[Point] = []
    for x, y in points:
        dx, dy = x - px, y - py
        out.append((px + dx * c - dy * s, py + dx * s + dy * c))
    return out


def signed_area(points: list[Point]) -> float:
    if len(points) < 3:
        return 0.0
    area = 0.0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return area / 2.0


def bbox(points: list[Point]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), max(xs), min(ys), max(ys)


def _left_normal(a: Point, b: Point) -> Point | None:
    vx, vy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(vx, vy)
    if length < 1e-9:
        return None
    return (-vy / length, vx / length)


def offset_polyline(points: list[Point], distance: float, *, closed: bool) -> list[Point]:
    """Shift a polyline. Positive distance moves each point to the left of travel.

    Miter length is clamped so a sharp trailing edge cannot throw a spike, and the
    output has the same number of points as the input.
    """
    if len(points) < 2 or abs(distance) < 1e-12:
        return list(points)
    pts = list(points)
    if closed and dist(pts[0], pts[-1]) < 1e-9:
        pts = pts[:-1]
    n = len(pts)
    if n < 2:
        return list(points)

    def edge_normal(i: int, j: int) -> Point | None:
        return _left_normal(pts[i], pts[j])

    out: list[Point] = []
    for i in range(n):
        if closed:
            n_in = edge_normal((i - 1) % n, i)
            n_out = edge_normal(i, (i + 1) % n)
        elif i == 0:
            n_in = None
            n_out = edge_normal(0, 1)
        elif i == n - 1:
            n_in = edge_normal(n - 2, n - 1)
            n_out = None
        else:
            n_in = edge_normal(i - 1, i)
            n_out = edge_normal(i, i + 1)

        if n_in is None and n_out is None:
            out.append(pts[i])
            continue
        if n_in is None:
            nx, ny = n_out  # type: ignore[misc]
        elif n_out is None:
            nx, ny = n_in
        else:
            nx, ny = n_in[0] + n_out[0], n_in[1] + n_out[1]
            length = math.hypot(nx, ny)
            if length < 1e-9:
                nx, ny = n_in
            else:
                nx, ny = nx / length, ny / length
                dot = nx * n_in[0] + ny * n_in[1]
                dot = max(dot, 0.35)
                nx, ny = nx / dot, ny / dot
        out.append((pts[i][0] + nx * distance, pts[i][1] + ny * distance))
    return out


def to_machine(points: list[Point], chord: float, te_margin: float) -> list[Point]:
    """Part x (LE = 0, TE = chord) to machine x (TE side at te_margin, LE further along +X)."""
    return [(te_margin + (chord - x), y) for x, y in points]
