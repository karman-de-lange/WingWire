"""Simple G-code generator for foam cutting shapes."""
from typing import List, Tuple
import re
import numpy as np

Point = Tuple[float, float]


def load_airfoil_from_dat(path: str) -> tuple[List[Tuple[float, float]], List[Tuple[float, float]]]:
    """Load airfoil coordinates from a .dat file.
    Assumes format: first line name, then x y pairs.
    Splits into upper and lower surfaces assuming upper from TE to LE, lower from LE to TE."""
    upper = []
    lower = []
    with open(path, 'r') as f:
        lines = f.readlines()
    # Skip first line (name) and second line (header)
    data_lines = lines[2:]
    coords = []
    for line in data_lines:
        parts = line.strip().split()
        if len(parts) >= 2:
            x = float(parts[0])
            y = float(parts[1])
            coords.append((x, y))
    # Assume first half is upper (from TE to LE), second half lower (from LE to TE)
    mid = len(coords) // 2
    upper = coords[:mid]
    lower = coords[mid:]
    return upper, lower

# Load Clark-Y airfoil
CLARK_Y_UPPER, CLARK_Y_LOWER = load_airfoil_from_dat("clark_y.dat")


def get_airfoil_points(chord: float, thickness: float, upper: List[Tuple[float, float]] = None, lower: List[Tuple[float, float]] = None, is_naca: bool = False) -> List[Point]:
    """Generate airfoil points scaled to given chord and thickness.
    If upper/lower not provided, uses Clark-Y."""
    if upper is None:
        upper = CLARK_Y_UPPER
    if lower is None:
        lower = CLARK_Y_LOWER
    # Find max thickness (actual max distance between upper/lower surfaces)
    max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
    scale_t = thickness / max_t if max_t > 0 else 1.0
    points = []
    # Upper surface from LE to TE
    for x, y in reversed(upper):
        points.append((x * chord, y * scale_t))
    # Lower surface from LE to TE (skip duplicate LE)
    for x, y in lower[1:]:
        points.append((x * chord, y * scale_t))
    if not is_naca:
        # For dat files, shift to make y range from 0 to thickness
        min_y = min(y for _, y in points)
        max_y = max(y for _, y in points)
        max_thickness = max_y - min_y
        if max_thickness > 0:
            points = [(x, (y - min_y) * thickness / max_thickness) for x, y in points]
    return points


def get_clark_y_points(chord: float, thickness: float) -> List[Point]:
    """Generate Clark-Y airfoil points scaled to given chord and thickness."""
    return get_airfoil_points(chord, thickness)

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

def header(feedrate: float = 1000.0, clearance: float = 5.0) -> List[str]:
    return [
        "G21",
        "G17",
        "G90",
        "M3"
    ]


def footer() -> List[str]:
    return [
        "G0 X0.000 Y0.000 Z0.000 A0.000",
        "M5"
    ]


def _format_move(x: float = None, y: float = None, z: float = None, a: float = None, f: float = None) -> str:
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
    cmd = "G0 " if f is None else "G1 "
    return cmd + " ".join(parts) if parts else ""


def rectangle(x: float, y: float, w: float, h: float, feedrate: float = 800.0, cut_depth: float = 5.0, clearance: float = 5.0) -> str:
    """Generate G-code for a rectangular contour. Returns the G-code as a string."""
    z_cut = -abs(cut_depth)
    lines = header(feedrate=feedrate, clearance=clearance)
    # Move to start
    lines.append(f"(Rectangle: x={x} y={y} w={w} h={h})")
    lines.append(f"G0 X{(x):.3f} Y{(y):.3f} A{(x):.3f}")
    lines.append(_format_move(z=z_cut, a=x, f=feedrate))
    # four corners
    lines.append(_format_move(x=x + w, y=y, a=x + w, f=feedrate))
    lines.append(_format_move(x=x + w, y=y + h, a=x + w, f=feedrate))
    lines.append(_format_move(x=x, y=y + h, a=x, f=feedrate))
    lines.append(_format_move(x=x, y=y, a=x, f=feedrate))
    # retract
    lines.append(f"G0 Z{clearance:.3f} A{(x):.3f}")
    lines += footer()
    return "\n".join(lines) + "\n"


def circle(cx: float, cy: float, r: float, segments: int = 36, feedrate: float = 800.0, cut_depth: float = 5.0, clearance: float = 5.0) -> str:
    """Approximate circle with straight segments (polygon)."""
    if segments < 4:
        segments = 4
    import math
    z_cut = -abs(cut_depth)
    lines = header(feedrate=feedrate, clearance=clearance)
    lines.append(f"(Circle: cx={cx} cy={cy} r={r} segments={segments})")
    # Move to first point
    angle0 = 0.0
    x0 = cx + r * math.cos(angle0)
    y0 = cy + r * math.sin(angle0)
    lines.append(f"G0 X{x0:.3f} Y{y0:.3f} A{x0:.3f}")
    lines.append(_format_move(z=z_cut, a=x0, f=feedrate))
    for i in range(1, segments + 1):
        angle = (i / segments) * (2.0 * math.pi)
        xi = cx + r * math.cos(angle)
        yi = cy + r * math.sin(angle)
        lines.append(_format_move(x=xi, y=yi, a=xi, f=feedrate))
    lines.append(f"G0 Z{clearance:.3f} A{x0:.3f}")
    lines += footer()
    return "\n".join(lines) + "\n"


