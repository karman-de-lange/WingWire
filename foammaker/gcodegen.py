"""Simple G-code generator for foam cutting shapes."""
from typing import List, Tuple, Optional
import math
import re
import numpy as np
from . import config

Point = Tuple[float, float]

CUT_MODE_UPPER = "Upper Only"
CUT_MODE_LOWER = "Lower Only"
CUT_MODE_BOTH = "Both (Upper then Lower)"
CUT_MODE_FULL = "Full (closed)"


def offset_points(points: List[Point], offset_distance: float, closed: bool = True) -> List[Point]:
    """Offset a list of points inward by offset_distance. Assumes counterclockwise winding for closed shapes."""
    if not points or offset_distance == 0:
        return points
    n = len(points)
    if n < 3 and closed:
        return points  # Can't offset with less than 3 points
    offset_points = []
    for i in range(n):
        prev_i = (i - 1) % n if closed else max(0, i - 1)
        next_i = (i + 1) % n if closed else min(n - 1, i + 1)
        prev = points[prev_i]
        curr = points[i]
        next_p = points[next_i]
        
        # Vector from prev to curr
        v1x = curr[0] - prev[0]
        v1y = curr[1] - prev[1]
        # Vector from curr to next
        v2x = next_p[0] - curr[0]
        v2y = next_p[1] - curr[1]
        
        # Perpendicular to v1 (rotate 90 degrees counterclockwise for inward offset)
        p1x = -v1y
        p1y = v1x
        # Normalize
        len1 = (p1x**2 + p1y**2)**0.5
        if len1 > 0:
            p1x /= len1
            p1y /= len1
        
        # Perpendicular to v2
        p2x = -v2y
        p2y = v2x
        len2 = (p2x**2 + p2y**2)**0.5
        if len2 > 0:
            p2x /= len2
            p2y /= len2
        
        # Average perpendicular
        px = (p1x + p2x) / 2
        py = (p1y + p2y) / 2
        len_p = (px**2 + py**2)**0.5
        if len_p > 0:
            px /= len_p
            py /= len_p
        
        # Offset inward (for counterclockwise, inward is in direction of perpendicular)
        offset_points.append((curr[0] + px * offset_distance, curr[1] + py * offset_distance))
    
    return offset_points


def load_airfoil_from_dat(path: str) -> tuple[List[Tuple[float, float]], List[Tuple[float, float]]]:
    """Load airfoil coordinates from a .dat file.
    Assumes format: first line name, then x y pairs.
    Splits into upper and lower surfaces assuming upper from TE to LE, lower from LE to TE."""
    try:
        upper = []
        lower = []
        with open(path, 'r') as f:
            lines = f.readlines()
        if len(lines) < 3:
            raise ValueError(f"Invalid .dat file format: insufficient lines in {path}")
        # Skip first line (name) and second line (header)
        data_lines = lines[2:]
        coords = []
        for line_num, line in enumerate(data_lines, start=3):
            parts = line.strip().split()
            if len(parts) >= 2:
                try:
                    x = float(parts[0])
                    y = float(parts[1])
                    coords.append((x, y))
                except ValueError:
                    raise ValueError(f"Invalid coordinate data in {path} at line {line_num}: {line.strip()}")
        if not coords:
            raise ValueError(f"No valid coordinates found in {path}")
        # Split at second leading edge (x ≈ 0) to handle uneven upper/lower point counts
        split_idx = None
        for i in range(1, len(coords)):
            if coords[i][0] < coords[i-1][0]:
                split_idx = i
                break
        if split_idx is None:
            split_idx = len(coords) // 2
        upper = coords[:split_idx]
        lower = coords[split_idx:]
        return upper, lower
    except FileNotFoundError:
        raise FileNotFoundError(f"Airfoil .dat file not found: {path}")
    except Exception as e:
        raise ValueError(f"Error loading airfoil from {path}: {e}")

# Load Clark-Y airfoil
CLARK_Y_UPPER, CLARK_Y_LOWER = load_airfoil_from_dat(config.CLARK_Y_DAT)


def _resolve_airfoil(upper=None, lower=None):
    if upper is None:
        upper = CLARK_Y_UPPER
    if lower is None:
        lower = CLARK_Y_LOWER
    return upper, lower


def _thickness_scale(upper, lower, thickness):
    max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
    return thickness / max_t if max_t > 0 else 1.0


def _normalize_and_flip(points: List[Point], upper, lower, chord: float, thickness: float, scale_t: float) -> List[Point]:
    """Normalize thickness to 0..thickness and flip so TE is at x=0."""
    upper_scaled = [(x * chord, y * scale_t) for x, y in upper]
    lower_scaled = [(x * chord, y * scale_t) for x, y in lower]
    min_y = min(y for _, y in upper_scaled + lower_scaled)
    max_y = max(y for _, y in upper_scaled + lower_scaled)
    span = max_y - min_y
    if span > 0:
        points = [(x, (y - min_y) * thickness / span) for x, y in points]
    return [(chord - x, y) for x, y in points]


def get_upper_surface_points(chord: float, thickness: float, upper: List[Tuple[float, float]] = None, lower: List[Tuple[float, float]] = None) -> List[Point]:
    """Open upper-surface path TE -> LE for a single hot-wire pass."""
    upper, lower = _resolve_airfoil(upper, lower)
    scale_t = _thickness_scale(upper, lower, thickness)
    points = [(x * chord, y * scale_t) for x, y in reversed(upper)]
    return _normalize_and_flip(points, upper, lower, chord, thickness, scale_t)


