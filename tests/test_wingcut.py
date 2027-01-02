"""The picture and the G-code come from the same foam-face paths."""

import json
import math
from pathlib import Path

from wingcut.airfoil import load_dat, naca4
from wingcut.cutting import closed_airfoil, place_surface
from wingcut.geometry import offset_polyline, signed_area
from wingcut.machine import carriages, project
from wingcut.model import JobSpec
from wingcut.plan import plan_job
from wingcut.projects import dump_project, load_document

ROOT = Path(__file__).resolve().parents[1]


def _spec(**kwargs) -> JobSpec:
    base = dict(
        root_chord=200.0,
        tip_chord=200.0,
        span=600.0,
        washout=0.0,
        kerf=0.0,
        front_gap=2.0,
        te_margin=12.0,
        le_margin=15.0,
        foam_height=50.0,
        foam_width=0.0,
        tower_separation=600.0,
        root_offset=0.0,
        points=40,
        naca="0012",
    )
    base.update(kwargs)
    return JobSpec(**base)


def _y_at(points, x):
    hits = []
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if abs(x2 - x1) < 1e-9:
            continue
        if (x1 - x) * (x2 - x) <= 0:
            t = (x - x1) / (x2 - x1)
            hits.append(y1 + t * (y2 - y1))
    return hits


def test_offset_grows_a_square_outward():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert signed_area(square) > 0
    grown = offset_polyline(square, -1.0, closed=True)
    assert len(grown) == len(square)
    assert min(y for _, y in grown) < -0.9
    assert max(y for _, y in grown) > 10.9


def test_naca_0012_and_bad_code():
    foil = naca4("0012", 30)
    assert len(foil.upper) == 30
    assert foil.upper[0][0] == 0.0
    assert abs(foil.upper[-1][0] - 1.0) < 1e-9
    thick = max(yu - yl for (_, yu), (_, yl) in zip(foil.upper, foil.lower))
    assert 0.09 < thick < 0.13
    bad = plan_job(_spec(naca="nope"))
    assert bad.error


