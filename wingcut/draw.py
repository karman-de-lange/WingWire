"""Draw one foam face. Machine coordinates: trailing edge toward the left."""

from __future__ import annotations

import matplotlib
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401  (registers the 3d projection)

matplotlib.rcParams["font.family"] = "DejaVu Sans"

from .geometry import bbox
from .model import MODE_CORE, FaceGeom


def draw_face(ax, face: FaceGeom, *, foam_width: float, foam_height: float, mode: str, title: str) -> None:
    ax.clear()
    ax.add_patch(
        Rectangle((0, 0), foam_width, foam_height, facecolor="#efe6d6", edgecolor="#b7aa96", linewidth=1.0, zorder=0)
    )
    for edge in face.kerf_edges:
        _plot(ax, edge, color="#e09a62", lw=0.9, alpha=0.9, zorder=1)

    if mode == MODE_CORE:
        _plot(ax, _closed(face.airfoil), color="#1b7f6b", lw=1.6, zorder=3)
        if len(face.wire) >= 2:
            ax.plot(
                [face.wire[0][0], face.wire[1][0]],
                [face.wire[0][1], face.wire[1][1]],
                color="#1b7f6b",
                lw=2.4,
                zorder=4,
            )
            ax.annotate("entry", face.wire[0], textcoords="offset points", xytext=(4, -12), fontsize=8, color="#1b7f6b")
    else:
        _plot(ax, _closed(face.airfoil), color="#8d99a6", lw=1.0, zorder=2)
        _plot(ax, face.finished, color="#1b7f6b", lw=1.6, zorder=3)
        if len(face.finished) >= 2:
            ax.plot(
                [face.finished[0][0], face.finished[1][0]],
                [face.finished[0][1], face.finished[1][1]],
                color="#1b7f6b",
                lw=3.0,
                zorder=4,
            )
            mid = ((face.finished[0][0] + face.finished[1][0]) / 2.0, face.finished[0][1])
            ax.annotate("clamps here", mid, textcoords="offset points", xytext=(0, 8), fontsize=8, color="#1b7f6b")
        if face.mate_finished:
            _plot(ax, face.mate_finished, color="#1b7f6b", lw=1.0, ls="--", alpha=0.75, zorder=3)
            _annotate_gap(ax, face, foam_width)

    _plot(ax, face.wire, color="#d35400", lw=1.15, zorder=5)
    ax.scatter([face.le[0], face.te[0]], [face.le[1], face.te[1]], s=14, c="#243039", zorder=6)
    ax.annotate("LE", face.le, textcoords="offset points", xytext=(5, 6), fontsize=8, color="#243039")
    ax.annotate("TE", face.te, textcoords="offset points", xytext=(-16, 6), fontsize=8, color="#243039")

    xs = [0.0, foam_width]
    ys = [0.0, foam_height]
    for seq in (face.airfoil, face.wire, face.finished, face.mate_finished, *face.kerf_edges):
        if not seq:
            continue
        x0, x1, y0, y1 = bbox(seq)
        xs.extend((x0, x1))
        ys.extend((y0, y1))
    pad = 6.0
    ax.set_xlim(min(xs) - pad, max(xs) + pad)
    ax.set_ylim(min(ys) - pad, max(ys) + pad)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title(title, loc="left", fontsize=11, color="#243039")
    ax.tick_params(labelsize=8, colors="#5c6770")
    ax.set_xlabel("mm    trailing edge at the left, leading edge to the right", fontsize=8, color="#5c6770")
    for spine in ax.spines.values():
        spine.set_color("#d5d0c8")


def _annotate_gap(ax, face: FaceGeom, foam_width: float) -> None:
    if not face.finished or not face.mate_finished:
        return
    y_a = face.finished[-1][1]
    y_b = face.mate_finished[-1][1]
    x = min(foam_width, max(face.finished[-1][0], face.mate_finished[-1][0]))
    ax.annotate(
        "",
        xy=(x, max(y_a, y_b)),
        xytext=(x, min(y_a, y_b)),
        arrowprops={"arrowstyle": "<->", "color": "#1b7f6b", "lw": 0.8},
    )
    ax.annotate(
        "front gap",
        (x, (y_a + y_b) / 2.0),
        textcoords="offset points",
        xytext=(-52, 0),
        fontsize=8,
        color="#1b7f6b",
        va="center",
    )