def get_lower_surface_points(chord: float, thickness: float, upper: List[Tuple[float, float]] = None, lower: List[Tuple[float, float]] = None) -> List[Point]:
    """Open lower-surface path LE -> TE for a single hot-wire pass."""
    upper, lower = _resolve_airfoil(upper, lower)
    scale_t = _thickness_scale(upper, lower, thickness)
    points = [(x * chord, y * scale_t) for x, y in lower]
    return _normalize_and_flip(points, upper, lower, chord, thickness, scale_t)


def get_airfoil_points(chord: float, thickness: float, upper: List[Tuple[float, float]] = None, lower: List[Tuple[float, float]] = None, is_naca: bool = False) -> List[Point]:
    """Generate closed airfoil contour (upper + lower) scaled to chord and thickness."""
    upper_pts = get_upper_surface_points(chord, thickness, upper, lower)
    lower_pts = get_lower_surface_points(chord, thickness, upper, lower)
    if lower_pts and upper_pts and lower_pts[0] == upper_pts[-1]:
        return upper_pts + lower_pts[1:]
    return upper_pts + lower_pts


def interpolate_at_span(span_pos: float, span_length: float, root_value: float, tip_value: float) -> float:
    """Linear interpolation between root and tip along span."""
    if span_length <= 0:
        return root_value
    t = max(0.0, min(1.0, span_pos / span_length))
    return root_value + t * (tip_value - root_value)
 

