"""Airfoil plotting utilities for FoamCutter."""
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from mpl_toolkits.mplot3d import Axes3D
from PySide6.QtWidgets import QSizePolicy
import numpy as np


class ExpandingFigureCanvas(FigureCanvasQTAgg):
    """Matplotlib canvas that tracks the Qt layout size."""

    def __init__(self, figure: Figure, plotter=None):
        super().__init__(figure)
        self._figure = figure
        self._plotter = plotter
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(160)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w, h = self.width(), self.height()
        if w > 80 and h > 60:
            dpi = self._figure.get_dpi()
            self._figure.set_size_inches(w / dpi, h / dpi, forward=True)
            if self._plotter is not None:
                self._plotter.refit_visible_axes(self._figure)
            self.draw_idle()


class AirfoilPlotter:
    """Handles all matplotlib plotting logic for airfoil visualizations."""

    def __init__(self, root_figure, root_canvas, tip_figure, tip_canvas, foam_width, foam_height, foam_depth, slider_separation=900.0, root_offset=150.0, parent=None):
        self.root_figure = root_figure
        self.root_canvas = root_canvas
        self.tip_figure = tip_figure
        self.tip_canvas = tip_canvas
        self.foam_width = foam_width
        self.foam_height = foam_height
        self.foam_depth = foam_depth
        self.slider_separation = slider_separation
        self.root_offset = root_offset
        self._parent = parent
        self._preview_dialogs = []

    def update_foam_dims(self, width, height, depth):
        self.foam_width = width
        self.foam_height = height
        self.foam_depth = depth

    def update_machine_dims(self, slider_separation, root_offset):
        self.slider_separation = slider_separation
        self.root_offset = root_offset

    def interpolate_profile(self, root_points, tip_points, fraction):
        """Interpolate between root and tip profiles at given fraction (0=root, 1=tip)."""
        if not root_points or not tip_points or len(root_points) != len(tip_points):
            return None
        interpolated = []
        for (rx, ry), (tx, ty) in zip(root_points, tip_points):
            ix = rx + fraction * (tx - rx)
            iy = ry + fraction * (ty - ry)
            interpolated.append((ix, iy))
        return interpolated

    def _add_foam_block(self, ax, filled: bool = True) -> None:
        """Draw foam block: gray fill with only bottom + left edges (open toward top-right)."""
        w, h = self.foam_width, self.foam_height
        if filled:
            ax.fill([0, w, w, 0], [0, 0, h, h], color="#e8e8e8", alpha=0.55, zorder=1, linewidth=0)
        edge_color = "#555555"
        edge_lw = 2.0
        ax.plot([0, w], [0, 0], color=edge_color, linewidth=edge_lw, solid_capstyle="butt", zorder=2)
        ax.plot([0, 0], [0, h], color=edge_color, linewidth=edge_lw, solid_capstyle="butt", zorder=2)

    def _airfoil_limits(self, all_x, all_y):
        """Axis limits anchored to the foam block (0,0) → (width, height)."""
        data_x_max = max(all_x) if all_x else self.foam_width
        data_y_max = max(all_y) if all_y else self.foam_height
        x_max = max(self.foam_width, data_x_max)
        y_max = max(self.foam_height, data_y_max)
        pad_x = max(10.0, x_max * 0.03)
        pad_y = max(6.0, y_max * 0.12)
        return -pad_x * 0.15, x_max + pad_x, -pad_y * 0.1, y_max + pad_y

    def _create_2d_figure_axes(self, figure):
        """Single main axes; legend is placed in figure coordinates below."""
        figure.clear()
        self._clear_figure_legends(figure)
        ax = figure.add_axes([0.07, 0.20, 0.90, 0.68])
        ax._airfoil_plot = True  # marker for refit on resize
        return ax

    def _clear_figure_legends(self, figure) -> None:
        try:
            for leg in list(figure.legends):
                leg.remove()
        except (AttributeError, TypeError):
            pass

    def _fit_axes_fill_width(self, ax) -> None:
        """Size the axes box to fill figure width while keeping 1 mm = 1 mm."""
        x0, x1 = ax.get_xlim()
        y0, y1 = ax.get_ylim()
        dx, dy = x1 - x0, y1 - y0
        if dx <= 0 or dy <= 0:
            return
        figure = ax.figure
        fw, fh = figure.get_size_inches()
        if fw <= 0 or fh <= 0:
            return
        plot_bottom, plot_top = 0.20, 0.93
        avail_h_frac = plot_top - plot_bottom
        max_w_frac = 0.92
        # Equal data units → box width/height (inches) must satisfy w_in/h_in = dx/dy
        h_frac = max_w_frac * (fw / fh) * (dy / dx)
        w_frac = max_w_frac
        if h_frac > avail_h_frac:
            h_frac = avail_h_frac
            w_frac = h_frac * (fh / fw) * (dx / dy)
        left = (1.0 - w_frac) / 2.0
        bottom = plot_bottom + (avail_h_frac - h_frac) / 2.0
        ax.set_position([left, bottom, w_frac, h_frac])
        ax.set_aspect("equal", adjustable="box")

    def refit_visible_axes(self, figure) -> None:
        """Re-fit axes after the canvas/widget is resized."""
        for ax in figure.axes:
            if getattr(ax, "_airfoil_plot", False):
                self._fit_axes_fill_width(ax)

    def _finalize_2d_axis(self, ax, title: str, ncol: int = 3) -> None:
        """Equal mm scaling; legend in a strip below the plot area."""
        ax.set_title(title, fontsize=13, fontweight="bold", pad=4)
        ax.set_xlabel("Chord (mm)")
        ax.set_ylabel("Thickness (mm)")
        ax.grid(True, linestyle=":", alpha=0.35)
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
            ax.figure.legend(
                handles, labels,
                loc="lower center",
                bbox_to_anchor=(0.5, 0.02),
                ncol=min(ncol, len(labels)),
                fontsize=9,
                frameon=False,
            )

    def _place_legend_below(self, ax, figure, ncol: int = 3) -> None:
        """Backward-compatible wrapper."""
        self._finalize_2d_axis(ax, ax.get_title(), ncol)

    def _purge_preview_dialogs(self):
        """Drop references to dialogs Qt has already destroyed."""
        from shiboken6 import isValid
        self._preview_dialogs = [d for d in self._preview_dialogs if isValid(d)]

    def _show_figure_dialog(self, fig: Figure, title: str):
        """Show a matplotlib figure in an in-app Qt window (avoids macOS Preview PNG popups)."""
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

    def plot_desired_airfoil_profiles(self, desired_root_points=None, desired_tip_points=None,
                                      offset_x=0, offset_y=0, offset_z=0, offset_a=0):
        """Show prominent desired airfoil outlines without G-code toolpaths."""
        if desired_root_points:
            desired_root_points = [(x + offset_x, y + offset_y) for x, y in desired_root_points]
        if desired_tip_points:
            desired_tip_points = [(x + offset_a, y + offset_z) for x, y in desired_tip_points]

        if desired_root_points and desired_tip_points and offset_y != offset_z:
            diff = offset_z - offset_y
            if diff > 0:
                desired_root_points = [(x, y + diff) for x, y in desired_root_points]
            elif diff < 0:
                desired_tip_points = [(x, y - diff) for x, y in desired_tip_points]

        for figure, canvas, title, points, face_label in (
            (self.root_figure, self.root_canvas, "Root Airfoil", desired_root_points, "Foam root face"),
            (self.tip_figure, self.tip_canvas, "Tip Airfoil", desired_tip_points, "Foam tip face"),
        ):
            if not points:
                figure.clear()
                canvas.draw()
                continue
            ax = self._create_2d_figure_axes(figure)
            xs, ys = zip(*points)
            all_x = list(xs) + [0, self.foam_width]
            all_y = list(ys) + [0, self.foam_height]
            x0, x1, y0, y1 = self._airfoil_limits(all_x, all_y)
            ax.set_xlim(x0, x1)
            ax.set_ylim(y0, y1)
            self._add_foam_block(ax)
            ax.plot(xs, ys, color="#1a7f37", linewidth=2.8, label="Target profile", zorder=3)
            ax.fill(xs, ys, color="#4caf50", alpha=0.12, zorder=2)
            self._finalize_2d_axis(ax, title, ncol=1)
            canvas.draw()

    def update_2d_airfoil_plots(self, points, desired_root_points=None, desired_tip_points=None, full_root_xlim=None, full_root_ylim=None, full_tip_xlim=None, full_tip_ylim=None, offset_x=0, offset_y=0, offset_z=0, offset_a=0):
        # Apply offsets to desired profiles
        if desired_root_points:
            desired_root_points = [(x + offset_x, y + offset_y) for x, y in desired_root_points]
        if desired_tip_points:
            desired_tip_points = [(x + offset_a, y + offset_z) for x, y in desired_tip_points]

        # Handle vertical alignment if offsets differ
        if desired_root_points and desired_tip_points and offset_y != offset_z:
            diff = offset_z - offset_y
            if diff > 0:
                desired_root_points = [(x, y + diff) for x, y in desired_root_points]
            elif diff < 0:
                desired_tip_points = [(x, y - diff) for x, y in desired_tip_points]
        """Update the 2D airfoil profile views with given points."""
        if not points:
            # Clear plots if no points
            self.root_figure.clear()
            self.root_canvas.draw()
            self.tip_figure.clear()
            self.tip_canvas.draw()
            return

        # Extract root and tip points with type
        root_points = [(x, y, t) for x, y, z, a, t in points]  # x=root_x, y=root_z, t=type
        tip_points = [(a, z, t) for x, y, z, a, t in points]   # a=tip_x, z=tip_z, t=type

        # Update root plot
        if root_points:
            ax_root = self._create_2d_figure_axes(self.root_figure)
            # Use fixed limits if available (during simulation), else calculate
            all_x = [x for x, y, t in root_points]
            all_y = [y for x, y, t in root_points]
            # Include foam block dimensions
            all_x.extend([0, self.foam_width])
            all_y.extend([0, self.foam_height])
            if full_root_xlim:
                x_min, x_max = full_root_xlim
                y_min, y_max = full_root_ylim
            else:
                x_min, x_max = min(all_x), max(all_x)
                y_min, y_max = min(all_y), max(all_y)
            if full_root_xlim:
                pad_x = (x_max - x_min) * 0.10
                pad_y = (y_max - y_min) * 0.10
                ax_root.set_xlim(x_min - pad_x, x_max + pad_x)
                ax_root.set_ylim(y_min - pad_y, y_max + pad_y)
            else:
                x0, x1, y0, y1 = self._airfoil_limits(all_x, all_y)
                ax_root.set_xlim(x0, x1)
                ax_root.set_ylim(y0, y1)
            self._add_foam_block(ax_root, filled=True)

            # Add desired profile at foam root face (span = root_offset)
            desired_plotted = False
            if desired_root_points and desired_tip_points and len(desired_root_points) == len(desired_tip_points):
                foam_root_profile = self.interpolate_profile(desired_root_points, desired_tip_points, self.root_offset / self.slider_separation)
                if foam_root_profile:
                    fx, fy = zip(*foam_root_profile)
                    ax_root.plot(fx, fy, 'g-', linewidth=2, label='Desired at Foam Root')
                    desired_plotted = True
            # Plot lines between consecutive points based on the type of the move to the second point
            rapid_plotted = False
            cutting_plotted = False
            if len(root_points) > 1:
                for i in range(1, len(root_points)):
                    x1, y1, _ = root_points[i-1]
                    x2, y2, t = root_points[i]
                    if t == 'G0':
                        label = 'Rapid' if not rapid_plotted else None
                        ax_root.plot([x1, x2], [y1, y2], 'b:', linewidth=2, label=label)
                        rapid_plotted = True
                    elif t == 'G1':
                        label = 'Cutting' if not cutting_plotted else None
                        ax_root.plot([x1, x2], [y1, y2], 'r-', linewidth=2, label=label)
                        cutting_plotted = True
            self._finalize_2d_axis(ax_root, "Root Airfoil")
            if offset_y != offset_z:
                ax_root.annotate(f'Offsets differ: offset_y={offset_y}, offset_z={offset_z}', xy=(0.02, 0.98), xycoords='axes fraction', ha='left', va='top', bbox=dict(boxstyle="round,pad=0.3", facecolor="yellow", alpha=0.5))
        else:
            self.root_figure.clear()
        self.root_canvas.draw()

        # Update tip plot
        if tip_points:
            ax_tip = self._create_2d_figure_axes(self.tip_figure)
            # Use fixed limits if available (during simulation), else calculate
            all_x = [x for x, y, t in tip_points]
            all_y = [y for x, y, t in tip_points]
            # Include foam block dimensions
            all_x.extend([0, self.foam_width])
            all_y.extend([0, self.foam_height])
            if full_tip_xlim:
                x_min, x_max = full_tip_xlim
                y_min, y_max = full_tip_ylim
            else:
                x_min, x_max = min(all_x), max(all_x)
                y_min, y_max = min(all_y), max(all_y)
            if full_tip_xlim:
                pad_x = (x_max - x_min) * 0.10
                pad_y = (y_max - y_min) * 0.10
                ax_tip.set_xlim(x_min - pad_x, x_max + pad_x)
                ax_tip.set_ylim(y_min - pad_y, y_max + pad_y)
            else:
                x0, x1, y0, y1 = self._airfoil_limits(all_x, all_y)
                ax_tip.set_xlim(x0, x1)
                ax_tip.set_ylim(y0, y1)
            self._add_foam_block(ax_tip, filled=True)

            # Add desired profile at foam tip face (span = root_offset + foam_depth)
            desired_plotted = False
            if desired_root_points and desired_tip_points and len(desired_root_points) == len(desired_tip_points):
                foam_tip_profile = self.interpolate_profile(desired_root_points, desired_tip_points, (self.root_offset + self.foam_depth) / self.slider_separation)
                if foam_tip_profile:
                    fx, fy = zip(*foam_tip_profile)
                    ax_tip.plot(fx, fy, 'orange', linewidth=2, label='Desired at Foam Tip')
                    desired_plotted = True
            # Plot lines between consecutive points based on the type of the move to the second point
            rapid_plotted = False
            cutting_plotted = False
            if len(tip_points) > 1:
                for i in range(1, len(tip_points)):
                    x1, y1, _ = tip_points[i-1]
                    x2, y2, t = tip_points[i]
                    if t == 'G0':
                        label = 'Rapid' if not rapid_plotted else None
                        ax_tip.plot([x1, x2], [y1, y2], 'b:', linewidth=2, label=label)
                        rapid_plotted = True
                    elif t == 'G1':
                        label = 'Cutting' if not cutting_plotted else None
                        ax_tip.plot([x1, x2], [y1, y2], 'r-', linewidth=2, label=label)
                        cutting_plotted = True
            self._finalize_2d_axis(ax_tip, "Tip Airfoil")
            if offset_y != offset_z:
                ax_tip.annotate(f'Offsets differ: offset_y={offset_y}, offset_z={offset_z}', xy=(0.02, 0.98), xycoords='axes fraction', ha='left', va='top', bbox=dict(boxstyle="round,pad=0.3", facecolor="yellow", alpha=0.5))
        else:
            self.tip_figure.clear()
        self.tip_canvas.draw()

    def plot_3d_wing_surface(self, root_points, tip_points, root_chord, tip_chord, length, profile_name):
        """Plot 3D wing surface visualization in an in-app window."""
        if not root_points or not tip_points:
            raise ValueError("Root and tip points are required for 3D visualization")
        fig = Figure(figsize=(10, 8))
        ax = fig.add_subplot(111, projection='3d')
        # Root airfoil at y = -length/2
        y_root = -length / 2
        x_root, z_root = zip(*root_points)
        # Tip airfoil at y = length/2, shifted so TE aligns with root TE
        y_tip = length / 2
        shift_x = root_chord - tip_chord
        x_tip, z_tip = zip(*tip_points)
        x_tip_shifted = [x + shift_x for x in x_tip]
        # Create surface mesh
        n = len(x_root)
        X = np.array([x_root, x_tip_shifted])
        Y = np.array([[y_root] * n, [y_tip] * n])
        Z = np.array([z_root, z_tip])
        ax.plot_surface(X, Y, Z, color='blue', alpha=0.7)
        # Plot foam block wireframe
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
        # Set equal aspect including block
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

    def plot_3d_gcode_paths(self, points, length, desired_root_points=None, desired_tip_points=None, offset_x=0, offset_y=0, offset_z=0, offset_a=0):
        # Apply offsets to desired profiles
        if desired_root_points:
            desired_root_points = [(x + offset_x, y + offset_y) for x, y in desired_root_points]
        if desired_tip_points:
            desired_tip_points = [(x + offset_a, y + offset_z) for x, y in desired_tip_points]
        """Plot 3D G-code cutting paths in an in-app window."""
        # Extract root and tip coordinates
        root_x = []
        root_z = []
        tip_x = []
        tip_z = []
        for x, y, z, a, t in points:
            root_x.append(x)  # root chord
            root_z.append(y)  # root thickness
            tip_x.append(a)   # tip chord
            tip_z.append(z)   # tip thickness
        # 3D plot of cutting paths
        fig = Figure(figsize=(10, 8))
        ax = fig.add_subplot(111, projection='3d')
        # Root slider path at span = 0
        if root_x:
            span_r = [0] * len(root_x)
            ax.plot(root_x, span_r, root_z, label='Root Slider Path', color='blue', linestyle='--')
        # Tip slider path at span = slider_separation
        if tip_x:
            span_t = [self.slider_separation] * len(tip_x)
            ax.plot(tip_x, span_t, tip_z, label='Tip Slider Path', color='red', linestyle='--')
        # Foam block from span = root_offset to root_offset + foam_depth
        foam_vertices = np.array([
            [0, self.root_offset, 0],
            [self.foam_width, self.root_offset, 0],
            [self.foam_width, self.root_offset + self.foam_depth, 0],
            [0, self.root_offset + self.foam_depth, 0],
            [0, self.root_offset, self.foam_height],
            [self.foam_width, self.root_offset, self.foam_height],
            [self.foam_width, self.root_offset + self.foam_depth, self.foam_height],
            [0, self.root_offset + self.foam_depth, self.foam_height]
        ])
        foam_edges = [
            [0,1], [1,2], [2,3], [3,0],
            [4,5], [5,6], [6,7], [7,4],
            [0,4], [1,5], [2,6], [3,7]
        ]
        for edge in foam_edges:
            ax.plot3D(foam_vertices[edge, 0], foam_vertices[edge, 1], foam_vertices[edge, 2], color='black', linewidth=1, alpha=0.5)
        # Desired profiles at foam faces
        if desired_root_points:
            fx, fy = zip(*desired_root_points)
            span_foam_root = [self.root_offset] * len(fx)
            ax.plot(fx, span_foam_root, fy, label='Desired at Foam Root', color='green', linestyle=':')
        if desired_tip_points:
            fx, fy = zip(*desired_tip_points)
            span_foam_tip = [self.root_offset + self.foam_depth] * len(fx)
            ax.plot(fx, span_foam_tip, fy, label='Desired at Foam Tip', color='orange', linestyle=':')
        # Plot foam block wireframe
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

        ax.set_xlabel('Chord (X mm)')
        ax.set_ylabel('Span (Y mm)')
        ax.set_zlabel('Thickness (Z mm)')
        ax.set_title('3D G-code Paths with Foam Block and Desired Profiles')
        if root_x or tip_x:
            ax.legend(loc='upper left', bbox_to_anchor=(1, 1))
        # Set equal aspect including block
        all_x = root_x + tip_x + [0, self.foam_width]
        all_span = [0] * len(root_x) + [length] * len(tip_x) + [-self.foam_depth/2, self.foam_depth/2]
        all_thickness = root_z + tip_z + [0, self.foam_height]
        if all_x and all_thickness:
            max_range = max(max(all_x) - min(all_x), max(all_span) - min(all_span), max(all_thickness) - min(all_thickness))
            mid_x = (max(all_x) + min(all_x)) / 2
            mid_y = (max(all_span) + min(all_span)) / 2
            mid_z = (max(all_thickness) + min(all_thickness)) / 2
            ax.set_xlim(mid_x - max_range/2, mid_x + max_range/2)
            ax.set_ylim(mid_y - max_range/2, mid_y + max_range/2)
            ax.set_zlim(mid_z - max_range/2, mid_z + max_range/2)
        ax.view_init(elev=20, azim=45)
        self._show_figure_dialog(fig, '3D G-code Paths')