"""Simple G-code generator for foam cutting shapes."""
from typing import List, Tuple
import re
import numpy as np
from . import config

Point = Tuple[float, float]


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
    # Upper surface from TE to LE
    for x, y in reversed(upper):
        points.append((x * chord, y * scale_t))
    # Lower surface from LE to TE (skip duplicate LE)
    for x, y in lower[1:]:
        points.append((x * chord, y * scale_t))
    # Shift all airfoil profiles to make y range from 0 to thickness
    min_y = min(y for _, y in points)
    max_y = max(y for _, y in points)
    max_thickness = max_y - min_y
    if max_thickness > 0:
        points = [(x, (y - min_y) * thickness / max_thickness) for x, y in points]
    # Flip horizontally to start cutting at zero
    points = [(chord - x, y) for x, y in points]
    return points
 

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
    return [
        "G0 X0.000 Y0.000 Z0.000 A0.000",
        "M5"
    ]


def _format_move(x: float = None, y: float = None, z: float = None, a: float = None, f: float = None, foam_width: float = config.DEFAULT_FOAM_WIDTH, foam_height: float = config.DEFAULT_FOAM_HEIGHT, foam_depth: float = config.DEFAULT_FOAM_DEPTH, current_x: float = 0.0, current_y: float = 0.0, current_z: float = 0.0, current_a: float = 0.0) -> str:
    parts = []
    if x is not None:
        parts.append(f"X{x:.4f}")
    if y is not None:
        parts.append(f"Y{y:.4f}")
    if z is not None:
        parts.append(f"Z{z:.4f}")
    if a is not None:
        parts.append(f"A{a:.4f}")
    # Determine start and end positions
    start = (current_x, current_y, current_z, current_a)
    end_x = x if x is not None else current_x
    end_y = y if y is not None else current_y
    end_z = z if z is not None else current_z
    end_a = a if a is not None else current_a
    end = (end_x, end_y, end_z, end_a)
    box_min = (0.0, 0.0, 0.0, 0.0)
    box_max = (foam_width, foam_height, foam_depth, foam_width)
    if line_intersects_box(start, end, box_min, box_max):
        cmd = "G1 "
        if f is not None:
            parts.append(f"F{f:.1f}")
    else:
        cmd = "G0 "
    return cmd + " ".join(parts) if parts else ""