def get_naca_airfoil(code: str, num_points: int = 100) -> Tuple[List[Point], List[Point]]:
    """Generate upper (LE->TE) and lower (LE->TE) coordinates for NACA 4-digit airfoil."""
    if len(code) != 4 or not code.isdigit():
        raise ValueError(f"Invalid NACA 4-digit code: {code}")
    m = int(code[0]) / 100.0
    p = int(code[1]) / 10.0
    t = int(code[2:]) / 100.0

    def camber(x: np.ndarray) -> np.ndarray:
        yc = np.zeros_like(x)
        if p > 0:
            mask1 = x < p
            yc[mask1] = (m / p**2) * (2 * p * x[mask1] - x[mask1]**2)
            mask2 = x >= p
            yc[mask2] = (m / (1 - p)**2) * (1 - 2 * p + 2 * p * x[mask2] - x[mask2]**2)
        return yc

    def camber_prime(x: np.ndarray) -> np.ndarray:
        dyc_dx = np.zeros_like(x)
        if p > 0:
            mask1 = x < p
            dyc_dx[mask1] = (2 * m / p**2) * (p - x[mask1])
            mask2 = x >= p
            dyc_dx[mask2] = (2 * m / (1 - p)**2) * (p - x[mask2])
        return dyc_dx

    def thickness(x: np.ndarray) -> np.ndarray:
        xt = np.sqrt(x)
        return 5 * t * (0.2969 * xt - 0.1260 * xt**2 - 0.3516 * xt**3 + 0.2843 * xt**4 - 0.1015 * xt**5)

    x = np.linspace(0, 1, num_points // 2 + 1)
    yc = camber(x)
    dyc_dx = camber_prime(x)
    yt = thickness(x)
    theta = np.arctan(dyc_dx)
    xu = x - yt * np.sin(theta)
    yu = yc + yt * np.cos(theta)
    xl = x + yt * np.sin(theta)
    yl = yc - yt * np.cos(theta)

    upper = list(zip(xu, yu))  # LE->TE
    lower = list(zip(xl, yl))  # LE->TE
    return upper, lower

def header(feedrate: float = config.HEADER_FEEDRATE) -> List[str]:
    return [
        "G21",
        "G17",
        "G90",
        "M3"
    ]


def footer() -> List[str]:
    return ["M5"]


def _append_safe_home(lines: List[str], foam_width: float, foam_height: float, feedrate: float,
                      current_x: float, current_y: float, current_z: float, current_a: float
                      ) -> Tuple[float, float, float, float]:
    """Return to machine home; rapids stay above the foam, descent at home is a feed move."""
    safe = _safe_travel_height(foam_height)
    if current_y < safe - 1e-6 or current_z < safe - 1e-6:
        block_end = max(foam_width, current_x, current_a)
        current_x, current_y, current_z, current_a = _raise_to_safe_height(
            lines, foam_height, feedrate, current_x, current_y, current_z, current_a,
            travel_x=block_end,
        )
    if abs(current_x) > 1e-6 or abs(current_a) > 1e-6:
        lines.append(_g0_move(x=0, a=0))
        current_x = current_a = 0.0
    if current_y > 1e-6 or current_z > 1e-6:
        lines.append(_g1_move(y=0, z=0, f=feedrate))
        current_y = current_z = 0.0
    return current_x, current_y, current_z, current_a


def _coords_string(x: float = None, y: float = None, z: float = None, a: float = None, f: float = None) -> str:
    parts = []
    if x is not None:
        parts.append(f"X{x:.4f}")
    if y is not None:
        parts.append(f"Y{y:.4f}")
    if z is not None:
        parts.append(f"Z{z:.4f}")
    if a is not None:
        parts.append(f"A{a:.4f}")
    if f is not None:
        parts.append(f"F{f:.1f}")
    return " ".join(parts)


def _g0_move(x: float = None, y: float = None, z: float = None, a: float = None) -> str:
    coords = _coords_string(x=x, y=y, z=z, a=a)
    return f"G0 {coords}" if coords else ""


def _g1_move(x: float = None, y: float = None, z: float = None, a: float = None, f: float = None) -> str:
    coords = _coords_string(x=x, y=y, z=z, a=a, f=f)
    return f"G1 {coords}" if coords else ""


def _safe_travel_height(foam_height: float) -> float:
    return foam_height + config.RAPID_CLEARANCE


def _inside_foam_block(y: float, z: float, foam_height: float) -> bool:
    """True when Y or Z is inside the foam block thickness envelope (0..foam_height)."""
    eps = 1e-6
    return (-eps <= y <= foam_height + eps) or (-eps <= z <= foam_height + eps)


def _raise_to_safe_height(lines: List[str], foam_height: float, feedrate: float,
                          current_x: float, current_y: float, current_z: float, current_a: float,
                          *, travel_x: float = None) -> Tuple[float, float, float, float]:
    """Feed straight up to safe height, then rapid horizontally above the foam only."""
    safe = _safe_travel_height(foam_height)

    if current_y < safe - 1e-6 or current_z < safe - 1e-6:
        lines.append(_g1_move(y=safe, z=safe, f=feedrate))
        current_y = current_z = safe

    if travel_x is not None:
        tx = travel_x
        if abs(current_x - tx) > 1e-6 or abs(current_a - tx) > 1e-6:
            lines.append(_g0_move(x=tx, a=tx))
            current_x = current_a = tx

    return current_x, current_y, current_z, current_a


def _append_staged_rapid(lines: List[str], x: float, a: float, foam_width: float, foam_height: float,
                         feedrate: float, current_x: float, current_y: float, current_z: float, current_a: float
                         ) -> Tuple[float, float, float, float]:
    """Rapid to (x, a) at safe height without G0 moves through the foam interior."""
    safe = _safe_travel_height(foam_height)
    if current_y < safe - 1e-6 or current_z < safe - 1e-6:
        current_x, current_y, current_z, current_a = _raise_to_safe_height(
            lines, foam_height, feedrate, current_x, current_y, current_z, current_a,
        )
    if abs(current_x - x) > 1e-6 or abs(current_a - a) > 1e-6:
        lines.append(_g0_move(x=x, a=a))
        current_x, current_a = x, a
    return current_x, current_y, current_z, current_a


def _append_retract_and_exit(lines: List[str], x_end: float, a_end: float, foam_width: float,
                             foam_height: float, feedrate: float,
                             current_x: float, current_y: float, current_z: float, current_a: float
                             ) -> Tuple[float, float, float, float]:
    """Feed out along the block top face, then rapid only in the clearance zone above."""
    block_end = max(foam_width, current_x, x_end, current_a, a_end)
    return _raise_to_safe_height(
        lines, foam_height, feedrate, current_x, current_y, current_z, current_a,
        travel_x=block_end,
    )


def _format_move(x: float = None, y: float = None, z: float = None, a: float = None, f: float = None, foam_width: float = config.DEFAULT_FOAM_WIDTH, foam_height: float = config.DEFAULT_FOAM_HEIGHT, foam_depth: float = config.DEFAULT_FOAM_DEPTH, current_x: float = 0.0, current_y: float = 0.0, current_z: float = 0.0, current_a: float = 0.0) -> str:
    """Legacy helper — prefer _g0_move/_g1_move for new path logic."""
    if f is not None:
        return _g1_move(x=x, y=y, z=z, a=a, f=f)
    return _g0_move(x=x, y=y, z=z, a=a)




def _load_airfoil_data(dat_path=None, naca_code=None, num_points=100):
    if naca_code:
        return get_naca_airfoil(naca_code, num_points=num_points)
    if dat_path:
        return load_airfoil_from_dat(dat_path)
    return CLARK_Y_UPPER, CLARK_Y_LOWER


def _profile_points_for_surface(root_chord, root_thickness, tip_chord, tip_thickness, upper, lower, surface: Optional[str]):
    if surface == "upper":
        root_fn, tip_fn = get_upper_surface_points, get_upper_surface_points
    elif surface == "lower":
        root_fn, tip_fn = get_lower_surface_points, get_lower_surface_points
    else:
        root_fn = tip_fn = get_airfoil_points
    return root_fn(root_chord, root_thickness, upper, lower), tip_fn(tip_chord, tip_thickness, upper, lower)


def _apply_washout(tip_points, tip_chord, washout):
    if washout == 0:
        return tip_points
    theta = math.radians(-washout)
    cx, cy = tip_chord, 0.0
    return [
        (cx + (x - cx) * math.cos(theta) - (y - cy) * math.sin(theta),
         cy + (x - cx) * math.sin(theta) + (y - cy) * math.cos(theta))
        for x, y in tip_points
    ]


def _apply_slider_scaling(root_points, tip_points, slider_separation, root_offset, foam_depth):
    if not (slider_separation > 0 and root_offset >= 0 and not (root_offset == 0 and foam_depth == slider_separation)):
        return root_points, tip_points
    D, O, L = slider_separation, root_offset, foam_depth
    if L > D - O:
        raise ValueError(f"Invalid geometry: foam depth {L}mm exceeds available space (D={D}mm - O={O}mm = {D-O}mm)")
    o, l = O / D, L / D
    t = o + l
    alpha, beta, gamma, delta = 1 - o, o, 1 - t, t
    det = alpha * delta - beta * gamma
    if abs(det) < 1e-6:
        raise ValueError(f"Invalid geometry: determinant is zero (D={D}, O={O}, L={L})")
    scaled_root, scaled_tip = [], []
    for (x_r, y_r), (x_t, y_t) in zip(root_points, tip_points):
        scaled_root.append(((delta * x_r - beta * x_t) / det, (delta * y_r - beta * y_t) / det))
        scaled_tip.append(((-gamma * x_r + alpha * x_t) / det, (-gamma * y_r + alpha * y_t) / det))
    return scaled_root, scaled_tip


def _center_profiles_in_foam(root_points: List[Point], tip_points: List[Point],
                             foam_height: float) -> Tuple[List[Point], List[Point]]:
    """Shift profiles so their vertical centre sits on the foam mid-plane (50/50 block split)."""
    parting = foam_height / 2.0

    def _shift(pts: List[Point]) -> List[Point]:
        ys = [y for _, y in pts]
        if not ys:
            return pts
        mid = (min(ys) + max(ys)) / 2.0
        delta = parting - mid
        if abs(delta) < 1e-6:
            return pts
        return [(x, y + delta) for x, y in pts]

    return _shift(root_points), _shift(tip_points)


def _apply_profile_transforms(root_points, tip_points, tip_chord, washout, slider_separation, root_offset,
                            foam_depth, wing_type, kerf, offset_x, offset_y, offset_z, offset_a, closed: bool):
    tip_points = _apply_washout(tip_points, tip_chord, washout)
    root_points, tip_points = _apply_slider_scaling(root_points, tip_points, slider_separation, root_offset, foam_depth)
    if wing_type == "Left":
        root_points, tip_points = tip_points, root_points
        offset_x, offset_y, offset_z, offset_a = offset_a, offset_z, offset_y, offset_x
    if kerf > 0:
        root_points = offset_points(root_points, kerf / 2, closed=closed)
        tip_points = offset_points(tip_points, kerf / 2, closed=closed)
    root_points = [(x + offset_x, y + offset_y) for x, y in root_points]
    tip_points = [(a + offset_a, z + offset_z) for a, z in tip_points]
    return root_points, tip_points, offset_x, offset_y, offset_z, offset_a


def _append_profile_pass(lines, root_points, tip_points, feedrate, foam_width, foam_height, foam_depth, label: str,
                         close_loop: bool = False,
                         current_x: float = 0.0, current_y: float = 0.0,
                         current_z: float = 0.0, current_a: float = 0.0) -> Tuple[float, float, float, float]:
    """Append one coordinated root/tip cutting pass with rapids outside the foam block."""
    lines.append(f"({label})")
    x0, y0 = root_points[0]
    a0, z0 = tip_points[0]
    x_end, y_end = root_points[-1]
    a_end, z_end = tip_points[-1]

    # Rapid above block to approach position (staged: raise first, then travel in X/A)
    current_x, current_y, current_z, current_a = _append_staged_rapid(
        lines, x0, a0, foam_width, foam_height, feedrate,
        current_x, current_y, current_z, current_a,
    )

    # Vertical plunge at block edge only — never a diagonal move through the core
    lines.append(_g1_move(y=y0, z=z0, f=feedrate))
    current_y, current_z = y0, z0

    # Cut along surface only
    for i, (x, y) in enumerate(root_points[1:], 1):
        a, z = tip_points[i]
        lines.append(_g1_move(x=x, y=y, z=z, a=a, f=feedrate))
        current_x, current_y, current_z, current_a = x, y, z, a

    if close_loop:
        lines.append(_g1_move(x=x0, y=y0, z=z0, a=a0, f=feedrate))
        current_x, current_y, current_z, current_a = x0, y0, z0, a0

    # Retract, exit to block end, stay at safe height for next pass
    current_x, current_y, current_z, current_a = _append_retract_and_exit(
        lines, x_end, a_end, foam_width, foam_height, feedrate,
        current_x, current_y, current_z, current_a,
    )

    return current_x, current_y, current_z, current_a


def _circle_points(cx: float, cy: float, radius: float, num_points: int = 16) -> List[Point]:
    pts = []
    for i in range(num_points):
        angle = 2 * math.pi * i / num_points
        pts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    pts.append(pts[0])
    return pts


def cut_lightning_holes(holes, root_chord: float, tip_chord: float, root_thickness: float, tip_thickness: float,
                        span_length: float, feedrate: float = config.TAPERED_FEEDRATE,
                        foam_width: float = config.DEFAULT_FOAM_WIDTH,
                        foam_depth: float = config.DEFAULT_FOAM_DEPTH,
                        num_circle_points: int = 16) -> List[str]:
    """Generate G-code lines for lightning holes with tapered root/tip circles."""
    if not holes:
        return []
    lines = ["(Lightning Holes)"]
    for hole in holes:
        span_pos = float(hole["span_position"])
        diameter = float(hole["diameter"])
        chord_pct = float(hole.get("chord_percentage", 50.0))
        radius = diameter / 2

        chord_r = interpolate_at_span(span_pos, span_length, root_chord, tip_chord)
        chord_t = interpolate_at_span(span_pos, span_length, tip_chord, root_chord)
        thick_r = interpolate_at_span(span_pos, span_length, root_thickness, tip_thickness)
        thick_t = interpolate_at_span(span_pos, span_length, tip_thickness, root_thickness)

        cx_r = chord_r * (1 - chord_pct / 100.0)
        cy_r = thick_r / 2.0
        cx_t = chord_t * (1 - chord_pct / 100.0)
        cy_t = thick_t / 2.0

        root_circle = _circle_points(cx_r, cy_r, radius, num_circle_points)
        tip_circle = _circle_points(cx_t, cy_t, radius, num_circle_points)

        rx0, ry0 = root_circle[0]
        ax0, az0 = tip_circle[0]
        lines.append(_format_move(x=rx0, y=ry0, z=az0, a=ax0, foam_width=foam_width, foam_depth=foam_depth))
        for (rx, ry), (ax, az) in zip(root_circle[1:], tip_circle[1:]):
            lines.append(_format_move(x=rx, y=ry, z=az, a=ax, f=feedrate, foam_width=foam_width, foam_depth=foam_depth))
    return lines


def cut_spar_locations(spars, span_length: float, root_chord: float, tip_chord: float,
                       root_thickness: float, tip_thickness: float,
                       slot_width: float = config.DEFAULT_SPAR_SLOT_WIDTH,
                       feedrate: float = config.TAPERED_FEEDRATE,
                       foam_width: float = config.DEFAULT_FOAM_WIDTH,
                       foam_depth: float = config.DEFAULT_FOAM_DEPTH) -> List[str]:
    """Generate G-code lines for spar slots at interpolated span/chord positions."""
    if not spars:
        return []
    lines = ["(Spar Locations)"]
    half_slot = slot_width / 2.0
    for spar in spars:
        span_pct = float(spar["span_percentage"])
        chord_pct = float(spar["chord_percentage"])
        width = float(spar.get("slot_width", slot_width))
        half = width / 2.0

        span_pos = span_pct * span_length / 100.0
        chord_r = interpolate_at_span(span_pos, span_length, root_chord, tip_chord)
        chord_t = interpolate_at_span(span_pos, span_length, tip_chord, root_chord)
        thick_r = interpolate_at_span(span_pos, span_length, root_thickness, tip_thickness)
        thick_t = interpolate_at_span(span_pos, span_length, tip_thickness, root_thickness)

        x_pos_r = chord_r * (1 - chord_pct / 100.0)
        x_pos_t = chord_t * (1 - chord_pct / 100.0)
        x_start_r, x_end_r = x_pos_r - half, x_pos_r + half
        x_start_t, x_end_t = x_pos_t - half, x_pos_t + half

        lines.append(_format_move(x=x_start_r, y=thick_r / 2, z=thick_t / 2, a=x_start_t,
                                foam_width=foam_width, foam_depth=foam_depth))
        lines.append(_format_move(x=x_end_r, y=thick_r / 2, z=thick_t / 2, a=x_end_t, f=feedrate,
                                foam_width=foam_width, foam_depth=foam_depth))
        lines.append(_format_move(x=x_start_r, y=0.0, z=0.0, a=x_start_t, f=feedrate,
                                foam_width=foam_width, foam_depth=foam_depth))
        lines.append(_format_move(x=x_end_r, y=0.0, z=0.0, a=x_end_t, f=feedrate,
                                foam_width=foam_width, foam_depth=foam_depth))
        lines.append(_format_move(x=x_start_r, y=thick_r / 2, z=thick_t / 2, a=x_start_t, f=feedrate,
                                foam_width=foam_width, foam_depth=foam_depth))
    return lines


def tapered_airfoil(root_chord: float, root_thickness: float, tip_chord: float, tip_thickness: float, length: float, foam_height: float, feedrate: float = config.TAPERED_FEEDRATE, wire_length: float = config.TAPERED_WIRE_LENGTH, dat_path: str = None, naca_code: str = None, num_points: int = 100, offset_x: float = 0.0, offset_y: float = 0.0, offset_z: float = 0.0, offset_a: float = 0.0, kerf: float = 0.0, foam_width: float = config.DEFAULT_FOAM_WIDTH, foam_depth: float = config.DEFAULT_FOAM_DEPTH, slider_separation: float = config.DEFAULT_SLIDER_SEPARATION, root_offset: float = config.DEFAULT_ROOT_OFFSET, washout: float = 0.0, wing_type: str = "Right", cut_mode: str = config.DEFAULT_CUT_MODE, lightning_holes: list = None, spars: list = None, spar_slot_width: float = config.DEFAULT_SPAR_SLOT_WIDTH) -> str:
    """Generate G-code for tapered airfoil wing with separate upper/lower passes."""
    lines = header(feedrate=feedrate)
    lines.append(f"(Tapered Airfoil: root_chord={root_chord:.1f} root_thickness={root_thickness:.1f} tip_chord={tip_chord:.1f} tip_thickness={tip_thickness:.1f} span={length:.1f} washout={washout:.1f} cut_mode={cut_mode})")
    if slider_separation > 0 and root_offset >= 0 and not (root_offset == 0 and foam_depth == slider_separation):
        lines.append(f"(Adjusted for slider separation: D={slider_separation:.1f}mm, O={root_offset:.1f}mm, L={foam_depth:.1f}mm)")

    upper, lower = _load_airfoil_data(dat_path, naca_code, num_points)

    passes = []
    split_block = False
    if cut_mode == CUT_MODE_UPPER:
        passes.append(("upper", "Upper surface pass", False))
    elif cut_mode == CUT_MODE_LOWER:
        passes.append(("lower", "Lower surface pass", False))
    elif cut_mode == CUT_MODE_FULL:
        passes.append((None, "Full closed contour", True))
    else:
        split_block = True
        lines.append(f"(Foam block split at mid-plane Y/Z={foam_height / 2:.1f}mm for upper/lower mold halves)")
        passes.append(("upper", "Upper surface pass - cut 1 of 2", False))
        passes.append(("lower", "Lower surface pass - cut 2 of 2", False))

    pos = (0.0, 0.0, 0.0, 0.0)
    for surface, label, close_loop in passes:
        root_pts, tip_pts = _profile_points_for_surface(
            root_chord, root_thickness, tip_chord, tip_thickness, upper, lower, surface
        )
        root_pts, tip_pts, _, _, _, _ = _apply_profile_transforms(
            root_pts, tip_pts, tip_chord, washout, slider_separation, root_offset, foam_depth,
            wing_type, kerf, offset_x, offset_y, offset_z, offset_a, closed=close_loop
        )
        if split_block:
            root_pts, tip_pts = _center_profiles_in_foam(root_pts, tip_pts, foam_height)
        pos = _append_profile_pass(
            lines, root_pts, tip_pts, feedrate, foam_width, foam_height, foam_depth, label, close_loop,
            current_x=pos[0], current_y=pos[1], current_z=pos[2], current_a=pos[3],
        )

    if lightning_holes:
        lines.extend(cut_lightning_holes(
            lightning_holes, root_chord, tip_chord, root_thickness, tip_thickness, length,
            feedrate=feedrate, foam_width=foam_width, foam_depth=foam_depth
        ))
    if spars:
        lines.extend(cut_spar_locations(
            spars, length, root_chord, tip_chord, root_thickness, tip_thickness,
            slot_width=spar_slot_width, feedrate=feedrate, foam_width=foam_width, foam_depth=foam_depth
        ))

    _append_safe_home(lines, foam_width, foam_height, feedrate, pos[0], pos[1], pos[2], pos[3])
    lines += footer()
    return "\n".join(lines) + "\n"


def polyline(points: List[Point], feedrate: float = config.POLYLINE_FEEDRATE, cut_depth: float = config.POLYLINE_CUT_DEPTH, closed: bool = True) -> str:
    """Generate G-code for a polyline. If closed, returns to the first point."""
    if not points:
        return ""
    z_cut = -abs(cut_depth)
    lines = header(feedrate=feedrate)
    lines.append(f"(Polyline: points={len(points)} closed={closed})")
    x0, y0 = points[0]
    # go to zero
    lines.append(f"G0.000 X0.000 Y0.000 Z0.000 A0.000")
    #Go to start
    lines.append(f"G1 X{x0:.3f} Y{y0:.3f} Z{y0:.3f} A{x0:.3f}")
    # lines.append(f"G1 Z0.000 A{x0:.3f} F{feedrate:.1f}")
    for (x, y) in points[1:]:
        lines.append(f"G1 X{x:.3f} Y{y:.3f} Z0.000 A{x:.3f} F{feedrate:.1f}")
    if closed:
        lines.append(f"G1 X{x0:.3f} Y{y0:.3f} Z0.000 A{x0:.3f} F{feedrate:.1f}")
    
    lines += footer()
    return "\n".join(lines) + "\n"


def parse_gcode_path(gcode: str) -> List[Tuple[float, float, float, float, str]]:
    """Parse G-code string and extract X,Y,Z,A coordinates and move type for all moves."""
    points = []
    current_x = 0.0
    current_y = 0.0
    current_z = 0.0
    current_a = 0.0
    for line in gcode.split('\n'):
        line = line.strip()
        if not line or line.startswith('(') or line.startswith(';') or line.startswith('G21') or line.startswith('G17') or line.startswith('G90') or line.startswith('M3') or line.startswith('M5'):
            continue
        move_type = None
        if line.startswith('G0'):
            move_type = 'G0'
        elif line.startswith('G1'):
            move_type = 'G1'
        if move_type:
            # Extract X, Y, Z, A
            x_match = re.search(r'X(-?\d+\.?\d*)', line)
            y_match = re.search(r'Y(-?\d+\.?\d*)', line)
            z_match = re.search(r'Z(-?\d+\.?\d*)', line)
            a_match = re.search(r'A(-?\d+\.?\d*)', line)
            new_x = current_x if not x_match else float(x_match.group(1))
            new_y = current_y if not y_match else float(y_match.group(1))
            new_z = current_z if not z_match else float(z_match.group(1))
            new_a = current_a if not a_match else float(a_match.group(1))
            # Add point with type
            points.append((new_x, new_y, new_z, new_a, move_type))
            current_x, current_y, current_z, current_a = new_x, new_y, new_z, new_a
    return points


def parse_gcode_moves(gcode: str) -> List[dict]:
    """Parse G-code string and extract all moves with type, coordinates, and feedrate."""
    moves = []
    current_x = 0.0
    current_y = 0.0
    current_z = 0.0
    current_a = 0.0
    current_f = None
    for line in gcode.split('\n'):
        line = line.strip()
        if not line or line.startswith('(') or line.startswith(';') or line.startswith('G21') or line.startswith('G17') or line.startswith('G90') or line.startswith('M3') or line.startswith('M5'):
            continue
        move_type = None
        if line.startswith('G0'):
            move_type = 'G0'
        elif line.startswith('G1'):
            move_type = 'G1'
        if move_type:
            # Extract X, Y, Z, A, F
            x_match = re.search(r'X(-?\d+\.?\d*)', line)
            y_match = re.search(r'Y(-?\d+\.?\d*)', line)
            z_match = re.search(r'Z(-?\d+\.?\d*)', line)
            a_match = re.search(r'A(-?\d+\.?\d*)', line)
            f_match = re.search(r'F(-?\d+\.?\d*)', line)
            new_x = current_x if not x_match else float(x_match.group(1))
            new_y = current_y if not y_match else float(y_match.group(1))
            new_z = current_z if not z_match else float(z_match.group(1))
            new_a = current_a if not a_match else float(a_match.group(1))
            new_f = current_f if not f_match else float(f_match.group(1))
            moves.append({
                'type': move_type,
                'x': new_x,
                'y': new_y,
                'z': new_z,
                'a': new_a,
                'f': new_f
            })
            current_x, current_y, current_z, current_a, current_f = new_x, new_y, new_z, new_a, new_f
    return moves


# Simple Shape G-code Notes:
# - For flat-tip extrusions (e.g., line, rectangle): Set Z=0 (constant, no tip thickness variation), A follows X (same chord).
# - For symmetric 3D shapes (e.g., cylinder from circle): Set Z=y (mirrors root thickness variation), A=x (same chord/size).
# - For tapered shapes: Scale tip points using (tip_chord / root_chord) for A (x-scaling), (tip_thickness / root_thickness) for Z (y-scaling).
#   Pass root_chord, tip_chord, root_thickness, tip_thickness as params if needed for taper.
# WARNING: Do NOT default Z to 0 for varying-thickness shapes like circle—use Z=y or scaled y to avoid flattening tip profile.

def line(length: float, feedrate: float = config.POLYLINE_FEEDRATE, kerf: float = 0.0) -> str:
    """Generate G-code for straight horizontal line of given length."""
    # For kerf compensation, reduce length by kerf (since it's the width removed)
    effective_length = max(0, length + kerf)
    lines = header(feedrate=feedrate)
    lines.append(f"(Straight Line: length={length:.1f}mm, kerf={kerf:.3f}mm, effective={effective_length:.3f}mm)")
    lines.append("G0 X0.000 Y0.000 Z0.000 A0.000")
  
    lines.append(f"G1 X{effective_length:.3f} Y0.000 Z0.000 A{effective_length:.3f} F{feedrate:.1f}")
    
    lines += footer()
    return "\n".join(lines) + "\n"


def circle(diameter: float, num_points: int = 64, feedrate: float = config.POLYLINE_FEEDRATE, kerf: float = 0.0) -> str:
    """Generate G-code for circle of given diameter."""
    radius = diameter / 2
    points = []
    for i in range(num_points):
        angle = 2 * 3.14159 * i / num_points + 3.14159  # Start from pi (X=0)
        x = radius + radius * np.cos(angle)
        y = radius + radius * np.sin(angle)
        points.append((x, y))
    # Apply kerf compensation
    if kerf > 0:
        points = offset_points(points, -kerf / 2, closed=True) #offset outwards
    lines = header(feedrate=feedrate)
    lines.append(f"(Circle: diameter={diameter:.1f}mm, {num_points} points, kerf={kerf:.3f}mm)")
    center_y = radius
    start_x = 0
    start_y,start_z = center_y 
    start_a = 0
    #Go to home
    lines.append(f"G0 X0 Y0 Z0 A0")
    #Go to start
    lines.append(f"G1 X{start_x:.3f} Y{start_y:.3f} Z{start_z} A{start_a:.3f} F{feedrate:.1f}")
 
    # Start cutting from the first point (already at start position)
    x0, y0 = points[0]
    for x, y in points[1:]:
        lines.append(f"G1 X{x:.3f} Y{y:.3f} Z{y:.3f} A{x:.3f} F{feedrate:.1f}")
    lines.append(f"G1 X{x0:.3f} Y{y0:.3f} Z{y0:.3f} A{x0:.3f} F{feedrate:.1f}")
 
    lines += footer()
    return "\n".join(lines) + "\n"


def rectangle(width: float, height: float, feedrate: float = config.POLYLINE_FEEDRATE, kerf: float = 0.0) -> str:
    """Generate G-code for rectangle of given width and height."""
    points = [
        (0.0, 0.0),
        (width, 0.0),
        (width, height),
        (0.0, height),
        (0.0, 0.0)  # Close loop
    ]
    # Apply kerf compensation
    if kerf > 0:
        points = offset_points(points, kerf / 2, closed=True)
    lines = header(feedrate=feedrate)
    lines.append(f"(Rectangle: {width:.1f}x{height:.1f}mm, kerf={kerf:.3f}mm)")
    x0, y0 = points[0]
    #Go home
    lines.append(f"G0 X0.000 Y0.000 Z0.000 A0.000")
    #go to start
    lines.append(f"G1 X{x0:.3f} Y{y0:.3f} Z{y0:.3f} A{x0:.3f} F{feedrate:.1f}")
    for x, y in points[1:]:
        lines.append(f"G1 X{x:.3f} Y{y:.3f} Z{y0:.3f} A{x:.3f} F{feedrate:.1f}")
     
    lines += footer()
    return "\n".join(lines) + "\n"


def line_intersects_box(start: Tuple[float, float, float, float], end: Tuple[float, float, float, float], box_min: Tuple[float, float, float, float], box_max: Tuple[float, float, float, float]) -> bool:
    """Check if line segment from start to end intersects the axis-aligned box defined by box_min and box_max."""
    sx, sy, sz, sa = start
    ex, ey, ez, ea = end
    bx_min, by_min, bz_min, ba_min = box_min
    bx_max, by_max, bz_max, ba_max = box_max

    def check_dim(s: float, e: float, b_min: float, b_max: float) -> Tuple[float, float]:
        if s == e:
            if s < b_min or s > b_max:
                return 1.0, 0.0  # No intersection
            else:
                return 0.0, 1.0  # Entire segment in range
        t1 = (b_min - s) / (e - s)
        t2 = (b_max - s) / (e - s)
        t_min = min(t1, t2)
        t_max = max(t1, t2)
        return t_min, t_max

    tx_min, tx_max = check_dim(sx, ex, bx_min, bx_max)
    ty_min, ty_max = check_dim(sy, ey, by_min, by_max)
    tz_min, tz_max = check_dim(sz, ez, bz_min, bz_max)
    ta_min, ta_max = check_dim(sa, ea, ba_min, ba_max)

    t_min = max(tx_min, ty_min, tz_min, ta_min)
    t_max = min(tx_max, ty_max, tz_max, ta_max)

    return t_min <= t_max and t_min <= 1.0 and t_max >= 0.0


def parse_holes_text(text: str) -> list:
    """Parse lightning hole lines: span_mm, diameter_mm [, chord_percent]."""
    holes = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        hole = {"span_position": float(parts[0]), "diameter": float(parts[1])}
        if len(parts) >= 3:
            hole["chord_percentage"] = float(parts[2])
        holes.append(hole)
    return holes


def parse_spars_text(text: str) -> list:
    """Parse spar slot lines: span_percent, chord_percent [, slot_width_mm]."""
    spars = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        spar = {"span_percentage": float(parts[0]), "chord_percentage": float(parts[1])}
        if len(parts) >= 3:
            spar["slot_width"] = float(parts[2])
        spars.append(spar)
    return spars


def adjust_gcode_for_block_safety(gcode: str, foam_width: float, foam_height: float, foam_depth: float, feedrate: float) -> str:
    """Adjust G-code to ensure no rapid moves (G0) pass through the foam block.
    If a G0 move intersects the block, change it to G1 with cutting feedrate."""
    lines = gcode.split('\n')
    adjusted_lines = []
    current_x, current_y, current_z, current_a = 0.0, 0.0, 0.0, 0.0
    box_min = (0.0, 0.0, 0.0, 0.0)
    box_max = (foam_width, foam_height, foam_depth, foam_width)  # Assuming A is similar to X for simplicity

    for line in lines:
        line = line.strip()
        if not line or line.startswith('(') or line.startswith(';') or line.startswith('G21') or line.startswith('G17') or line.startswith('G90') or line.startswith('M3') or line.startswith('M5'):
            adjusted_lines.append(line)
            continue

        if line.startswith('G0') or line.startswith('G1'):
            # Parse the move
            move_type = 'G0' if line.startswith('G0') else 'G1'
            x_match = re.search(r'X(-?\d+\.?\d*)', line)
            y_match = re.search(r'Y(-?\d+\.?\d*)', line)
            z_match = re.search(r'Z(-?\d+\.?\d*)', line)
            a_match = re.search(r'A(-?\d+\.?\d*)', line)
            f_match = re.search(r'F(-?\d+\.?\d*)', line)

            new_x = current_x if not x_match else float(x_match.group(1))
            new_y = current_y if not y_match else float(y_match.group(1))
            new_z = current_z if not z_match else float(z_match.group(1))
            new_a = current_a if not a_match else float(a_match.group(1))

            start = (current_x, current_y, current_z, current_a)
            end = (new_x, new_y, new_z, new_a)

            if move_type == 'G0' and line_intersects_box(start, end, box_min, box_max):
                # Change to G1 with feedrate
                parts = line.replace('G0', 'G1').split()
                if not any(p.startswith('F') for p in parts):
                    parts.append(f"F{feedrate:.1f}")
                adjusted_line = ' '.join(parts)
                adjusted_lines.append(adjusted_line)
            else:
                adjusted_lines.append(line)

            current_x, current_y, current_z, current_a = new_x, new_y, new_z, new_a
        else:
            adjusted_lines.append(line)

    return '\n'.join(adjusted_lines) + '\n'