def test_dat_files_and_selig(tmp_path):
    clark = load_dat(ROOT / "Airfoils" / "clark_y.dat", 40)
    assert clark.upper[0][0] == 0.0
    assert clark.upper[-1][0] == 1.0
    assert sum(y for _, y in clark.upper) > sum(y for _, y in clark.lower)
    k3 = load_dat(ROOT / "Airfoils" / "k3.dat", 50)
    assert len(k3.upper) == 50 and len(k3.lower) == 50
    mh = load_dat(ROOT / "Airfoils" / "mh45_Lednicer.DAT", 30)
    assert mh.upper[len(mh.upper) // 3][1] > mh.lower[len(mh.lower) // 3][1]
    selig = tmp_path / "selig.dat"
    selig.write_text(
        "Test section\n"
        "1.000 0.001\n0.750 0.040\n0.500 0.060\n0.250 0.040\n0.000 0.000\n"
        "0.250 -0.020\n0.500 -0.030\n0.750 -0.015\n1.000 0.000\n"
    )
    foil = load_dat(selig, 20)
    assert foil.upper[5][1] > foil.lower[5][1]
    assert foil.upper[0] == foil.lower[0]


def test_positive_washout_drops_the_tip_nose_about_the_trailing_edge():
    foil = naca4("0012", 30)
    flat_u, flat_l = place_surface(foil, 100, 0, 40, 0)
    washed, _ = place_surface(foil, 100, 0, 40, 4)
    assert washed[0][1] < flat_u[0][1] - 0.5
    assert abs(washed[-1][0] - flat_u[-1][0]) < 1e-6
    assert abs(washed[-1][1] - flat_u[-1][1]) < 1e-6
    ys = [y for _, y in flat_u + flat_l]
    assert abs((min(ys) + max(ys)) / 2.0 - 20.0) < 1e-6


def test_core_contour_is_counterclockwise():
    foil = naca4("0012", 40)
    upper, lower = place_surface(foil, 100, 0, 40, 0)
    assert signed_area(closed_airfoil(upper, lower)) > 0


def test_taper_aligns_trailing_edges_and_pairs_points():
    plan = plan_job(_spec(root_chord=200, tip_chord=120, washout=2.5, kerf=0.7, mode="core"))
    assert plan.error is None
    assert abs(plan.root.te[0] - plan.tip.te[0]) < 1e-6
    assert abs((plan.root.le[0] - plan.root.te[0]) - 200) < 0.6
    assert abs((plan.tip.le[0] - plan.tip.te[0]) - 120) < 2.0  # washout shortens the projected chord
    assert len(plan.root.wire) == len(plan.tip.wire)
    assert plan.tip.le[1] < plan.root.le[1]
    assert "tip shift" not in plan.gcode
    assert "feed 200.0 mm/min" in plan.gcode
    assert "F200.0" in plan.gcode


def test_tip_shift_moves_the_section_and_stays_in_the_program():
    common = dict(kerf=0, washout=3, root_chord=180, tip_chord=180, tower_separation=600, root_offset=0, span=600)
    plain = plan_job(_spec(**common))
    swept = plan_job(_spec(**common, tip_shift=24.5, side="left"))
    assert plain.error is None and swept.error is None
    assert abs(swept.root.te[0] - plain.root.te[0]) < 1e-6
    assert abs(swept.root.le[0] - plain.root.le[0]) < 1e-6
    assert abs(swept.tip.te[0] - plain.tip.te[0] - 24.5) < 1e-6
    assert abs(swept.tip.te[1] - plain.tip.te[1]) < 1e-6
    assert abs(swept.tip.le[0] - plain.tip.le[0] - 24.5) < 1e-6
    # The cut still enters on the back face. Only the section moves forward.
    assert abs(swept.tip.wire[0][0] - plain.tip.wire[0][0]) < 1e-6
    assert swept.foam_width == plain.foam_width + 24.5
    assert "tip shift 24.5 mm toward the leading edge" in swept.gcode
    assert "toward the leading edge" in swept.summary
    near, far = project(swept.carriage_root, swept.carriage_tip, 600, 0, 600)
    for a, b in zip(near, swept.tip.wire):
        assert math.dist(a, b) < 1e-4
    for a, b in zip(far, swept.root.wire):
        assert math.dist(a, b) < 1e-4

    mold = plan_job(_spec(mode="top", kerf=0, tip_shift=24.5, front_gap=2, foam_height=50))
    assert mold.error is None
    assert abs(mold.tip.finished[0][0]) < 1e-6
    assert abs(mold.root.finished[0][0]) < 1e-6
    assert abs(mold.tip.finished[-1][0] - mold.foam_width) < 1e-4
    assert abs(mold.tip.te[0] - mold.root.te[0] - 24.5) < 1e-6

    behind = plan_job(_spec(te_margin=12, tip_shift=-20, foam_width=400))
    assert any("behind the block" in note for note in behind.warnings)

    spec = _spec(tip_shift=33)
    saved = dump_project(spec, auto_width=True, le_margin=15, view="faces", show_travel=False)
    assert load_document(saved).spec.tip_shift == 33
    saved.pop("tip_shift")
    assert load_document(saved).spec.tip_shift == 0


def test_core_kerf_sits_outside_the_airfoil_and_does_not_change_the_part():
    plain = plan_job(_spec(mode="core", kerf=0))
    cut = plan_job(_spec(mode="core", kerf=2))
    assert plain.root.finished == cut.root.finished
    crown = max(cut.root.airfoil, key=lambda p: p[1])
    hits = _y_at(cut.root.wire, crown[0])
    assert hits
    assert abs(max(hits) - crown[1] - 1.0) < 0.25


def test_mold_kerf_sides_and_front_gap():
    top = plan_job(_spec(mode="top", kerf=2, front_gap=3))
    bottom = plan_job(_spec(mode="bottom", kerf=2, front_gap=3))
    assert top.error is None and bottom.error is None
    # Top blank is upside down: its section is the bottom section mirrored, and the wire sits above the valley.
    height = top.foam_height
    for upright, flipped in zip(bottom.root.airfoil, top.root.airfoil):
        assert abs(upright[0] - flipped[0]) < 1e-6
        assert abs(flipped[1] - (height - upright[1])) < 1e-6
    valley = min(top.root.airfoil, key=lambda p: p[1])
    top_hits = _y_at(top.root.wire, valley[0])
    assert abs(min(top_hits, key=lambda y: abs(y - valley[1])) - (valley[1] + 1.0)) < 0.3
    belly = min(bottom.root.airfoil, key=lambda p: p[1])
    bot_hits = _y_at(bottom.root.wire, belly[0])
    assert abs(min(bot_hits, key=lambda y: abs(y - belly[1])) - (belly[1] + 1.0)) < 0.3

    # Finished faces, not the wire: they meet on the back land and miss by the front gap.
    zero = plan_job(_spec(mode="top", kerf=0, front_gap=3))
    finished = zero.root.finished
    mate = zero.root.mate_finished
    assert abs(finished[0][1] - mate[0][1]) < 1e-6
    assert abs(finished[1][0] - zero.root.te[0]) < 1e-4
    assert abs(finished[-1][0] - mate[-1][0]) < 1e-6
    assert abs((finished[-1][1] - mate[-1][1]) - 3.0) < 1e-6
    # Wire centre on the land is half a kerf into the waste, above the foam that stays on the bench.
    assert abs((top.root.wire[0][1] - top.root.finished[0][1]) - 1.0) < 0.05
    assert abs((bottom.root.wire[0][1] - bottom.root.finished[0][1]) - 1.0) < 0.05
    assert "upside down" in top.gcode.lower()


def test_tower_round_trip_and_identity():
    face_root = [(0.0, 0.0), (200.0, 20.0), (400.0, 0.0)]
    face_tip = [(0.0, 0.0), (150.0, 15.0), (300.0, 0.0)]
    root_c, tip_c = carriages(face_root, face_tip, 900, 150, 600)
    back_root, back_tip = project(root_c, tip_c, 900, 150, 600)
    for a, b in zip(face_root, back_root):
        assert math.dist(a, b) < 1e-6
    for a, b in zip(face_tip, back_tip):
        assert math.dist(a, b) < 1e-6
    assert root_c[1][0] > face_root[1][0]
    assert tip_c[1][0] < face_tip[1][0]
    same_r, same_t = carriages(face_root, face_tip, 600, 0, 600)
    assert same_r == face_root and same_t == face_tip


def _chord(points):
    xs = [p[0] for p in points]
    return max(xs) - min(xs)


def test_left_wing_puts_the_root_on_the_far_face():
    sep, offset, span = 900.0, 100.0, 500.0
    common = dict(
        root_chord=200, tip_chord=120, kerf=0.0, washout=2.0,
        tower_separation=sep, root_offset=offset, span=span, points=30,
    )
    right = plan_job(_spec(**common, side="right"))
    left = plan_job(_spec(**common, side="left"))
    assert right.error is None and left.error is None
    assert abs(_chord(right.root.airfoil) - _chord(left.root.airfoil)) < 1e-6
    assert _chord(left.root.airfoil) > _chord(left.tip.airfoil)

    def same(path, other):
        assert len(path) == len(other)
        for a, b in zip(path, other):
            assert math.dist(a, b) < 1e-4

    near, far = project(left.carriage_root, left.carriage_tip, sep, offset, span)
    same(near, left.tip.wire)
    same(far, left.root.wire)
    near_r, far_r = project(right.carriage_root, right.carriage_tip, sep, offset, span)
    same(near_r, right.root.wire)
    same(far_r, right.tip.wire)
    assert _chord(left.carriage_root) < _chord(left.carriage_tip)
    assert _chord(right.carriage_root) > _chord(right.carriage_tip)
    assert "Root chord on A Z" in left.gcode
    assert "Root chord on X Y" in right.gcode
    assert left.summary.startswith("Left wing")


def test_gcode_matches_the_carriage_solution():
    plan = plan_job(_spec(
        mode="top", kerf=0.8, root_chord=200, tip_chord=140,
        tower_separation=900, root_offset=150, span=600, washout=1.5,
    ))
    assert plan.error is None
    back_root, back_tip = project(plan.carriage_root, plan.carriage_tip, 900, 150, 600)
    for a, b in zip(plan.root.wire, back_root):
        assert math.dist(a, b) < 1e-4
    for a, b in zip(plan.tip.wire, back_tip):
        assert math.dist(a, b) < 1e-4
    x, y = plan.carriage_root[0]
    assert f"X{x:.3f}" in plan.gcode
    assert f"Y{y:.3f}" in plan.gcode
    assert "G21" in plan.gcode and "G90" in plan.gcode
    assert "M3" in plan.gcode and "M5" in plan.gcode
    assert "G4 P5" in plan.gcode
    cuts = [move for move in plan.moves if not move.rapid]
    assert abs(cuts[0].x - plan.carriage_root[0][0]) < 1e-6
    assert abs(cuts[0].y - plan.carriage_root[0][1]) < 1e-6
    assert abs(cuts[1].a - plan.carriage_tip[1][0]) < 1e-6
    assert cuts[-1].y > plan.foam_height
    assert all(move.rapid for move in plan.moves[:3])
    # No rapid below the top of the block: the only G0 vertical is the safe height.
    for line in plan.gcode.splitlines():
        if line.startswith("G0 Y"):
            height = float(line.split()[1][1:])
            assert height > plan.foam_height


def test_cnc_and_3d_views_draw():
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure
    from wingcut.draw import draw_cnc_path, draw_machine_3d

    plan = plan_job(_spec(root_chord=200, tip_chord=140, tower_separation=900, root_offset=150, span=600, kerf=0.8, mode="top"))
    assert plan.error is None
    fig = Figure()
    draw_cnc_path(fig.add_subplot(211), plan.moves, end="root", show_travel=False, title="root")
    draw_cnc_path(fig.add_subplot(212), plan.moves, end="tip", show_travel=True, title="tip")
    fig3 = Figure()
    ax3 = fig3.add_subplot(111, projection="3d")
    draw_machine_3d(ax3, plan, show_travel=False)
    fig3.canvas.draw()
    ranges = (
        ax3.get_xlim3d()[1] - ax3.get_xlim3d()[0],
        ax3.get_ylim3d()[1] - ax3.get_ylim3d()[0],
        ax3.get_zlim3d()[1] - ax3.get_zlim3d()[0],
    )
    aspect = ax3.get_box_aspect()
    assert ranges[2] < ranges[1] * 0.2
    for part, span in zip(aspect, ranges):
        assert abs(part / aspect[1] - span / ranges[1]) < 1e-6
    assert ax3._focal_length == math.inf


def test_3d_zoom_magnifies_without_stretching_one_axis():
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure
    from wingcut.draw import draw_machine_3d, set_equal_scale

    plan = plan_job(_spec(root_chord=200, tip_chord=140, tower_separation=900, root_offset=150, span=600, kerf=0.8))
    fig = Figure()
    ax = fig.add_subplot(111, projection="3d")
    draw_machine_3d(ax, plan, show_travel=False)

    def separation(zoom):
        set_equal_scale(ax, zoom=zoom)
        matrix = ax.get_proj()

        def project(x, y, z):
            point = matrix @ np.array([x, y, z, 1.0])
            return point[:3] / point[3]

        height = np.linalg.norm(project(0, 400, 40) - project(0, 400, 0))
        chord = np.linalg.norm(project(40, 400, 0) - project(0, 400, 0))
        return height, chord

    near, across = separation(1)
    bigger, across_big = separation(2)
    assert abs(near - across) / across < 1e-6
    assert abs(bigger - across_big) / across_big < 1e-6
    assert bigger > near * 1.9


def test_tower_geometry_is_reported_instead_of_a_traceback():
    plan = plan_job(_spec(span=800, tower_separation=900, root_offset=200))
    assert plan.error
    assert "towers" in plan.error.lower() or "room" in plan.error.lower()


def test_project_files_open_with_the_wing_numbers():
    flying_path = ROOT / "projects" / "FlyingWing.json"
    before = flying_path.read_text()
    flying = load_document(json.loads(before))
    assert flying.legacy is False
    assert flying.spec.source == "file"
    assert flying.spec.root_chord == 262
    assert flying.spec.tip_chord == 165
    assert flying.spec.span == 600
    assert flying.spec.washout == 2
    assert flying.spec.kerf == 2
    assert flying.spec.mode == "core"
    assert flying.spec.tower_separation == 900
    assert flying.spec.root_offset == 150
    assert flying.spec.foam_width == 400
    assert flying.spec.foam_height == 50
    assert flying.spec.feed == 40
    assert flying.spec.points == 108
    assert flying.spec.root_thickness_pct == 8
    assert flying.spec.te_margin == 15
    assert flying.auto_width is False
    assert Path(flying.spec.dat_path).name == "k3.dat"
    assert Path(flying.spec.dat_path).is_file()
    assert flying.spec.side == "left"
    flying_plan = plan_job(flying.spec)
    assert flying_plan.error is None
    assert flying_plan.side == "left"
    assert flying_path.read_text() == before
    assert "old file" not in before.lower()

    other = load_document(json.loads((ROOT / "projects" / "test.json").read_text()))
    assert other.legacy is False
    assert Path(other.spec.dat_path).name == "mh45_Lednicer.DAT"
    assert other.spec.kerf == 0
    assert other.spec.tower_separation == 900
    assert other.spec.te_margin == 10
    assert other.spec.foam_width == 300
    assert other.spec.foam_height == 40

    short = load_document(json.loads((ROOT / "projects" / "Test123.json").read_text()))
    assert short.legacy is False
    assert short.spec.span == 100
    assert short.spec.tower_separation == 900
    assert short.spec.foam_width == 300
    assert plan_job(short.spec).error is None


def test_sparrow_panels_plan():
    panels = [
        "SparrowWingRight",
        "SparrowWingLeft",
        "SparrowTailRight",
        "SparrowTailLeft",
        "SparrowFin",
    ]
    docs = {}
    for name in panels:
        doc = load_document(json.loads((ROOT / "projects" / f"{name}.json").read_text()))
        plan = plan_job(doc.spec)
        assert plan.error is None
        assert plan.warnings == []
        docs[name] = doc.spec

    wing_right = docs["SparrowWingRight"]
    wing_left = docs["SparrowWingLeft"]
    assert wing_right.side == "right"
    assert wing_left.side == "left"
    assert wing_right.root_chord == wing_left.root_chord == 190
    assert wing_right.tip_chord == wing_left.tip_chord == 140
    assert wing_right.span == wing_left.span == 500
    assert wing_right.washout == wing_left.washout == 2
    assert wing_right.foam_height == 40
    assert wing_right.foam_width == 220
    assert wing_right.tower_separation == 700
    assert Path(wing_right.dat_path).name == "clark_y.dat"
    assert Path(wing_right.dat_path).is_file()

    tail_right = docs["SparrowTailRight"]
    tail_left = docs["SparrowTailLeft"]
    assert tail_right.side == "right"
    assert tail_left.side == "left"
    assert tail_right.source == tail_left.source == "naca"
    assert tail_right.naca == "0009"
    assert tail_right.washout == 0
    assert tail_right.span == 220
    assert tail_right.root_chord == 120
    assert tail_right.foam_height == 30

    fin = docs["SparrowFin"]
    assert fin.side == "right"
    assert fin.naca == "0009"
    assert fin.washout == 0
    assert fin.root_chord == 150
    assert fin.tip_chord == 90
    assert fin.span == 180
    assert fin.foam_width == 180
    assert fin.tower_separation == 380


def test_saved_project_round_trip():
    spec = JobSpec(
        source="file", dat_path="k3.dat", root_chord=262, tip_chord=165, washout=2,
        mode="top", foam_width=400, le_margin=0, kerf=2, tower_separation=900, root_offset=150,
    )
    data = dump_project(spec, auto_width=False, le_margin=18, view="3d", show_travel=True)
    doc = load_document(data)
    assert doc.legacy is False
    assert doc.spec.root_chord == 262
    assert doc.spec.tip_chord == 165
    assert doc.spec.washout == 2
    assert doc.spec.mode == "top"
    assert doc.spec.foam_width == 400
    assert doc.spec.le_margin == 0
    assert doc.spec.kerf == 2
    assert doc.le_margin == 18
    assert doc.auto_width is False
    assert doc.view == "3d"
    assert doc.show_travel is True
    assert Path(doc.spec.dat_path).name == "k3.dat"


def test_legacy_kerf_units_and_cut_mode():
    disabled = load_document({
        "airfoil_type": "NACA", "naca_code": "0012", "kerf": "0.1",
        "kerf_enable": False, "span_length": "500",
    })
    assert disabled.spec.source == "naca"
    assert disabled.spec.naca == "0012"
    assert disabled.spec.kerf == 0
    inches = load_document({
        "airfoil_type": "NACA", "kerf": "0.1", "kerf_units": "inches",
        "kerf_enable": True, "span_length": "500", "cut_mode": "Upper Only",
    })
    assert abs(inches.spec.kerf - 2.54) < 1e-9
    assert inches.spec.mode == "top"
    shifted = load_document({
        "airfoil_type": "File-based",
        "selected_dat": "k3.dat",
        "offset_y": "3",
        "offset_z": "3",
        "span_length": "600",
        "foam_depth": "200",
        "wire_length": "15",
        "wing_type": "Left",
    })
    assert shifted.legacy is True
    assert shifted.spec.span == 600
    assert shifted.spec.tower_separation == 900
    assert shifted.spec.side == "left"
    assert Path(shifted.spec.dat_path).name == "k3.dat"


def test_window_lists_flying_wing_and_opens_it(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import wingcut.app as appmod

    monkeypatch.setattr(appmod, "SETTINGS_PATH", tmp_path / "wingcut_settings.json")
    flying_path = ROOT / "projects" / "FlyingWing.json"
    before = flying_path.read_bytes()
    QApplication.instance() or QApplication([])
    window = appmod.MainWindow()
    try:
        names = [window.project.itemText(i) for i in range(window.project.count())]
        assert "FlyingWing" in names
        assert "test" in names
        assert "Test123" in names
        menu_titles = []
        for action in window.menuBar().actions():
            menu = action.menu()
            if menu is not None:
                menu_titles.extend(item.text() for item in menu.actions())
        assert "Open…" in menu_titles
        assert "Save" in menu_titles
        assert "Save As…" in menu_titles
        window.project.setCurrentIndex(window.project.findText("FlyingWing"))
        assert window.root_chord.value() == 262
        assert window.tip_chord.value() == 165
        assert window.washout.value() == 2
        assert window.kerf.value() == 2
        assert window.span.value() == 600
        assert window.mode.currentData() == "core"
        assert window.side.currentData() == "left"
        assert window.windowTitle() == "WingWire — FlyingWing"
        assert "old file" not in window.summary.text().lower()
        assert "left wing" in window.summary.text().lower()
        saved = tmp_path / "CopiedWing.json"
        window._write_project(saved)
        copy = load_document(json.loads(saved.read_text()))
        assert copy.legacy is False
        assert copy.spec.root_chord == 262
        assert copy.spec.tip_chord == 165
        assert flying_path.read_bytes() == before
        assert "Undo" in menu_titles or window.undo_action.text().startswith("Undo")
    finally:
        window.close()


def _form(*, auto_width: bool = True, project_path: str | None = None, **overrides):
    from dataclasses import replace

    from wingcut.history import EditState
    from wingcut.projects import ProjectDocument

    spec = replace(JobSpec(), **overrides)
    return EditState(
        ProjectDocument(spec=spec, auto_width=auto_width, le_margin=spec.le_margin),
        project_path,
    )


def test_scroll_burst_is_one_undo_step():
    from wingcut.history import EditHistory, restored_text

    history = EditHistory()
    start = _form(root_chord=200.0, span=600.0, auto_width=True, foam_width=227.0)
    history.reset(start)
    start.document.spec.root_chord = 111
    assert history.baseline.document.spec.root_chord == 200
    start.document.spec.root_chord = 200
    fitted = _form(root_chord=200.0, span=600.0, auto_width=True, foam_width=250.0)
    history.note()
    assert history.commit(fitted) is False
    history.note()
    history.note()
    end = _form(root_chord=209.0, span=600.0, auto_width=True, foam_width=260.0)
    assert history.commit(end)
    end.document.spec.root_chord = 1
    fitted.document.spec.root_chord = 2
    assert history.baseline.document.spec.root_chord == 209
    assert history.past[0].document.spec.root_chord == 200
    end.document.spec.root_chord = 209
    assert len(history.past) == 1
    assert restored_text(start, end) == "Root chord is 200 mm again."
    assert history.undo(end).document.spec.root_chord == 200
    assert [item.document.spec.root_chord for item in history.future] == [209.0]
    redone = history.redo(_form(root_chord=200.0, auto_width=True, foam_width=227.0))
    assert redone.document.spec.root_chord == 209
    assert history.undo(redone).document.spec.root_chord == 200
    assert [item.document.spec.root_chord for item in history.future] == [209.0]
    history.note()
    assert history.commit(_form(root_chord=180.0, span=600.0, auto_width=True, foam_width=200.0))
    assert history.future == []


def test_redo_keeps_future_while_a_gesture_is_open():
    from wingcut.history import EditHistory

    history = EditHistory()
    original = _form(root_chord=200.0)
    edited = _form(root_chord=209.0)
    history.reset(original)
    history.note()
    assert history.commit(edited)
    assert history.undo(edited).document.spec.root_chord == 200
    assert [item.document.spec.root_chord for item in history.future] == [209.0]

    history.note()
    assert history.redo(_form(root_chord=205.0)) is None
    assert [item.document.spec.root_chord for item in history.future] == [209.0]
    assert history.pending is not None

    restored = history.redo(original)
    assert restored is not None and restored.document.spec.root_chord == 209.0
    assert history.pending is None
    assert history.future == []


def test_undo_puts_back_the_number_before_a_scroll(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import wingcut.app as appmod

    monkeypatch.setattr(appmod, "SETTINGS_PATH", tmp_path / "wingcut_settings.json")
    QApplication.instance() or QApplication([])
    window = appmod.MainWindow()
    try:
        assert window.undo_btn.isEnabled() is False
        original = window.root_chord.value()
        window.root_chord.setValue(180)
        window.project.setCurrentIndex(window.project.findText("FlyingWing"))
        assert window.root_chord.value() == 262
        window._undo()
        assert window.root_chord.value() == 180
        assert window.windowTitle() == "WingWire"
        window._undo()
        assert window.root_chord.value() == original
        assert window.windowTitle() == "WingWire"

        window.view.setCurrentIndex(2)
        assert window.undo_btn.isEnabled() is False
        window.root_chord.setValue(original + 5)
        window.root_chord.setValue(original + 9)
        assert window.undo_action.text() == "Undo Root chord"
        window._undo()
        assert window.root_chord.value() == original
        assert window.statusBar().currentMessage() == f"Root chord is {original:g} mm again."
        window._redo()
        assert window.root_chord.value() == original + 9

        window.span.setValue(500)
        window._commit_gesture()
        window.span.setValue(400)
        window._undo()
        assert window.span.value() == 500
        window._undo()
        assert window.span.value() == 600

        fitted = window.foam_width.value()
        chord = window.root_chord.value()
        window.root_chord.setValue(chord + 40)
        window._rebuild()
        assert window.foam_width.value() != fitted
        window._commit_gesture()
        window._undo()
        assert window.auto_width.isChecked() is True
        assert window.root_chord.value() == chord
        assert window.foam_width.value() == fitted

        window.auto_width.setChecked(False)
        window._commit_gesture()
        window.foam_width.setValue(0)
        window._commit_gesture()
        window.foam_width.setValue(40)
        window._undo()
        assert window.foam_width.value() == 0
        assert window.auto_width.isChecked() is False
    finally:
        window.close()


def test_focus_in_commits_only_when_the_field_changes(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QFocusEvent
    from PySide6.QtWidgets import QApplication

    import wingcut.app as appmod

    monkeypatch.setattr(appmod, "SETTINGS_PATH", tmp_path / "wingcut_settings.json")
    app = QApplication.instance() or QApplication([])
    window = appmod.MainWindow()
    window.show()
    try:
        chord = window.root_chord.value()
        window.root_chord.setFocus()
        app.processEvents()
        window.root_chord.setValue(chord + 9)
        assert window._gesture_field is window.root_chord
        past = len(window._history.past)
        window.eventFilter(window.root_chord, QFocusEvent(QEvent.Type.FocusIn))
        assert window._history.pending is not None
        assert len(window._history.past) == past
        window.eventFilter(window.span, QFocusEvent(QEvent.Type.FocusIn))
        assert window._history.pending is None
        assert len(window._history.past) == past + 1
        window._undo()
        assert window.root_chord.value() == chord

        window.span.setFocus()
        app.processEvents()
        assert app.focusWidget() is not window.root_chord
        window.root_chord.setValue(chord + 4)
        assert window._gesture_field is window.root_chord
        window.eventFilter(window.span, QFocusEvent(QEvent.Type.FocusIn))
        assert window._history.pending is None
        window._undo()
        assert window.root_chord.value() == chord
    finally:
        window.close()


def test_redo_while_a_gesture_is_open_keeps_the_future(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import wingcut.app as appmod

    monkeypatch.setattr(appmod, "SETTINGS_PATH", tmp_path / "wingcut_settings.json")
    QApplication.instance() or QApplication([])
    window = appmod.MainWindow()
    try:
        original = window.root_chord.value()
        window.root_chord.setValue(original + 9)
        window._commit_gesture()
        window._undo()
        assert window.redo_action.isEnabled() is True
        window.span.setValue(500)
        window._redo()
        assert window.span.value() == 500
        assert window.root_chord.value() == original
        assert window.redo_action.isEnabled() is True
        window.span.setValue(600)
        window._redo()
        assert window.root_chord.value() == original + 9
        assert window.span.value() == 600
    finally:
        window.close()