def tapered_airfoil(root_chord: float, root_thickness: float, tip_chord: float, tip_thickness: float, length: float, foam_height: float, feedrate: float = config.TAPERED_FEEDRATE, wire_length: float = config.TAPERED_WIRE_LENGTH, dat_path: str = None, naca_code: str = None, num_points: int = 100, offset_x: float = 0.0, offset_y: float = 0.0, offset_z: float = 0.0, offset_a: float = 0.0, kerf: float = 0.0, foam_width: float = config.DEFAULT_FOAM_WIDTH, foam_depth: float = config.DEFAULT_FOAM_DEPTH, slider_separation: float = config.DEFAULT_SLIDER_SEPARATION, root_offset: float = config.DEFAULT_ROOT_OFFSET, washout: float = 0.0, wing_type: str = "Right") -> str:
    """Generate G-code for tapered airfoil wing by cutting the wing outline."""
    # Assume root_points and tip_points are lists of (x, y) for root/tip
    # Interpolate/combine them into paired moves (existing logic)
    
    lines = header(feedrate=feedrate)
    lines.append(f"(Tapered Airfoil: root_chord={root_chord:.1f} root_thickness={root_thickness:.1f} tip_chord={tip_chord:.1f} tip_thickness={tip_thickness:.1f} span={length:.1f} washout={washout:.1f}°)")
    if slider_separation > 0 and root_offset >= 0 and not (root_offset == 0 and foam_depth == slider_separation):
        lines.append(f"(Adjusted for slider separation: D={slider_separation:.1f}mm, O={root_offset:.1f}mm, L={foam_depth:.1f}mm)")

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

    # Apply washout to tip profile
    if washout != 0:
        import math
        theta = math.radians(-washout)  # clockwise rotation to reduce AoA
        cx = tip_chord  # LE x position
        cy = 0  # LE y position
        tip_points = [(cx + (x - cx) * math.cos(theta) - (y - cy) * math.sin(theta),
                       cy + (x - cx) * math.sin(theta) + (y - cy) * math.cos(theta)) for x, y in tip_points]

    # Apply geometric scaling for slider separation
    if slider_separation > 0 and root_offset >= 0 and not (root_offset == 0 and foam_depth == slider_separation):
        D = slider_separation
        O = root_offset
        L = foam_depth
        if L > D - O:
            raise ValueError(f"Invalid geometry: foam depth {L}mm exceeds available space (D={D}mm - O={O}mm = {D-O}mm)")
        o = O / D
        l = L / D
        t = o + l
        alpha = 1 - o
        beta = o
        gamma = 1 - t
        delta = t
        det = alpha * delta - beta * gamma
        if abs(det) < 1e-6:
            raise ValueError(f"Invalid geometry: determinant is zero (D={D}, O={O}, L={L})")

        # Scale each point pair
        scaled_root_points = []
        scaled_tip_points = []
        for (x_r, y_r), (x_t, y_t) in zip(root_points, tip_points):
            # Horizontal scaling (X, A)
            machine_x_root = (delta * x_r - beta * x_t) / det
            machine_a_tip = (-gamma * x_r + alpha * x_t) / det
            # Vertical scaling (Y, Z)
            machine_y_root = (delta * y_r - beta * y_t) / det
            machine_z_tip = (-gamma * y_r + alpha * y_t) / det
            scaled_root_points.append((machine_x_root, machine_y_root))
            scaled_tip_points.append((machine_a_tip, machine_z_tip))
        root_points = scaled_root_points
        tip_points = scaled_tip_points

    # Apply wing type axis swapping
    if wing_type == "Left":
        # For left wing: root uses A,Z; tip uses X,Y
        # Swap root and tip points
        root_points, tip_points = tip_points, root_points
        # Swap offsets accordingly
        offset_x, offset_y, offset_z, offset_a = offset_a, offset_z, offset_y, offset_x

    # Apply kerf compensation (offset outward by kerf/2)
    if kerf > 0:
        root_points = offset_points(root_points, kerf / 2, closed=True)
        tip_points = offset_points(tip_points, kerf / 2, closed=True)

    # Apply repositioning offsets
    root_points = [(x + offset_x, y + offset_y) for x, y in root_points]
    tip_points = [(a + offset_a, z + offset_z) for a, z in tip_points]

    # Initialize current position
    current_x = 0.0
    current_y = 0.0
    current_z = 0.0
    current_a = 0.0

    # Move to start
    x0, y0 = root_points[0]
    a0, z0 = tip_points[0]

    # Go to zero first
    lines.append(_format_move(x=0, y=0, z=0, a=0, foam_width=foam_width, foam_depth=foam_depth, current_x=current_x, current_y=current_y, current_z=current_z, current_a=current_a))
    current_x = 0
    current_y = 0
    current_z = 0
    current_a = 0

    # Move up to the same level as profile start
    lines.append(_format_move(x=0, y=y0, z=z0, a=0, foam_width=foam_width, foam_depth=foam_depth, current_x=current_x, current_y=current_y, current_z=current_z, current_a=current_a))
    current_x = 0
    current_y = y0
    current_z = z0
    current_a = 0

    # Move to profile start position
    lines.append(_format_move(x=x0, y=y0, z=z0, a=a0, foam_width=foam_width, foam_depth=foam_depth, current_x=current_x, current_y=current_y, current_z=current_z, current_a=current_a))
    current_x = x0
    current_y = y0
    current_z = z0
    current_a = a0


    # Cut contour
    for i, (x, y) in enumerate(root_points[1:], 1):
        a, z = tip_points[i]
        lines.append(_format_move(x=x, y=y, z=z, a=a, f=feedrate, foam_width=foam_width, foam_depth=foam_depth, current_x=current_x, current_y=current_y, current_z=current_z, current_a=current_a))
        current_x = x
        current_y = y
        current_z = z
        current_a = a


    # Close the loop back to starting TE point (tiny vertical cut at TE)
    lines.append(_format_move(x=x0, y=y0, z=z0, a=a0, f=feedrate, foam_width=foam_width, foam_depth=foam_depth, current_x=current_x, current_y=current_y, current_z=current_z, current_a=current_a))
    current_x = x0
    current_y = y0
    current_z = z0
    current_a = a0
    #Move back to edge of block via original cut
    lines.append(_format_move(x=0, y=y0, z=z0, a=0, foam_width=foam_width, foam_depth=foam_depth, current_x=current_x, current_y=current_y, current_z=current_z, current_a=current_a))
    current_x = 0
    current_y = y0
    current_z = z0
    current_a = 0

     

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