def _closed(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not points:
        return []
    if points[0] == points[-1]:
        return points
    return [*points, points[0]]


def _plot(ax, points, **style) -> None:
    if len(points) < 2:
        return
    xs, ys = zip(*points)
    ax.plot(xs, ys, **style)


def draw_cnc_path(ax, moves, *, end: str, show_travel: bool, title: str) -> None:
    """The feed the carriage actually runs. Root is X/Y, tip is A/Z."""
    ax.clear()
    cut_label = True
    travel_label = True
    for prev, cur in zip(moves, moves[1:]):
        if cur.rapid and not show_travel:
            continue
        if end == "root":
            x0, y0, x1, y1 = prev.x, prev.y, cur.x, cur.y
        else:
            x0, y0, x1, y1 = prev.a, prev.z, cur.a, cur.z
        if cur.rapid:
            label = "travel" if travel_label else None
            travel_label = False
            ax.plot([x0, x1], [y0, y1], color="#8d99a6", lw=1.0, ls="--", label=label, zorder=2)
        else:
            label = "cut" if cut_label else None
            cut_label = False
            ax.plot([x0, x1], [y0, y1], color="#d35400", lw=1.6, label=label, zorder=3)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title(title, loc="left", fontsize=11, color="#243039")
    ax.tick_params(labelsize=8, colors="#5c6770")
    if end == "root":
        ax.set_xlabel("X mm    root carriage", fontsize=8, color="#5c6770")
        ax.set_ylabel("Y mm", fontsize=8, color="#5c6770")
    else:
        ax.set_xlabel("A mm    tip carriage", fontsize=8, color="#5c6770")
        ax.set_ylabel("Z mm", fontsize=8, color="#5c6770")
    ax.legend(loc="upper right", fontsize=8, frameon=False)
    ax.margins(0.08)
    for spine in ax.spines.values():
        spine.set_color("#d5d0c8")


def draw_machine_3d(ax, plan, *, show_travel: bool) -> None:
    """Wing in the block, and the hot wire between the two carriages."""
    import numpy as np

    ax.clear()
    width = plan.foam_width
    height = plan.foam_height
    y0 = plan.root_offset
    y1 = plan.root_offset + plan.span
    span_axis = plan.tower_separation
    near, far = (plan.tip, plan.root) if getattr(plan, "side", "right") == "left" else (plan.root, plan.tip)

    _wireframe_block(ax, width, height, y0, y1)
    if near is not None and far is not None and len(near.airfoil) == len(far.airfoil):
        _ruled_surface(ax, np, _closed(near.airfoil), _closed(far.airfoil), y0, y1, "#1b7f6b", 0.35)

    _polyline_at_span(ax, plan.carriage_root, 0.0, "#8a3b12", 1.5)
    _polyline_at_span(ax, plan.carriage_tip, span_axis, "#8a3b12", 1.5)
    _polyline_at_span(ax, near.wire if near else [], y0, "#d35400", 2.0)
    _polyline_at_span(ax, far.wire if far else [], y1, "#d35400", 2.0)

    step = max(1, len(plan.carriage_root) // 28)
    for index in range(0, len(plan.carriage_root), step):
        xr, yr = plan.carriage_root[index]
        xt, zt = plan.carriage_tip[index]
        ax.plot([xr, xt], [0.0, span_axis], [yr, zt], color="#d35400", lw=0.7, alpha=0.55)

    if show_travel:
        _draw_tower_travel(ax, plan.moves, 0.0, "root")
        _draw_tower_travel(ax, plan.moves, span_axis, "tip")

    ax.set_xlabel("Chord (mm)", fontsize=8)
    ax.set_ylabel("From root tower (mm)", fontsize=8)
    ax.set_zlabel("Height (mm)", fontsize=8)
    ax.set_title("Green wing, orange wire. Dark lines are the carriages.", loc="left", fontsize=11, color="#243039")
    ax.set_proj_type("ortho")
    ax.view_init(elev=18, azim=-62)
    ax.tick_params(labelsize=7)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_major_locator(MaxNLocator(nbins=5))
    set_equal_scale(ax)


def _wireframe_block(ax, width: float, height: float, y0: float, y1: float) -> None:
    corners = [
        (0, y0, 0), (width, y0, 0), (width, y1, 0), (0, y1, 0),
        (0, y0, height), (width, y0, height), (width, y1, height), (0, y1, height),
    ]
    edges = (
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (0, 4), (1, 5), (2, 6), (3, 7),
    )
    for a, b in edges:
        p, q = corners[a], corners[b]
        ax.plot([p[0], q[0]], [p[1], q[1]], [p[2], q[2]], color="#8a8175", lw=0.8, alpha=0.85)


def _ruled_surface(ax, np, root, tip, y0: float, y1: float, color: str, alpha: float) -> None:
    if len(root) < 2 or len(root) != len(tip):
        return
    xs = np.array([[p[0] for p in root], [p[0] for p in tip]])
    ys = np.array([[y0] * len(root), [y1] * len(tip)])
    zs = np.array([[p[1] for p in root], [p[1] for p in tip]])
    ax.plot_surface(xs, ys, zs, color=color, alpha=alpha, linewidth=0, antialiased=True, shade=False)


def _polyline_at_span(ax, points, span: float, color: str, width: float) -> None:
    if len(points) < 2:
        return
    xs = [p[0] for p in points]
    zs = [p[1] for p in points]
    ax.plot(xs, [span] * len(points), zs, color=color, lw=width)


def _draw_tower_travel(ax, moves, span: float, end: str) -> None:
    for prev, cur in zip(moves, moves[1:]):
        if not cur.rapid:
            continue
        if end == "root":
            ax.plot([prev.x, cur.x], [span, span], [prev.y, cur.y], color="#8d99a6", lw=0.8, ls="--")
        else:
            ax.plot([prev.a, cur.a], [span, span], [prev.z, cur.z], color="#8d99a6", lw=0.8, ls="--")


def set_equal_scale(ax, zoom: float = 1.0) -> None:
    """One millimetre is the same length on chord, span, and height.

    ``zoom`` magnifies that picture without stretching one axis.
    """
    try:
        x0, x1 = ax.get_xlim3d()
        y0, y1 = ax.get_ylim3d()
        z0, z1 = ax.get_zlim3d()
    except Exception:
        return
    ax.set_box_aspect(
        (max(x1 - x0, 1.0), max(y1 - y0, 1.0), max(z1 - z0, 1.0)),
        zoom=max(float(zoom), 0.05),
    )
