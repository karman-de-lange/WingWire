"""Airfoil plots for the older WingWire window."""
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from mpl_toolkits.mplot3d import Axes3D
from PySide6.QtWidgets import QSizePolicy
import numpy as np
from . import config
from . import gcodegen


class ExpandingFigureCanvas(FigureCanvasQTAgg):
    """Matplotlib canvas that expands to fill the Qt layout (incl. HiDPI/Retina)."""

    def __init__(self, figure: Figure, plotter=None):
        super().__init__(figure)
        self._figure = figure
        self._plotter = plotter
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumSize(0, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._plotter is not None and self.width() > 20 and self.height() > 20:
            self._plotter.refit_visible_axes(self._figure)


class AirfoilPlotter:
    """Handles matplotlib plotting for airfoil profile visualizations."""

    _AXES_RECT = [0.03, 0.08, 0.94, 0.84]

    def __init__(self, root_figure, root_canvas, tip_figure, tip_canvas, foam_width, foam_height, foam_depth, parent=None):
        self.root_figure = root_figure
        self.root_canvas = root_canvas
        self.tip_figure = tip_figure
        self.tip_canvas = tip_canvas
        self.foam_width = foam_width
        self.foam_height = foam_height
        self.foam_depth = foam_depth
        self.slider_separation = config.DEFAULT_SLIDER_SEPARATION
        self.root_offset = config.DEFAULT_ROOT_OFFSET
        self._parent = parent
        self._preview_dialogs = []

    def update_foam_dims(self, width, height, depth):
        self.foam_width = width
        self.foam_height = height
        self.foam_depth = depth

    def update_machine_dims(self, slider_separation, root_offset):
        self.slider_separation = slider_separation
        self.root_offset = root_offset

    def _add_foam_block(self, ax, filled: bool = True) -> None:
        """Draw foam block, mid-plane parting line, and rapid-clearance band above."""
        w, h = self.foam_width, self.foam_height
        safe = h + config.RAPID_CLEARANCE
        ax.fill([0, w, w, 0], [h, h, safe, safe], color="#d4e4f7", alpha=0.65, zorder=0, linewidth=0)
        if filled:
            ax.fill([0, w, w, 0], [0, 0, h, h], color="#d0d0d0", alpha=0.72, zorder=1, linewidth=0)
        edge_color = "#555555"
        edge_lw = 2.0
        ax.plot([0, w], [0, 0], color=edge_color, linewidth=edge_lw, solid_capstyle="butt", zorder=3)
        ax.plot([0, 0], [0, h], color=edge_color, linewidth=edge_lw, solid_capstyle="butt", zorder=3)
        ax.plot([0, w], [h, h], color=edge_color, linewidth=edge_lw, solid_capstyle="butt", zorder=3)
        ax.plot([w, w], [0, h], color=edge_color, linewidth=edge_lw, solid_capstyle="butt", zorder=3)
        parting = h / 2.0
        ax.plot([0, w], [parting, parting], color="#505050", linewidth=1.2,
                linestyle=(0, (5, 4)), zorder=2)

    def _draw_target_profile(self, ax, points, label: str = "Foam face (workpiece)") -> None:
        """Draw the nominal finished profile at the foam face."""
        if not points:
            return
        xs, ys = zip(*points)
        if points[0] == points[-1]:
            ax.fill(xs, ys, color="#a5d6a7", alpha=0.30, zorder=2, linewidth=0)
        ax.plot(xs, ys, color="#1b5e20", linewidth=2.8, label=label, zorder=3, solid_capstyle="round")

    def _draw_carriage_toolpath(self, ax, points, label: str = "Carriage toolpath") -> None:
        """Draw slider-compensated carriage path (bigger at root, smaller at tip)."""
        if not points:
            return
        xs, ys = zip(*points)
        ax.plot(xs, ys, color="#c62828", linewidth=2.2, label=label, zorder=4, solid_capstyle="round")

    def _is_profile_cut_move(self, x1: float, y1: float, x2: float, y2: float, safe: float) -> bool:
        """True for coordinated surface cuts; excludes plunges, retracts, and travel above the block."""
        if min(y1, y2) >= safe - 0.01:
            return False
        if abs(x2 - x1) < 1.0 and abs(y2 - y1) > 2.0:
            return False
        return True

    def _plot_toolpath_segments(self, ax, points) -> None:
        """Draw G-code segments: red/purple cuts, blue rapids, orange positioning above foam."""
        h = self.foam_height
        safe = h + config.RAPID_CLEARANCE
        if len(points) < 2:
            return

        rapid_labeled = position_labeled = False
        cut_colors = ("#c62828", "#6a1b9a")
        cut_labels = ("Cut pass", "Cut pass 2")
        cut_idx = 0
        cut_labeled = {0: False, 1: False}

        i = 1
        while i < len(points):
            x1, y1, t1 = points[i - 1]
            x2, y2, t2 = points[i]
            if t2 == "G0":
                if min(y1, y2) >= safe - 0.01:
                    label = "Rapid" if not rapid_labeled else None
                    ax.plot([x1, x2], [y1, y2], color="#1565c0", linestyle=":",
                            linewidth=2.0, label=label, zorder=5)
                    rapid_labeled = True
                i += 1
                continue

            if t2 == "G1" and self._is_profile_cut_move(x1, y1, x2, y2, safe):
                color = cut_colors[cut_idx % len(cut_colors)]
                slot = cut_idx % len(cut_colors)
                label = cut_labels[slot] if not cut_labeled[slot] else None
                if label:
                    cut_labeled[slot] = True
                ax.plot([x1, x2], [y1, y2], color=color, linewidth=2.2, label=label, zorder=6)
                j = i + 1
                while j < len(points):
                    px, py, pt = points[j - 1]
                    cx, cy, ct = points[j]
                    if ct != "G1" or not self._is_profile_cut_move(px, py, cx, cy, safe):
                        break
                    ax.plot([px, cx], [py, cy], color=color, linewidth=2.2, zorder=6)
                    j += 1
                cut_idx += 1
                i = j
                continue

            if t2 == "G1" and min(y1, y2) >= safe - 0.01:
                label = "Position (feed)" if not position_labeled else None
                ax.plot([x1, x2], [y1, y2], color="#e65100", linestyle="--",
                        linewidth=1.6, label=label, zorder=4)
                position_labeled = True
            i += 1

    def _simulation_axis_limits(self, path_points, full_xlim, full_ylim):
        """Fixed simulation limits with padding, or auto limits from path + foam block."""
        all_x = [x for x, _y, _t in path_points]
        all_y = [y for _x, y, _t in path_points]
        all_x.extend([0, self.foam_width])
        all_y.extend([0, self.foam_height])
        if full_xlim and full_ylim:
            x_min, x_max = full_xlim
            y_min, y_max = full_ylim
            pad_x = max((x_max - x_min) * 0.10, 8.0)
            pad_y = max((y_max - y_min) * 0.10, 4.0)
            return x_min - pad_x, x_max + pad_x, y_min - pad_y, y_max + pad_y
        return self._foam_view_limits(
            [(x, y) for x, y, _t in path_points] if path_points else None,
        )

    def plot_cut_simulation(
        self,
        move_points=None,
        workpiece_root_points=None,
        workpiece_tip_points=None,
        wing_type: str = "Right",
        full_root_xlim=None,
        full_root_ylim=None,
        full_tip_xlim=None,
        full_tip_ylim=None,
    ):
        """Animate parsed G-code on root/tip foam-face panels over the workpiece."""
        if not move_points:
            for figure, canvas in (
                (self.root_figure, self.root_canvas),
                (self.tip_figure, self.tip_canvas),
            ):
                figure.clear()
                canvas.draw()
            return

        root_path, tip_path = gcodegen.foam_face_paths_from_move_points(
            move_points, wing_type=wing_type,
        )
        panels = (
            (self.root_figure, self.root_canvas, "Root face", root_path,
             workpiece_root_points, full_root_xlim, full_root_ylim),
            (self.tip_figure, self.tip_canvas, "Tip face", tip_path,
             workpiece_tip_points, full_tip_xlim, full_tip_ylim),
        )
        for figure, canvas, face, path, workpiece, xlim, ylim in panels:
            ax = self._create_2d_figure_axes(figure)
            x0, x1, y0, y1 = self._simulation_axis_limits(path, xlim, ylim)
            ax.set_xlim(x0, x1)
            ax.set_ylim(y0, y1)
            self._store_data_limits(ax, x0, x1, y0, y1)
            self._add_foam_block(ax)
            self._draw_target_profile(ax, workpiece)
            if len(path) > 1:
                self._plot_toolpath_segments(ax, path)
            self._finalize_2d_axis(ax, f"{face} — {wing_type} wing (cutting)", ncol=4)
            canvas.draw()

    def _foam_view_limits(self, *point_lists):
        """Axis limits for the foam block and all overlaid paths."""
        w, h = self.foam_width, self.foam_height
        x0, x1 = -10.0, w + 10.0
        y0, y1 = -8.0, h + 12.0
        for points in point_lists:
            if not points:
                continue
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            if xs:
                x0 = min(x0, min(xs) - 8.0)
                x1 = max(x1, max(xs) + 8.0)
            if ys:
                y0 = min(y0, min(ys) - 4.0)
                y1 = max(y1, max(ys) + 8.0)
        return x0, x1, y0, y1

    def _create_2d_figure_axes(self, figure):
        figure.clear()
        self._clear_figure_legends(figure)
        figure.patch.set_facecolor("#f4f4f4")
        ax = figure.add_axes(self._AXES_RECT)
        ax.set_facecolor("#f0f0f0")
        ax._airfoil_plot = True
        return ax

    def _store_data_limits(self, ax, x0: float, x1: float, y0: float, y1: float) -> None:
        ax._data_limits = (x0, x1, y0, y1)

    def _clear_figure_legends(self, figure) -> None:
        try:
            for leg in list(figure.legends):
                leg.remove()
        except (AttributeError, TypeError):
            pass

    def _fit_axes_fill_width(self, ax) -> None:
        ax.set_position(self._AXES_RECT)

        limits = getattr(ax, "_data_limits", None)
        if limits is None:
            x0, x1 = ax.get_xlim()
            y0, y1 = ax.get_ylim()
            limits = (x0, x1, y0, y1)
            ax._data_limits = limits

        x0, x1, y0, y1 = limits
        dx = x1 - x0
        dy = y1 - y0
        if dx <= 0 or dy <= 0:
            ax.set_aspect("equal", adjustable="box")
            return

        figure = ax.figure
        fw, fh = figure.get_size_inches()
        if fw <= 0 or fh <= 0:
            ax.set_aspect("equal", adjustable="box")
            return

        left, bottom, width, height = self._AXES_RECT
        box_w = width * fw
        box_h = height * fh
        if box_w <= 0 or box_h <= 0:
            ax.set_aspect("equal", adjustable="box")
            return

        box_aspect = box_w / box_h
        data_aspect = dx / dy
        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2

        if data_aspect < box_aspect:
            new_dx = dy * box_aspect
            ax.set_xlim(cx - new_dx / 2, cx + new_dx / 2)
            ax.set_ylim(y0, y1)
        else:
            new_dy = dx / box_aspect
            ax.set_xlim(x0, x1)
            ax.set_ylim(cy - new_dy / 2, cy + new_dy / 2)

        ax.set_aspect("equal", adjustable="box")

    def refit_visible_axes(self, figure) -> None:
        for ax in figure.axes:
            if getattr(ax, "_airfoil_plot", False):
                self._fit_axes_fill_width(ax)

    def _finalize_2d_axis(self, ax, title: str, ncol: int = 3) -> None:
        ax.set_title(title, fontsize=12, fontweight="bold", pad=4, color="#212121")
        ax.set_xlabel("Chord (mm)", fontsize=10, color="#212121")
        ax.set_ylabel("Thickness (mm)", fontsize=10, color="#212121")
        ax.tick_params(labelsize=9, colors="#212121")
        ax.grid(True, which="major", linestyle=":", alpha=0.35, linewidth=0.7)
        try:
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        except (TypeError, KeyError, AttributeError):
            pass

        try:
            handles, labels = ax.get_legend_handles_labels()
        except (TypeError, AttributeError):
            handles, labels = [], []
        existing = ax.get_legend()
        if existing is not None:
            existing.remove()
        self._clear_figure_legends(ax.figure)

        self._fit_axes_fill_width(ax)

        if labels:
            ax.legend(
                handles, labels,
                loc="upper right",
                fontsize=8,
                framealpha=0.95,
                edgecolor="#888888",
                labelcolor="#212121",
            )

    def _purge_preview_dialogs(self):
        from shiboken6 import isValid
        self._preview_dialogs = [d for d in self._preview_dialogs if isValid(d)]

    def _show_figure_dialog(self, fig: Figure, title: str):
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
        from PySide6.QtWidgets import QDialog, QVBoxLayout
        from PySide6.QtCore import Qt

        self._purge_preview_dialogs()

        dialog = QDialog(self._parent)
        dialog.setWindowTitle(title)
        dialog.resize(960, 720)
        layout = QVBoxLayout(dialog)
        canvas = FigureCanvasQTAgg(fig)
        toolbar = NavigationToolbar2QT(canvas, dialog)
        layout.addWidget(toolbar)
        layout.addWidget(canvas)
        dialog.setAttribute(Qt.WA_DeleteOnClose)

        def _drop_dialog_ref(_obj=None):
            try:
                self._preview_dialogs.remove(dialog)
            except ValueError:
                pass

        dialog.destroyed.connect(_drop_dialog_ref)
        self._preview_dialogs.append(dialog)
        dialog.show()
        return dialog

    def plot_foam_face_profiles(
        self,
        workpiece_root_points=None,
        workpiece_tip_points=None,
        toolpath_root_points=None,
        toolpath_tip_points=None,
        wing_type: str = "Right",
    ):
        """Green = finished profile on foam face. Red = compensated carriage toolpath."""
        panels = (
            (self.root_figure, self.root_canvas, "Root face", workpiece_root_points, toolpath_root_points),
            (self.tip_figure, self.tip_canvas, "Tip face", workpiece_tip_points, toolpath_tip_points),
        )
        for figure, canvas, face, workpiece, toolpath in panels:
            title = f"{face} — {wing_type} wing"
            if not workpiece and not toolpath:
                figure.clear()
                canvas.draw()
                continue
            ax = self._create_2d_figure_axes(figure)
            x0, x1, y0, y1 = self._foam_view_limits(workpiece, toolpath)
            ax.set_xlim(x0, x1)
            ax.set_ylim(y0, y1)
            self._store_data_limits(ax, x0, x1, y0, y1)
            self._add_foam_block(ax)
            self._draw_target_profile(ax, workpiece)
            self._draw_carriage_toolpath(ax, toolpath)
            self._finalize_2d_axis(ax, title, ncol=2)
            canvas.draw()

    def plot_desired_airfoil_profiles(self, desired_root_points=None, desired_tip_points=None, wing_type: str = "Right"):
        """Backward-compatible wrapper — workpiece only."""
        self.plot_foam_face_profiles(
            workpiece_root_points=desired_root_points,
            workpiece_tip_points=desired_tip_points,
            wing_type=wing_type,
        )

    def plot_3d_wing_surface(self, root_points, tip_points, root_chord, tip_chord, length, profile_name):
        """Plot 3D wing surface visualization in an in-app window."""
        if not root_points or not tip_points:
            raise ValueError("Root and tip points are required for 3D visualization")
        fig = Figure(figsize=(10, 8))
        ax = fig.add_subplot(111, projection='3d')
        y_root = -length / 2
        x_root, z_root = zip(*root_points)
        y_tip = length / 2
        x_tip, z_tip = zip(*tip_points)
        # Align on trailing edge (TE at x=0 for both profiles after _normalize_and_flip).
        # This gives a straight trailing edge; the root LE protrudes on the high-x side.
        # (Previously shifted tip by root_chord - tip_chord which aligned leading edges instead.)
        x_tip_shifted = list(x_tip)
        n = len(x_root)
        X = np.array([x_root, x_tip_shifted])
        Y = np.array([[y_root] * n, [y_tip] * n])
        Z = np.array([z_root, z_tip])
        ax.plot_surface(X, Y, Z, color='blue', alpha=0.7)
        vertices = np.array([
            [0, -self.foam_depth/2, 0],
            [self.foam_width, -self.foam_depth/2, 0],
            [self.foam_width, self.foam_depth/2, 0],
            [0, self.foam_depth/2, 0],
            [0, -self.foam_depth/2, self.foam_height],
            [self.foam_width, -self.foam_depth/2, self.foam_height],
            [self.foam_width, self.foam_depth/2, self.foam_height],
            [0, self.foam_depth/2, self.foam_height]
        ])
        edges = [
            [0,1], [1,2], [2,3], [3,0],
            [4,5], [5,6], [6,7], [7,4],
            [0,4], [1,5], [2,6], [3,7]
        ]
        for edge in edges:
            ax.plot3D(vertices[edge, 0], vertices[edge, 1], vertices[edge, 2], color='black', linewidth=1, alpha=0.5)

        ax.set_xlabel('Chord (mm)')
        ax.set_ylabel('Span (mm)')
        ax.set_zlabel('Thickness (mm)')
        ax.set_title(f'{profile_name} Wing Surface with Foam Block')
        all_x = list(x_root) + x_tip_shifted + [0, self.foam_width]
        max_range = max(max(all_x) - min(all_x), self.foam_depth, self.foam_height, max(z_root) - min(z_root))
        mid_x = (max(all_x) + min(all_x)) / 2
        mid_y = 0
        mid_z = self.foam_height / 2
        ax.set_xlim(mid_x - max_range/2, mid_x + max_range/2)
        ax.set_ylim(mid_y - max_range/2, mid_y + max_range/2)
        ax.set_zlim(mid_z - max_range/2, mid_z + max_range/2)
        ax.view_init(elev=20, azim=45)
        self._show_figure_dialog(fig, f'{profile_name} — 3D Wing')