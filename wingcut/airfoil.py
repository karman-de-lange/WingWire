"""Load and resample airfoils. Surfaces run leading edge to trailing edge, chord 0..1."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from .model import Airfoil


def naca4(code: str, n: int = 80) -> Airfoil:
    """NACA 4-digit section. Thickness uses the closed-trailing-edge polynomial."""
    text = code.strip()
    if len(text) != 4 or not text.isdigit():
        raise ValueError(f"NACA code must be four digits, got {code!r}.")
    m = int(text[0]) / 100.0
    p = int(text[1]) / 10.0
    t = int(text[2:]) / 100.0
    if n < 8:
        raise ValueError("Need at least 8 points along the chord.")

    def camber(x: np.ndarray) -> np.ndarray:
        yc = np.zeros_like(x)
        if p > 0 and m > 0:
            front = x < p
            yc[front] = (m / p**2) * (2 * p * x[front] - x[front] ** 2)
            back = ~front
            yc[back] = (m / (1 - p) ** 2) * (1 - 2 * p + 2 * p * x[back] - x[back] ** 2)
        return yc

    def camber_slope(x: np.ndarray) -> np.ndarray:
        slope = np.zeros_like(x)
        if p > 0 and m > 0:
            front = x < p
            slope[front] = (2 * m / p**2) * (p - x[front])
            back = ~front
            slope[back] = (2 * m / (1 - p) ** 2) * (p - x[back])
        return slope

    beta = np.linspace(0.0, math.pi, n)
    x = (1.0 - np.cos(beta)) / 2.0
    yc = camber(x)
    theta = np.arctan(camber_slope(x))
    yt = 5 * t * (
        0.2969 * np.sqrt(np.clip(x, 0, None))
        - 0.1260 * x
        - 0.3516 * x**2
        + 0.2843 * x**3
        - 0.1015 * x**4
    )
    xu = x - yt * np.sin(theta)
    yu = yc + yt * np.cos(theta)
    xl = x + yt * np.sin(theta)
    yl = yc - yt * np.cos(theta)
    upper = list(zip(xu.tolist(), yu.tolist()))
    lower = list(zip(xl.tolist(), yl.tolist()))
    foil = _normalize(upper, lower, f"NACA {text}")
    return resample(foil, n)


def load_dat(path: str | Path, n: int = 80) -> Airfoil:
    """Read a Selig or Lednicer .dat file and resample it to n stations."""
    file = Path(path)
    if not file.is_file():
        bundled = Path(__file__).resolve().parents[1] / "Airfoils" / file.name
        if bundled.is_file():
            file = bundled
    if not file.is_file():
        raise FileNotFoundError(f"Airfoil file not found: {file}")
    lines = file.read_text(errors="replace").splitlines()
    name = file.stem
    rows: list[tuple[float, float]] = []
    for line in lines:
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            rows.append((float(parts[0]), float(parts[1])))
        except ValueError:
            if not rows:
                name = line.strip() or name
            continue
    if len(rows) < 4:
        raise ValueError(f"No airfoil coordinates in {file.name}.")
    upper, lower = _split_rows(rows)
    if len(upper) < 2 or len(lower) < 2:
        raise ValueError(f"Could not split upper and lower surfaces in {file.name}.")
    return resample(_normalize(upper, lower, name), n)


def resample(foil: Airfoil, n: int) -> Airfoil:
    """Sample both surfaces at the same cosine stations so root and tip points pair up."""
    if n < 8:
        raise ValueError("Need at least 8 points along the chord.")
    beta = np.linspace(0.0, math.pi, n)
    xs = (1.0 - np.cos(beta)) / 2.0
    yu = _interp_surface(foil.upper, xs)
    yl = _interp_surface(foil.lower, xs)
    y_le = 0.5 * (yu[0] + yl[0])
    y_te = 0.5 * (yu[-1] + yl[-1])
    yu[0] = yl[0] = y_le
    yu[-1] = yl[-1] = y_te
    upper = list(zip(xs.tolist(), yu.tolist()))
    lower = list(zip(xs.tolist(), yl.tolist()))
    return Airfoil(foil.name, upper, lower)


def thickness_fraction(foil: Airfoil) -> float:
    return max(yu - yl for (_, yu), (_, yl) in zip(foil.upper, foil.lower))


def _interp_surface(points: list[tuple[float, float]], xs: np.ndarray) -> np.ndarray:
    ordered = sorted(points, key=lambda p: p[0])
    ux: list[float] = []
    uy: list[float] = []
    for x, y in ordered:
        if ux and x <= ux[-1] + 1e-9:
            uy[-1] = 0.5 * (uy[-1] + y)
            continue
        ux.append(x)
        uy.append(y)
    if len(ux) < 2:
        raise ValueError("Airfoil surface needs at least two distinct x stations.")
    return np.interp(xs, np.array(ux), np.array(uy))


def _split_rows(rows: list[tuple[float, float]]) -> tuple[list, list]:
    a, b = rows[0]
    looks_like_counts = (
        a >= 2
        and b >= 2
        and abs(a - round(a)) < 1e-3
        and abs(b - round(b)) < 1e-3
    )
    if looks_like_counts:
        nu, nl = int(round(a)), int(round(b))
        coords = rows[1:]
        if len(coords) < nu + nl:
            raise ValueError(f"Lednicer header asked for {nu}+{nl} points, file has {len(coords)}.")
        return coords[:nu], coords[nu:nu + nl]
    return _split_selig_or_lednicer(rows)


def _split_selig_or_lednicer(coords: list[tuple[float, float]]) -> tuple[list, list]:
    # Lednicer without a count line runs LE→TE, then jumps back to the leading edge.
    # A real Selig file walks through the nose in small steps and never jumps like that.
    for i in range(1, len(coords)):
        prev_x, this_x = coords[i - 1][0], coords[i][0]
        if prev_x > 0.8 and this_x < 0.1 and prev_x - this_x > 0.4:
            upper, lower = coords[:i], coords[i:]
            if upper[0][0] > upper[-1][0]:
                upper = list(reversed(upper))
            return upper, lower
    le_i = min(range(len(coords)), key=lambda i: (coords[i][0], i))
    upper = list(reversed(coords[: le_i + 1]))
    lower = coords[le_i:]
    return upper, lower


def _normalize(upper: list, lower: list, name: str) -> Airfoil:
    xs = [p[0] for p in upper + lower]
    min_x, max_x = min(xs), max(xs)
    span = max_x - min_x
    if span < 1e-9:
        raise ValueError(f"Airfoil {name} has no chord.")

    def conv(p: tuple[float, float]) -> tuple[float, float]:
        return ((p[0] - min_x) / span, p[1] / span)

    upper_n = [conv(p) for p in upper]
    lower_n = [conv(p) for p in lower]
    if upper_n[0][0] > upper_n[-1][0]:
        upper_n = list(reversed(upper_n))
    if lower_n[0][0] > lower_n[-1][0]:
        lower_n = list(reversed(lower_n))
    return Airfoil(name, upper_n, lower_n)
