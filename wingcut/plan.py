"""Turn a JobSpec into foam-face geometry, carriage moves, and G-code."""

from __future__ import annotations

from . import APP_NAME
from .airfoil import load_dat, naca4, thickness_fraction
from .cutting import build_face, place_surface
from .gcode import build_moves, format_program
from .geometry import bbox, offset_polyline, translate
from .machine import carriages
from .model import (
    MODE_BOTTOM,
    MODE_CORE,
    MODE_LABELS,
    MODE_TOP,
    MODES,
    SIDE_LEFT,
    SIDES,
    CutPlan,
    FaceGeom,
    JobSpec,
)

Point = tuple[float, float]


def plan_job(spec: JobSpec) -> CutPlan:
    try:
        _validate(spec)
        foil = _load(spec)
        width = _foam_width(spec)
        root_upper, root_lower = place_surface(
            foil, spec.root_chord, spec.root_thickness_pct, spec.foam_height, 0.0
        )
        tip_upper, tip_lower = place_surface(
            foil, spec.tip_chord, spec.tip_thickness_pct, spec.foam_height, spec.washout
        )
        # Washout has already turned about the tip trailing edge. Positive shift is +machine X.
        tip_upper, tip_lower = translate(tip_upper, -spec.tip_shift, 0.0), translate(tip_lower, -spec.tip_shift, 0.0)
        root = _face(root_upper, root_lower, spec.root_chord, width, spec)
        tip = _face(tip_upper, tip_lower, spec.tip_chord, width, spec)
        if spec.mode in (MODE_TOP, MODE_BOTTOM):
            mate = MODE_BOTTOM if spec.mode == MODE_TOP else MODE_TOP
            mate_spec = _with_mode(spec, mate)
            root.mate_finished = _face(root_upper, root_lower, spec.root_chord, width, mate_spec).finished
            tip.mate_finished = _face(tip_upper, tip_lower, spec.tip_chord, width, mate_spec).finished
        if spec.mode == MODE_TOP:
            _flip_onto_bench(root, spec.foam_height)
            _flip_onto_bench(tip, spec.foam_height)
        near, far = (tip, root) if spec.side == SIDE_LEFT else (root, tip)
        carriage_root, carriage_tip = carriages(
            near.wire, far.wire, spec.tower_separation, spec.root_offset, spec.span
        )
    except (OSError, ValueError) as exc:
        return _failed(spec, str(exc))

    warnings = _warnings(spec, width, root, tip)
    summary = _summary(spec, foil, root, tip)
    comments = [
        f"{APP_NAME} {MODE_LABELS[spec.mode]} {foil.name}",
        f"root {spec.root_chord:.1f} tip {spec.tip_chord:.1f} span {spec.span:.1f} washout {spec.washout:.2f}",
        f"kerf {spec.kerf:.2f} mm, front gap {spec.front_gap:.2f} mm, back land {spec.te_margin:.1f} mm",
        _side_comment(spec),
    ]
    if abs(spec.tip_shift) > 1e-6:
        comments.append(f"tip shift {spec.tip_shift:.1f} mm toward the leading edge")
    comments.append(f"feed {spec.feed:.1f} mm/min")
    if spec.mode == MODE_TOP:
        comments.append("Top mold is cut upside down, so the foam you keep is on the bench.")
    moves = build_moves(carriage_root, carriage_tip, foam_height=spec.foam_height)
    gcode = format_program(moves, feed=spec.feed, warmup_s=spec.warmup_s, comments=comments)
    return CutPlan(
        summary=summary,
        gcode=gcode,
        warnings=warnings,
        error=None,
        foam_width=width,
        foam_height=spec.foam_height,
        mode=spec.mode,
        root=root,
        tip=tip,
        carriage_root=carriage_root,
        carriage_tip=carriage_tip,
        moves=moves,
        span=spec.span,
        root_offset=spec.root_offset,
        tower_separation=spec.tower_separation,
        side=spec.side,
    )