def airfoil(chord: float, thickness: float, span: float = 0.0, feedrate: float = 800.0, cut_depth: float = 5.0, clearance: float = 60.0, wire_length: float = 60.0, dat_path: str = None, naca_code: str = None, num_points: int = 100, include_header: bool = True) -> str:
    """Generate G-code for airfoil contour. Uses naca_code (4-digit) if provided, else dat_path, else Clark-Y."""
    if naca_code:
        upper, lower = get_naca_airfoil(naca_code, num_points=num_points)
        points = get_airfoil_points(chord, thickness, upper, lower, is_naca=True)
    elif dat_path:
        upper, lower = load_airfoil_from_dat(dat_path)
        points = get_airfoil_points(chord, thickness, upper, lower, is_naca=False)
    else:
        points = get_clark_y_points(chord, thickness)
    lines = []
    if include_header:
        lines += header(feedrate=feedrate, clearance=clearance)
    lines.append(f"(Airfoil: chord={chord:.1f} thickness={thickness:.1f} span={span:.1f})")
    # Move to home top
    lines.append(_format_move(y=span, z=clearance, a=0))
    # Move to start at top (TE upper? adjust based on sample)
    x0, y0 = points[0]
    lines.append(_format_move(x=x0, y=span, z=clearance, a=x0))
    lines.append(_format_move(y=span, z=clearance-wire_length, a=x0))
    # Plunge to first cut point
    lines.append(_format_move(y=y0, z=y0, a=x0, f=feedrate))
    # Cut contour
    for x, y in points[1:]:
        lines.append(_format_move(x=x, y=y, z=y, a=x, f=feedrate))
    # Return to top
    lines.append(_format_move(y=span, z=clearance-wire_length, a=x0, f=feedrate))
    lines.append(_format_move(y=span, z=clearance, a=x0))
    if include_header:
        lines += footer()
    return "\n".join(lines) + "\n"


def tapered_airfoil(root_chord: float, root_thickness: float, tip_chord: float, tip_thickness: float, length: float, foam_thickness: float, feedrate: float = 800.0, cut_depth: float = 5.0, clearance: float = 60.0, wire_length: float = 60.0, dat_path: str = None, naca_code: str = None, num_points: int = 100) -> str:
    """Generate G-code for tapered airfoil wing by cutting the wing outline."""
    lines = header(feedrate=feedrate, clearance=clearance)
    lines.append(f"(Tapered Airfoil: root_chord={root_chord:.1f} root_thickness={root_thickness:.1f} tip_chord={tip_chord:.1f} tip_thickness={tip_thickness:.1f} span={length:.1f})")

    # Get airfoil data
    if naca_code:
        upper, lower = get_naca_airfoil(naca_code, num_points=num_points)
        is_naca = True
    elif dat_path:
        upper, lower = load_airfoil_from_dat(dat_path)
        is_naca = False
    else:
        upper, lower = CLARK_Y_UPPER, CLARK_Y_LOWER
        is_naca = False

    # Get root and tip points
    root_points = get_airfoil_points(root_chord, root_thickness, upper, lower, is_naca)
    tip_points = get_airfoil_points(tip_chord, tip_thickness, upper, lower, is_naca)
    shift_x = root_chord - tip_chord  # Align trailing edges
    tip_points = [(x + shift_x, z) for x, z in tip_points]

    # Foam block thickness is passed as parameter

    # Move to start
    x0, z0 = root_points[0]
    a0, z0_tip = tip_points[0]

    # First move upward and over the foam block
    lines.append(_format_move(x=x0, y=z0, z=clearance + foam_thickness, a=a0))

    # Move to end of block (tip position)
    lines.append(_format_move(x=a0, y=z0_tip, z=clearance + foam_thickness, a=a0))

    # Descend to the start of the cut
    lines.append(_format_move(x=a0, y=z0_tip, z=clearance, a=a0))
    lines.append(_format_move(x=a0, y=z0_tip, z=z0_tip, a=a0, f=feedrate))

    # Cut contour
    for i, (x, z) in enumerate(root_points[1:], 1):
        a, z_tip = tip_points[i]
        lines.append(_format_move(x=x, y=z, z=z_tip, a=a, f=feedrate))

    # Retract
    lines.append(_format_move(z=clearance, a=a0))

    lines += footer()
    return "\n".join(lines) + "\n"


def polyline(points: List[Point], feedrate: float = 800.0, cut_depth: float = 5.0, clearance: float = 5.0, closed: bool = True) -> str:
    """Generate G-code for a polyline. If closed, returns to the first point."""
    if not points:
        return ""
    z_cut = -abs(cut_depth)
    lines = header(feedrate=feedrate, clearance=clearance)
    lines.append(f"(Polyline: points={len(points)} closed={closed})")
    x0, y0 = points[0]
    lines.append(f"G0 X{x0:.3f} Y{y0:.3f} A{x0:.3f}")
    lines.append(_format_move(z=z_cut, a=x0, f=feedrate))
    for (x, y) in points[1:]:
        lines.append(_format_move(x=x, y=y, a=x, f=feedrate))
    if closed:
        lines.append(_format_move(x=x0, y=y0, a=x0, f=feedrate))
    lines.append(f"G0 Z{clearance:.3f} A{x0:.3f}")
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
