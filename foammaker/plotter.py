"""Airfoil plotting utilities for FoamCutter."""
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from mpl_toolkits.mplot3d import Axes3D
import numpy as np


class AirfoilPlotter:
    """Handles all matplotlib plotting logic for airfoil visualizations."""

    def __init__(self, root_figure, root_canvas, tip_figure, tip_canvas, foam_width, foam_height, foam_depth, slider_separation=900.0, root_offset=150.0):
        self.root_figure = root_figure
        self.root_canvas = root_canvas
        self.tip_figure = tip_figure
        self.tip_canvas = tip_canvas
        self.foam_width = foam_width
        self.foam_height = foam_height
        self.foam_depth = foam_depth
        self.slider_separation = slider_separation
        self.root_offset = root_offset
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

    def _show_figure_dialog(self, fig: Figure, title: str):
        """Show a matplotlib figure in an in-app Qt window (avoids macOS Preview PNG popups)."""
        from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
        from PySide6.QtWidgets import QDialog, QVBoxLayout
        from PySide6.QtCore import Qt

        dialog = QDialog()
        dialog.setWindowTitle(title)
        dialog.resize(960, 720)
        layout = QVBoxLayout(dialog)
        canvas = FigureCanvasQTAgg(fig)
        toolbar = NavigationToolbar2QT(canvas, dialog)
        layout.addWidget(toolbar)
        layout.addWidget(canvas)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.show()
        self._preview_dialogs = [d for d in self._preview_dialogs if d.isVisible()]
        self._preview_dialogs.append(dialog)
        return dialog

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
        self.root_figure.clear()
        if root_points:
            ax_root = self.root_figure.add_subplot(111)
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
            x_range = x_max - x_min
            y_range = y_max - y_min
            padding_x = x_range * 0.10
            padding_y = y_range * 0.10
            ax_root.set_xlim(x_min - padding_x, x_max + padding_x)
            ax_root.set_ylim(y_min - padding_y, y_max + padding_y)
            # Add foam block rectangle
            rect_root = Rectangle((0, 0), self.foam_width, self.foam_height, fill=False, color='black', linewidth=1, alpha=0.5)
            ax_root.add_patch(rect_root)

            # Add desired profile at foam root face (span = root_offset)
            if desired_root_points and desired_tip_points and len(desired_root_points) == len(desired_tip_points):
                foam_root_profile = self.interpolate_profile(desired_root_points, desired_tip_points, self.root_offset / self.slider_separation)
                if foam_root_profile:
                    fx, fy = zip(*foam_root_profile)
                    ax_root.plot(fx, fy, 'g-', linewidth=2, label='Desired at Foam Root')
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
            ax_root.set_title('Root Airfoil')
            ax_root.set_xlabel('Chord (mm)')
            ax_root.set_ylabel('Thickness (mm)')
            ax_root.set_aspect('equal', adjustable='box')
            if rapid_plotted or cutting_plotted:
                ax_root.legend(loc='upper left', bbox_to_anchor=(1, 1))
            if offset_y != offset_z:
                ax_root.annotate(f'Offsets differ: offset_y={offset_y}, offset_z={offset_z}', xy=(0.02, 0.98), xycoords='axes fraction', ha='left', va='top', bbox=dict(boxstyle="round,pad=0.3", facecolor="yellow", alpha=0.5))
        self.root_canvas.draw()

        # Update tip plot
        self.tip_figure.clear()
        if tip_points:
            ax_tip = self.tip_figure.add_subplot(111)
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
            x_range = x_max - x_min
            y_range = y_max - y_min
            padding_x = x_range * 0.10
            padding_y = y_range * 0.10
            ax_tip.set_xlim(x_min - padding_x, x_max + padding_x)
            ax_tip.set_ylim(y_min - padding_y, y_max + padding_y)
            # Add foam block rectangle
            rect_tip = Rectangle((0, 0), self.foam_width, self.foam_height, fill=False, color='black', linewidth=1, alpha=0.5)
            ax_tip.add_patch(rect_tip)

            # Add desired profile at foam tip face (span = root_offset + foam_depth)
            if desired_root_points and desired_tip_points and len(desired_root_points) == len(desired_tip_points):
                foam_tip_profile = self.interpolate_profile(desired_root_points, desired_tip_points, (self.root_offset + self.foam_depth) / self.slider_separation)
                if foam_tip_profile:
                    fx, fy = zip(*foam_tip_profile)
                    ax_tip.plot(fx, fy, 'orange', linewidth=2, label='Desired at Foam Tip')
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
            ax_tip.set_title('Tip Airfoil')
            ax_tip.set_xlabel('Chord (mm)')
            ax_tip.set_ylabel('Thickness (mm)')
            ax_tip.set_aspect('equal', adjustable='box')
            if rapid_plotted or cutting_plotted:
                ax_tip.legend(loc='center left', bbox_to_anchor=(1, 0.5))
            if offset_y != offset_z:
                ax_tip.annotate(f'Offsets differ: offset_y={offset_y}, offset_z={offset_z}', xy=(0.02, 0.98), xycoords='axes fraction', ha='left', va='top', bbox=dict(boxstyle="round,pad=0.3", facecolor="yellow", alpha=0.5))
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