"""Airfoil plotting utilities for FoamCutter."""
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import numpy as np


class AirfoilPlotter:
    """Handles all matplotlib plotting logic for airfoil visualizations."""

    def __init__(self, root_figure, root_canvas, tip_figure, tip_canvas, foam_width, foam_height, foam_depth):
        self.root_figure = root_figure
        self.root_canvas = root_canvas
        self.tip_figure = tip_figure
        self.tip_canvas = tip_canvas
        self.foam_width = foam_width
        self.foam_height = foam_height
        self.foam_depth = foam_depth

    def update_foam_dims(self, width, height, depth):
        self.foam_width = width
        self.foam_height = height
        self.foam_depth = depth

    def update_2d_airfoil_plots(self, points, full_root_xlim=None, full_root_ylim=None, full_tip_xlim=None, full_tip_ylim=None):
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
            rect_root = plt.Rectangle((0, 0), self.foam_width, self.foam_height, fill=False, color='black', linewidth=1, alpha=0.5)
            ax_root.add_patch(rect_root)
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
            rect_tip = plt.Rectangle((0, 0), self.foam_width, self.foam_height, fill=False, color='black', linewidth=1, alpha=0.5)
            ax_tip.add_patch(rect_tip)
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
                ax_tip.legend(loc='upper left', bbox_to_anchor=(1, 1))
        self.tip_canvas.draw()

    def plot_3d_wing_surface(self, root_points, tip_points, root_chord, tip_chord, length, profile_name):
        """Plot 3D wing surface visualization."""
        fig = plt.figure(figsize=(10, 8))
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
        all_y = [-self.foam_depth/2, self.foam_depth/2]
        all_z = [0, self.foam_height]
        max_range = max(max(all_x) - min(all_x), self.foam_depth, self.foam_height, max(z_root) - min(z_root))
        mid_x = (max(all_x) + min(all_x)) / 2
        mid_y = 0
        mid_z = self.foam_height / 2
        ax.set_xlim(mid_x - max_range/2, mid_x + max_range/2)
        ax.set_ylim(mid_y - max_range/2, mid_y + max_range/2)
        ax.set_zlim(mid_z - max_range/2, mid_z + max_range/2)
        ax.view_init(elev=20, azim=45)
        plt.show()

    def plot_3d_gcode_paths(self, points, length):
        """Plot 3D G-code cutting paths."""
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
        fig = plt.figure(figsize=(10, 8))
        ax = fig.add_subplot(111, projection='3d')
        # Root path at span = -foam_depth/2 (face of block)
        if root_x:
            span_r = [-self.foam_depth / 2] * len(root_x)
            ax.plot(root_x, span_r, root_z, label='Root Cutting Path', color='blue')
        # Tip path at span = -foam_depth/2 + length (maintain wingspan)
        if tip_x:
            span_t = [-self.foam_depth / 2 + length] * len(tip_x)
            ax.plot(tip_x, span_t, tip_z, label='Tip Cutting Path', color='red')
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
        ax.legend()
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
        plt.show()