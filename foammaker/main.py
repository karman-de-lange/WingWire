"""Minimal PySide6 GUI for FoamCutter."""
import sys
import math
import time
from pathlib import Path
from PySide6 import QtWidgets, QtCore, QtGui
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                                QHBoxLayout, QPushButton, QLabel, QLineEdit, QTextEdit, QFileDialog, QSplitter, QGroupBox, QFormLayout, QStyle, QTabWidget)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import numpy as np
from . import gcodegen


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Foam Cutter - Professional CNC Wing Generator")
        self.setMinimumSize(1200, 800)
        central = QWidget()
        self.setCentralWidget(central)
        v = QVBoxLayout(central)

        # selected dat file
        self.dat_label = QLabel("Using Clark-Y (default)")
        self.status_label = QLabel("Ready")
        self.calc_view = QLabel()

        # Dynamic airfoil parameters will be added to actions layout

        # Action Buttons (back at top)
        actions_group = QGroupBox("Actions")
        self.actions_layout = QVBoxLayout(actions_group)
        self.actions_layout.setSpacing(5)
        # Airfoil type selection
        airfoil_row = QHBoxLayout()
        airfoil_row.setSpacing(5)
        airfoil_row.addWidget(QLabel("Airfoil Type:"))
        from PySide6.QtWidgets import QComboBox
        self.airfoil_type = QComboBox()
        self.airfoil_type.addItems(["Clark-Y (default)", "NACA", "File-based"])
        self.airfoil_type.currentTextChanged.connect(self.on_airfoil_type_changed)
        airfoil_row.addWidget(self.airfoil_type)
        self.actions_layout.addLayout(airfoil_row)
        # Dynamic inputs layout
        self.dynamic_layout = QHBoxLayout()
        self.dynamic_layout.setSpacing(5)
        self.actions_layout.addLayout(self.dynamic_layout)
        # Select dat button row
        select_row = QHBoxLayout()
        select_row.setSpacing(5)
        self.btn_select_dat = QPushButton("Select Airfoil .dat")
        self.btn_select_dat.setIcon(self.style().standardIcon(QStyle.SP_FileIcon))
        self.btn_select_dat.clicked.connect(self.on_select_dat)
        select_row.addWidget(self.btn_select_dat)
        self.actions_layout.addLayout(select_row)
        # Visualize buttons row
        visualize_row = QHBoxLayout()
        visualize_row.setSpacing(5)
        self.btn_visualize = QPushButton("3D Visualize")
        self.btn_visualize.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))
        self.btn_visualize.clicked.connect(self.on_visualize)
        visualize_row.addWidget(self.btn_visualize)
        self.btn_visualize_gcode = QPushButton("Visualize G-code")
        self.btn_visualize_gcode.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))
        self.btn_visualize_gcode.clicked.connect(self.on_visualize_gcode)
        visualize_row.addWidget(self.btn_visualize_gcode)
        self.actions_layout.addLayout(visualize_row)
        # Action buttons row
        action_row = QHBoxLayout()
        action_row.setSpacing(5)
        self.btn_save = QPushButton("Save NC")
        self.btn_save.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        self.btn_save.clicked.connect(self.on_save)
        action_row.addWidget(self.btn_save)
        self.btn_simulate = QPushButton("Simulate Cutting")
        self.btn_simulate.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.btn_simulate.setStyleSheet("QPushButton { background-color: green; color: white; } QPushButton:pressed { background-color: darkgreen; }")
        self.btn_simulate.clicked.connect(self.on_simulate)
        action_row.addWidget(self.btn_simulate)
        self.actions_layout.addLayout(action_row)
        # Status labels
        self.actions_layout.addWidget(self.dat_label)
        self.actions_layout.addWidget(self.status_label)
        self.actions_layout.addWidget(self.calc_view)
        # v.addWidget(actions_group)  # Removed to place next to tabs

        # Create Tab Widget for Parameters
        tab_widget = QTabWidget()

        # Cutting Parameters Tab
        cutting_tab = QWidget()
        cutting_layout = QVBoxLayout(cutting_tab)
        cutting_group = QGroupBox("Cutting Parameters")
        cutting_hbox = QHBoxLayout(cutting_group)
        # Left column
        left_form = QFormLayout()
        self.feed_input = QLineEdit("200")
        left_form.addRow("Feedrate (mm/min):", self.feed_input)
        self.depth_input = QLineEdit("5")
        left_form.addRow("Cut Depth (mm):", self.depth_input)
        cutting_hbox.addLayout(left_form)
        # Right column
        right_form = QFormLayout()
        self.clear_input = QLineEdit("5")
        right_form.addRow("Clearance (mm):", self.clear_input)
        self.wire_l_input = QLineEdit("15")
        right_form.addRow("Wire Length (mm):", self.wire_l_input)
        cutting_hbox.addLayout(right_form)
        cutting_layout.addWidget(cutting_group)
        tab_widget.addTab(cutting_tab, "Cutting Parameters")

        # Wing Dimensions Tab
        dimensions_tab = QWidget()
        dimensions_layout = QVBoxLayout(dimensions_tab)
        dimensions_group = QGroupBox("Wing Dimensions")
        dimensions_form = QFormLayout(dimensions_group)
        # Root and Tip Chord side by side
        chord_layout = QHBoxLayout()
        chord_layout.addWidget(QLabel("Root:"))
        self.root_w_input = QLineEdit("200")
        chord_layout.addWidget(self.root_w_input)
        chord_layout.addWidget(QLabel("Tip:"))
        self.tip_w_input = QLineEdit("150")
        chord_layout.addWidget(self.tip_w_input)
        chord_layout.addStretch()
        dimensions_form.addRow("Chord (mm):", chord_layout)
        # Root and Tip Thickness side by side
        thickness_layout = QHBoxLayout()
        thickness_layout.addWidget(QLabel("Root:"))
        self.root_h_input = QLineEdit("0")
        thickness_layout.addWidget(self.root_h_input)
        thickness_layout.addWidget(QLabel("Tip:"))
        self.tip_h_input = QLineEdit("0")
        thickness_layout.addWidget(self.tip_h_input)
        thickness_layout.addStretch()
        dimensions_form.addRow("Thickness Change (%):", thickness_layout)
        self.length_input = QLineEdit("100")
        dimensions_form.addRow("Span Length (mm):", self.length_input)
        self.num_points_input = QLineEdit("100")
        dimensions_form.addRow("Number of Points:", self.num_points_input)
        dimensions_layout.addWidget(dimensions_group)
        tab_widget.addTab(dimensions_tab, "Wing Dimensions")

        # Foam Block Tab
        foam_tab = QWidget()
        foam_layout = QVBoxLayout(foam_tab)
        foam_group = QGroupBox("Foam Block Dimensions")
        foam_form = QFormLayout(foam_group)
        self.foam_width_input = QLineEdit("300")
        foam_form.addRow("Foam Block Width (mm):", self.foam_width_input)
        self.foam_height_input = QLineEdit("50")
        foam_form.addRow("Foam Block Height (mm):", self.foam_height_input)
        self.foam_depth_input = QLineEdit("200")
        foam_form.addRow("Foam Block Depth (mm):", self.foam_depth_input)
        foam_layout.addWidget(foam_group)
        tab_widget.addTab(foam_tab, "Foam Block")

        # Place tabs and buttons side by side
        tabs_and_buttons = QHBoxLayout()
        tabs_and_buttons.addWidget(tab_widget)
        tabs_and_buttons.addWidget(actions_group)
        v.addLayout(tabs_and_buttons)

        # Connect parameter inputs to auto-generate
        self.feed_input.textChanged.connect(self.on_airfoil)
        self.depth_input.textChanged.connect(self.on_airfoil)
        self.clear_input.textChanged.connect(self.on_airfoil)
        self.root_w_input.textChanged.connect(self.on_airfoil)
        self.root_h_input.textChanged.connect(self.on_airfoil)
        self.tip_w_input.textChanged.connect(self.on_airfoil)
        self.tip_h_input.textChanged.connect(self.on_airfoil)
        self.length_input.textChanged.connect(self.on_airfoil)
        self.wire_l_input.textChanged.connect(self.on_airfoil)
        self.foam_width_input.textChanged.connect(self.on_airfoil)
        self.foam_height_input.textChanged.connect(self.on_airfoil)
        self.foam_depth_input.textChanged.connect(self.on_airfoil)
        self.num_points_input.textChanged.connect(self.on_airfoil)

        # NACA and file inputs (initially hidden)
        self.naca_input = QLineEdit("2412")
        self.file_input = QLineEdit("")
        self.selected_dat = None

        # gcode view
        self.gcode_view = QTextEdit()

        # simulation view
        self.simulation_view = QTextEdit()
        self.simulation_view.setPlaceholderText("Simulation output will appear here...")

        # Connect G-code changes to update airfoil views
        self.gcode_view.textChanged.connect(self.update_airfoil_views)

        # Create splitter for left (editor) and right (ISO view)
        splitter = QSplitter(Qt.Horizontal)
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.addWidget(self.gcode_view)
        left_layout.addWidget(self.simulation_view)
        splitter.addWidget(left_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        # Root airfoil plot
        self.root_figure = plt.Figure()
        self.root_canvas = FigureCanvasQTAgg(self.root_figure)
        right_layout.addWidget(self.root_canvas)
        # Tip airfoil plot
        self.tip_figure = plt.Figure()
        self.tip_canvas = FigureCanvasQTAgg(self.tip_figure)
        right_layout.addWidget(self.tip_canvas)
        splitter.addWidget(right_widget)
        splitter.setSizes([400, 600])  # Left 40%, right 60%

        v.addWidget(splitter)

        self.sim_running = False

        # Initialize foam dimensions
        self.foam_width = 300.0
        self.foam_height = 50.0
        self.foam_depth = 200.0

        self.on_airfoil_type_changed("Clark-Y (default)")

        # Auto-generate G-code on app start
        self.on_airfoil()

    def on_airfoil_type_changed(self, text):
        # Clear existing dynamic widgets from dynamic layout
        while self.dynamic_layout.count():
            child = self.dynamic_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        # Update button visibility based on airfoil type
        self.btn_select_dat.setVisible(text == "File-based")
        self.status_label.setText(f"Switched to {text} airfoil type")
        # Other buttons are always visible for now

        if text == "Clark-Y (default)":
            self.dat_label.setText("Using Clark-Y (default)")
            self.selected_dat = None
            self.on_airfoil()
        elif text == "NACA":
            self.dat_label.setText("")
            self.naca_label = QLabel("NACA Code:")
            self.dynamic_layout.addWidget(self.naca_label)
            self.dynamic_layout.addWidget(self.naca_input)
            self.naca_input.textChanged.connect(self.on_airfoil)
            self.selected_dat = None
            self.on_airfoil()
        elif text == "File-based":
            self.dat_label.setText("")
            self.file_label = QLabel("File Path:")
            self.dynamic_layout.addWidget(self.file_label)
            self.dynamic_layout.addWidget(self.file_input)
            self.selected_dat = None
            self.on_airfoil()

    def update_airfoil_views(self):
        """Update the 2D airfoil profile views for root and tip by parsing the G-code."""
        gcode_text = self.gcode_view.toPlainText().strip()
        if not gcode_text:
            # Clear plots if no G-code
            self.root_figure.clear()
            self.root_canvas.draw()
            self.tip_figure.clear()
            self.tip_canvas.draw()
            return

        try:
            # Parse G-code to get points
            points = gcodegen.parse_gcode_path(gcode_text)
            self.update_airfoil_views_with_points(points)

        except Exception as e:
            # On parsing error, clear plots
            self.status_label.setText(f"Error parsing G-code: {e}")
            self.root_figure.clear()
            self.root_canvas.draw()
            self.tip_figure.clear()
            self.tip_canvas.draw()

    def update_airfoil_views_with_points(self, points):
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
            if hasattr(self, 'full_root_xlim'):
                x_min, x_max = self.full_root_xlim
                y_min, y_max = self.full_root_ylim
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
            if hasattr(self, 'full_tip_xlim'):
                x_min, x_max = self.full_tip_xlim
                y_min, y_max = self.full_tip_ylim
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

    def _params(self):
        try:
            feed = float(self.feed_input.text())
        except Exception:
            feed = 800.0
        try:
            depth = float(self.depth_input.text())
        except Exception:
            depth = 5.0
        try:
            clearance = float(self.clear_input.text())
        except Exception:
            clearance = 5.0
        try:
            root_w = float(self.root_w_input.text())
        except Exception:
            root_w = 200.0
        try:
            root_h_percent = float(self.root_h_input.text())
        except Exception:
            root_h_percent = 0.0
        try:
            tip_w = float(self.tip_w_input.text())
        except Exception:
            tip_w = 150.0
        try:
            tip_h_percent = float(self.tip_h_input.text())
        except Exception:
            tip_h_percent = 0.0
        # Thickness percentages are returned as is
        try:
            length = float(self.length_input.text())
        except Exception:
            length = 100.0
        try:
            wire_l = float(self.wire_l_input.text())
        except Exception:
            wire_l = 15.0
        try:
            foam_width = float(self.foam_width_input.text())
        except Exception:
            foam_width = 300.0
        try:
            foam_height = float(self.foam_height_input.text())
        except Exception:
            foam_height = 50.0
        foam_thickness = foam_height
        try:
            foam_depth = float(self.foam_depth_input.text())
        except Exception:
            foam_depth = 200.0
        try:
            num_points = int(self.num_points_input.text())
        except Exception:
            num_points = 100
        return feed, depth, clearance, root_w, root_h_percent, tip_w, tip_h_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points

    def on_select_dat(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select Airfoil .dat File", str(Path.cwd()), "DAT files (*.dat);;All files (*)")
        if p:
            self.selected_dat = p
            self.file_input.setText(p)
            self.dat_label.setText(f"Using: {Path(p).name}")
            self.status_label.setText(f"Selected airfoil file: {Path(p).name}")
            # Auto-generate G-code when file is selected
            self.on_airfoil()

    def on_airfoil(self):
        feed, depth, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points = self._params()
        # Clear previous G-code
        self.gcode_view.clear()
        
        airfoil_type = self.airfoil_type.currentText()
        naca_code = None
        dat_path = None
        
        if airfoil_type == "NACA":
            naca_code = self.naca_input.text().strip()
        elif airfoil_type == "File-based":
            dat_path = self.file_input.text().strip() or self.selected_dat

        if naca_code:
            upper, lower = gcodegen.get_naca_airfoil(naca_code, num_points=num_points)
        elif dat_path:
            upper, lower = gcodegen.load_airfoil_from_dat(dat_path)
        else:
            upper, lower = gcodegen.CLARK_Y_UPPER, gcodegen.CLARK_Y_LOWER

        # Calculate original thickness
        original_max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
        original_root_thickness = original_max_t * root_chord
        original_tip_thickness = original_max_t * tip_chord

        # Apply percentage change
        desired_root_thickness = original_root_thickness * (1 + root_percent / 100)
        desired_tip_thickness = original_tip_thickness * (1 + tip_percent / 100)

        # Generate G-code for tapered airfoil wing
        g = gcodegen.tapered_airfoil(root_chord, desired_root_thickness, tip_chord, desired_tip_thickness, length, foam_thickness,
                                       feedrate=feed, cut_depth=depth, clearance=clear, wire_length=wire_l,
                                       dat_path=dat_path, naca_code=naca_code, num_points=num_points)
        self.gcode_view.setPlainText(g)
        # Store foam dimensions for 2D plots
        self.foam_width = foam_width
        self.foam_height = foam_height
        self.foam_depth = foam_depth

        # display calculations
        calc_text = f"Root Chord: {root_chord}mm, Original Thickness: {original_root_thickness:.1f}mm, Change: {root_percent:.1f}%, Final: {desired_root_thickness:.1f}mm\n" \
                    f"Tip Chord: {tip_chord}mm, Original Thickness: {original_tip_thickness:.1f}mm, Change: {tip_percent:.1f}%, Final: {desired_tip_thickness:.1f}mm\n" \
                    f"Span: {length}mm, Wire Length: {wire_l}mm\n" \
                    f"Foam Block: {foam_width}x{foam_height}x{foam_depth} mm\n" \
                    f"Airfoil: {airfoil_type}, Points: {num_points}"
        self.calc_view.setText(calc_text)
        self.status_label.setText("G-code generated successfully")
        # Update airfoil views
        self.update_airfoil_views()


    def on_save(self):
        text = self.gcode_view.toPlainText()
        if not text:
            return
        p, _ = QFileDialog.getSaveFileName(self, "Save NC", str(Path.cwd() / "output.nc"), "NC files (*.nc);;Text files (*.txt)")
        if p:
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            self.status_label.setText(f"G-code saved to {Path(p).name}")

    def on_visualize(self):
        feed, depth, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points = self._params()
        # Get points for root and tip airfoils
        airfoil_type = self.airfoil_type.currentText()
        naca_code = None
        dat_path = None
        
        if airfoil_type == "NACA":
            naca_code = self.naca_input.text().strip()
        elif airfoil_type == "File-based":
            dat_path = self.file_input.text().strip() or self.selected_dat
        
        if naca_code:
            upper, lower = gcodegen.get_naca_airfoil(naca_code, num_points=num_points)
        elif dat_path:
            upper, lower = gcodegen.load_airfoil_from_dat(dat_path)
        else:
            upper, lower = gcodegen.CLARK_Y_UPPER, gcodegen.CLARK_Y_LOWER

        # Calculate original thickness
        original_max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
        original_root_thickness = original_max_t * root_chord
        original_tip_thickness = original_max_t * tip_chord

        # Apply percentage change
        desired_root_thickness = original_root_thickness * (1 + root_percent / 100)
        desired_tip_thickness = original_tip_thickness * (1 + tip_percent / 100)
            
        root_points = gcodegen.get_airfoil_points(root_chord, desired_root_thickness, upper, lower)
        tip_points = gcodegen.get_airfoil_points(tip_chord, desired_tip_thickness, upper, lower)
        if not root_points or not tip_points:
            return
        # 3D plot of wing surface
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
        import numpy as np
        # Assume same number of points
        n = len(x_root)
        X = np.array([x_root, x_tip_shifted])
        Y = np.array([[y_root] * n, [y_tip] * n])
        Z = np.array([z_root, z_tip])
        ax.plot_surface(X, Y, Z, color='blue', alpha=0.7)
        # Plot foam block wireframe
        vertices = np.array([
            [0, -foam_depth/2, 0],
            [foam_width, -foam_depth/2, 0],
            [foam_width, foam_depth/2, 0],
            [0, foam_depth/2, 0],
            [0, -foam_depth/2, foam_height],
            [foam_width, -foam_depth/2, foam_height],
            [foam_width, foam_depth/2, foam_height],
            [0, foam_depth/2, foam_height]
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
        profile_name = f"NACA {naca_code}" if naca_code else (Path(self.selected_dat).stem if self.selected_dat else "Clark-Y")
        ax.set_title(f'{profile_name} Wing Surface with Foam Block')
        # Set equal aspect including block
        all_x = list(x_root) + x_tip_shifted + [0, foam_width]
        all_y = [-foam_depth/2, foam_depth/2]
        all_z = [0, foam_height]
        max_range = max(max(all_x) - min(all_x), foam_depth, foam_height, max(z_root) - min(z_root))
        mid_x = (max(all_x) + min(all_x)) / 2
        mid_y = 0
        mid_z = foam_height / 2
        ax.set_xlim(mid_x - max_range/2, mid_x + max_range/2)
        ax.set_ylim(mid_y - max_range/2, mid_y + max_range/2)
        ax.set_zlim(mid_z - max_range/2, mid_z + max_range/2)
        ax.view_init(elev=20, azim=45)
        plt.show()
        self.status_label.setText("G-code cutting path visualization opened")
        self.status_label.setText("3D wing visualization opened")

    def on_visualize_gcode(self):
        feed, depth, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points = self._params()
        # Use the G-code from the text edit widget
        g = self.gcode_view.toPlainText().strip()
        if not g:
            return
        # Parse points
        points = gcodegen.parse_gcode_path(g)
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
        # Root path at span = 0
        if root_x:
            span_r = [0] * len(root_x)
            ax.plot(root_x, span_r, root_z, label='Root Cutting Path', color='blue')
        # Tip path at span = length
        if tip_x:
            span_t = [length] * len(tip_x)
            ax.plot(tip_x, span_t, tip_z, label='Tip Cutting Path', color='red')
        # Plot foam block wireframe
        vertices = np.array([
            [0, -foam_depth/2, 0],
            [foam_width, -foam_depth/2, 0],
            [foam_width, foam_depth/2, 0],
            [0, foam_depth/2, 0],
            [0, -foam_depth/2, foam_height],
            [foam_width, -foam_depth/2, foam_height],
            [foam_width, foam_depth/2, foam_height],
            [0, foam_depth/2, foam_height]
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
        all_x = root_x + tip_x + [0, foam_width]
        all_span = [0] * len(root_x) + [length] * len(tip_x) + [-foam_depth/2, foam_depth/2]
        all_thickness = root_z + tip_z + [0, foam_height]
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

    def on_simulate(self):
        if self.sim_running:
            # Stop simulation
            if hasattr(self, 'sim_timer'):
                self.sim_timer.stop()
            self.sim_running = False
            self.btn_simulate.setText("Simulate Cutting")
            self.btn_simulate.setStyleSheet("background-color: green; color: white;")
            self.status_label.setText("Simulation stopped")
            return

        # Start simulation
        feed, depth, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points = self._params()
        gcode_text = self.gcode_view.toPlainText().strip()
        if not gcode_text:
            return
        moves = gcodegen.parse_gcode_moves(gcode_text)
        if not moves:
            return

        # Clear simulation view
        self.simulation_view.clear()

        # Clear airfoil views for simulation start
        self.update_airfoil_views_with_points([])

        # Simulation parameters
        scale = 10.0  # real-time scale
        current_pos = {'x': 0.0, 'y': 0.0, 'z': 0.0, 'a': 0.0}
        sim_time = 0.0
        log_entries = []
        cutting_points = []

        rapid_feedrate = 2000.0  # mm/min, assume rapid traverse speed
        for move in moves:
            dx = move['x'] - current_pos['x']
            dy = move['y'] - current_pos['y']
            dz = move['z'] - current_pos['z']
            da = move['a'] - current_pos['a']
            dist = math.sqrt(dx**2 + dy**2 + dz**2 + da**2)

            if dist > 0:
                if move['type'] == 'G1' and move['f']:
                    speed = move['f']
                else:
                    speed = rapid_feedrate
                time_taken = (dist / speed) * 60  # speed in units/min, time in seconds
            else:
                time_taken = 0.0  # no movement

            sim_time += time_taken

            # Determine action
            if move['type'] == 'G1':
                action = "Cutting"
            elif move['z'] > current_pos['z']:
                action = "Retracting"
            else:
                action = "Rapid move"

            line = f"Timestamp: {sim_time:.2f}s - {action} to XY({move['x']:.2f}, {move['y']:.2f}) AZ({move['a']:.2f}, {move['z']:.2f})"
            is_cutting = move['type'] == 'G1'
            log_entries.append((sim_time, line, is_cutting))

            if is_cutting:
                cutting_points.append((move['x'], move['y'], move['z'], move['a']))

            current_pos = {'x': move['x'], 'y': move['y'], 'z': move['z'], 'a': move['a']}

        # Calculate fixed plot limits from full points including foam block
        points = gcodegen.parse_gcode_path(gcode_text)
        if points:
            root_points = [(x, y) for x, y, z, a, t in points]
            tip_points = [(a, z) for x, y, z, a, t in points]
            if root_points:
                x_root, y_root = zip(*root_points)
                self.full_root_xlim = (min(list(x_root) + [0, self.foam_width]), max(list(x_root) + [0, self.foam_width]))
                self.full_root_ylim = (min(list(y_root) + [0, self.foam_height]), max(list(y_root) + [0, self.foam_height]))
            if tip_points:
                x_tip, y_tip = zip(*tip_points)
                self.full_tip_xlim = (min(list(x_tip) + [0, self.foam_width]), max(list(x_tip) + [0, self.foam_width]))
                self.full_tip_ylim = (min(list(y_tip) + [0, self.foam_height]), max(list(y_tip) + [0, self.foam_height]))

        # Start real-time display
        self.sim_log = log_entries
        self.sim_points = points  # all points with types
        self.sim_index = 0
        self.sim_start_time = time.time()
        self.sim_scale = scale
        if hasattr(self, 'sim_timer'):
            self.sim_timer.stop()
        self.sim_timer = QTimer()
        self.sim_timer.timeout.connect(self.update_simulation)
        self.sim_timer.start(50)  # update every 50ms

        self.sim_running = True
        self.btn_simulate.setText("Stop")
        self.btn_simulate.setStyleSheet("background-color: red; color: white;")
        self.status_label.setText("Simulation started")

    def update_simulation(self):
        if not hasattr(self, 'sim_log') or self.sim_index >= len(self.sim_log):
            self.sim_timer.stop()
            self.sim_running = False
            self.btn_simulate.setText("Simulate Cutting")
            self.btn_simulate.setStyleSheet("background-color: green; color: white;")
            return
        elapsed = (time.time() - self.sim_start_time) * self.sim_scale
        while self.sim_index < len(self.sim_log) and self.sim_log[self.sim_index][0] <= elapsed:
            self.simulation_view.append(self.sim_log[self.sim_index][1])
            self.sim_index += 1
            self.update_airfoil_views_with_points(self.sim_points[:self.sim_index])
        if self.sim_index >= len(self.sim_log):
            self.sim_timer.stop()
            self.sim_running = False
            self.btn_simulate.setText("Simulate Cutting")
            self.btn_simulate.setStyleSheet("background-color: green; color: white;")


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # Professional styling
    qss = """
    QGroupBox {
        font-size: 12px;
        font-weight: bold;
        border: 1px solid #c0c0c0;
        border-radius: 5px;
        margin-top: 0.5em;
        padding-top: 0.5em;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px 0 5px;
        color: #333;
    }
    QLineEdit {
        padding: 2px;
        border: 1px solid #c0c0c0;
        border-radius: 3px;
    }
    QPushButton {
        padding: 5px 10px;
        border: 1px solid #c0c0c0;
        border-radius: 3px;
        background-color: #f0f0f0;
    }
    QPushButton:hover {
        background-color: #e0e0e0;
    }
    QPushButton:pressed {
        background-color: #d0d0d0;
    }
    QTextEdit {
        border: 1px solid #c0c0c0;
        border-radius: 3px;
    }
    QComboBox {
        border: 1px solid #c0c0c0;
        border-radius: 3px;
        padding: 2px;
    }
    """
    app.setStyleSheet(qss)

    w = MainWindow()
    w.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