def _face(upper, lower, chord: float, width: float, spec: JobSpec) -> FaceGeom:
    airfoil, finished, wire = build_face(
        upper,
        lower,
        chord=chord,
        foam_width=width,
        te_margin=spec.te_margin,
        mode=spec.mode,
        kerf=spec.kerf,
        front_gap=spec.front_gap,
    )
    return FaceGeom(
        airfoil=airfoil,
        finished=finished,
        wire=wire,
        kerf_edges=_kerf_edges(wire, spec.kerf),
        le=_end_point(upper, chord, spec.te_margin, leading=True),
        te=_end_point(upper, chord, spec.te_margin, leading=False),
    )


def _flip_onto_bench(face: FaceGeom, foam_height: float) -> None:
    """Turn the top blank over. The half you keep then lies on the bench, and the waste is above the wire."""

    def flip(points: list[Point]) -> list[Point]:
        return [(x, foam_height - y) for x, y in points]

    face.airfoil = flip(face.airfoil)
    face.finished = flip(face.finished)
    face.wire = flip(face.wire)
    face.kerf_edges = [flip(edge) for edge in face.kerf_edges]
    face.mate_finished = flip(face.mate_finished)
    face.le = (face.le[0], foam_height - face.le[1])
    face.te = (face.te[0], foam_height - face.te[1])


def _end_point(upper, chord: float, te_margin: float, *, leading: bool) -> Point:
    x, y = upper[0] if leading else upper[-1]
    return (te_margin + (chord - x), y)


def _kerf_edges(wire: list[Point], kerf: float) -> list[list[Point]]:
    """The two sides of the melted slot. Drawn as lines so a closed path does not fill itself in."""
    if kerf <= 0 or len(wire) < 2:
        return []
    return [
        offset_polyline(wire, kerf / 2.0, closed=False),
        offset_polyline(wire, -kerf / 2.0, closed=False),
    ]


def _load(spec: JobSpec):
    if spec.source == "file":
        if not spec.dat_path.strip():
            raise ValueError("Choose an airfoil file.")
        return load_dat(spec.dat_path, spec.points)
    return naca4(spec.naca, spec.points)


def _validate(spec: JobSpec) -> None:
    if spec.mode not in MODES:
        raise ValueError(f"Unknown cut: {spec.mode}")
    if spec.side not in SIDES:
        raise ValueError(f"Unknown wing side: {spec.side}")
    if spec.root_chord <= 0 or spec.tip_chord <= 0:
        raise ValueError("Chord must be positive.")
    if spec.foam_height <= 0:
        raise ValueError("Foam height must be positive.")
    if spec.kerf < 0 or spec.front_gap < 0 or spec.te_margin < 0 or spec.le_margin < 0:
        raise ValueError("Kerf, front gap, and margins cannot be negative.")
    if spec.feed <= 0:
        raise ValueError("Feed must be positive.")
    if spec.points < 8:
        raise ValueError("Use at least 8 points along the chord.")


def _chord_reach(spec: JobSpec) -> float:
    """Machine X of the further leading edge, before the front foam."""
    return spec.te_margin + max(spec.root_chord, spec.tip_chord + spec.tip_shift)


def _foam_width(spec: JobSpec) -> float:
    needed = _chord_reach(spec) + spec.le_margin
    if spec.foam_width <= 0:
        return needed
    return spec.foam_width


def _with_mode(spec: JobSpec, mode: str) -> JobSpec:
    data = spec.to_json()
    data["mode"] = mode
    return JobSpec.from_json(data)


def _warnings(spec: JobSpec, width: float, root: FaceGeom, tip: FaceGeom) -> list[str]:
    notes: list[str] = []
    if width + 0.1 < _chord_reach(spec):
        notes.append("The chord does not fit in the block. Widen it, shorten a chord, or reduce the tip shift.")
    for name, face in (("Root", root), ("Tip", tip)):
        if face.le[0] > width + 0.2:
            notes.append(f"The {name.lower()} leading edge is past the front of the block.")
        if min(x for x, _ in face.airfoil) < -0.2:
            notes.append(
                f"The {name.lower()} trailing edge is behind the block. Add back land, or move the tip shift forward."
            )
        _, _, y0, y1 = bbox(face.airfoil)
        if y0 < -0.2 or y1 > spec.foam_height + 0.2:
            notes.append(f"The {name.lower()} sticks out of the foam. Use a taller block or less washout.")
    return notes


def _summary(spec: JobSpec, foil, root: FaceGeom, tip: FaceGeom) -> str:
    frac = thickness_fraction(foil)
    root_thk = spec.root_chord * frac * (1.0 + spec.root_thickness_pct / 100.0)
    tip_thk = spec.tip_chord * frac * (1.0 + spec.tip_thickness_pct / 100.0)
    text = (
        f"{_side_sentence(spec)} {MODE_LABELS[spec.mode]} of {foil.name}. "
        f"Root {spec.root_chord:.0f} × {root_thk:.1f} mm, "
        f"tip {spec.tip_chord:.0f} × {tip_thk:.1f} mm, "
        f"span {spec.span:.0f} mm."
    )
    if abs(spec.washout) > 1e-6:
        text += f" Tip nose-down {spec.washout:.1f}°."
    text += _tip_shift_sentence(spec)
    if spec.mode == MODE_CORE:
        text += " The wire runs outside the core by half the kerf and enters at the trailing edge."
    else:
        text += (
            f" The two blocks clamp on the {spec.te_margin:.0f} mm land at the back"
            f" and stay {spec.front_gap:.1f} mm apart at the front."
        )
        if spec.mode == MODE_TOP:
            text += " The blank is upside down, so the foam you keep is on the bench."
    text += " " + _tower_sentence(spec, root, tip)
    return text


def _tip_shift_sentence(spec: JobSpec) -> str:
    if spec.tip_shift > 1e-6:
        return f" Tip section {spec.tip_shift:.1f} mm toward the leading edge."
    if spec.tip_shift < -1e-6:
        return f" Tip section {abs(spec.tip_shift):.1f} mm toward the trailing edge."
    return ""


def _side_sentence(spec: JobSpec) -> str:
    if spec.side == SIDE_LEFT:
        return "Left wing, root at the A/Z tower."
    return "Right wing, root at the X/Y tower."


def _side_comment(spec: JobSpec) -> str:
    if spec.side == SIDE_LEFT:
        return "Left wing. Root chord on A Z, tip chord on X Y."
    return "Right wing. Root chord on X Y, tip chord on A Z."


def _tower_sentence(spec: JobSpec, root: FaceGeom, tip: FaceGeom) -> str:
    near, far = (tip, root) if spec.side == SIDE_LEFT else (root, tip)
    try:
        xy, az = carriages(near.airfoil, far.airfoil, spec.tower_separation, spec.root_offset, spec.span)
    except ValueError:
        return ""
    xy_pct = _width_change(near.airfoil, xy)
    az_pct = _width_change(far.airfoil, az)
    if abs(xy_pct) < 0.5 and abs(az_pct) < 0.5:
        return "The foam fills the gap between the towers, so each carriage follows its face."
    return (
        f"Tower compensation: X/Y carriage chord {xy_pct:+.0f}%, "
        f"A/Z carriage chord {az_pct:+.0f}%, so the wire hits the faces."
    )


def _width_change(face: list[Point], carriage: list[Point]) -> float:
    face_w = _span_x(face)
    carr_w = _span_x(carriage)
    if face_w < 1e-6:
        return 0.0
    return (carr_w / face_w - 1.0) * 100.0


def _span_x(points: list[Point]) -> float:
    xs = [p[0] for p in points]
    return max(xs) - min(xs)


def _failed(spec: JobSpec, message: str) -> CutPlan:
    return CutPlan(
        summary="",
        gcode="",
        warnings=[],
        error=message,
        foam_width=spec.foam_width,
        foam_height=spec.foam_height,
        mode=spec.mode,
        root=None,
        tip=None,
    )
