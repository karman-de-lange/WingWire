"""Minimal PySide6 GUI for FoamCutter."""
import sys
import math
import time
import json
from pathlib import Path
from PySide6 import QtWidgets, QtCore, QtGui
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                                  QHBoxLayout, QPushButton, QLabel, QLineEdit, QTextEdit, QFileDialog, QSplitter, QGroupBox, QFormLayout, QStyle, QTabWidget, QInputDialog, QScrollArea, QMessageBox)
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPainter, QPixmap, QFont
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
        self.create_menu_bar()
        self.create_toolbar()
        v = QVBoxLayout(central)

        # selected dat file
        self.dat_label = QLabel("Using Clark-Y (default)")
        self.status_label = QLabel("Ready")
        self.calc_view = QLabel()
        self.calc_view.setWordWrap(True)

        # Dynamic airfoil parameters will be added to airfoil tab

        # Create Tab Widget for Parameters
        tab_widget = QTabWidget()

        # Airfoil Selection Tab
        airfoil_tab = QWidget()
        airfoil_layout = QVBoxLayout(airfoil_tab)
        # Airfoil type selection
        airfoil_row = QHBoxLayout()
        airfoil_row.setSpacing(5)
        airfoil_row.addWidget(QLabel("Airfoil Type:"))
        from PySide6.QtWidgets import QComboBox
        self.airfoil_type = QComboBox()
        self.airfoil_type.addItems(["NACA", "File-based"])
        self.airfoil_type.setCurrentText("File-based")
        self.airfoil_type.currentTextChanged.connect(self.on_airfoil_type_changed)
        airfoil_row.addWidget(self.airfoil_type)
        airfoil_row.addStretch()
        airfoil_layout.addLayout(airfoil_row)
        # Dynamic inputs layout
        self.dynamic_layout = QHBoxLayout()
        self.dynamic_layout.setSpacing(5)
        # NACA and file inputs
        self.naca_label = QLabel("NACA Code:")
        self.naca_input = QLineEdit("2412")
        self.file_label = QLabel("File Path:")
        self.file_input = QLineEdit("")
        self.selected_dat = "k3.dat"
        # Add to dynamic layout
        self.dynamic_layout.addWidget(self.naca_label)
        self.dynamic_layout.addWidget(self.naca_input)
        self.dynamic_layout.addWidget(self.file_label)
        self.dynamic_layout.addWidget(self.file_input)
        # Initially hide NACA widgets
        self.naca_label.hide()
        self.naca_input.hide()
        airfoil_layout.addLayout(self.dynamic_layout)
        tab_widget.addTab(airfoil_tab, "Airfoil Selection")

        # Cutting Parameters Tab
        cutting_tab = QWidget()
        cutting_layout = QVBoxLayout(cutting_tab)
        cutting_group = QGroupBox("Cutting Parameters")
        cutting_hbox = QHBoxLayout(cutting_group)
        # Left column
        left_form = QFormLayout()
        self.feed_input = QLineEdit("200")
        left_form.addRow("Feedrate (mm/min):", self.feed_input)
        cutting_hbox.addLayout(left_form)
        # Right column
        right_form = QFormLayout()
        self.clear_input = QLineEdit("5")
        right_form.addRow("Clearance (mm):", self.clear_input)
        self.wire_l_input = QLineEdit("15")
        right_form.addRow("Wire Length (mm):", self.wire_l_input)
        self.num_points_input = QLineEdit("100")
        right_form.addRow("Number of Points:", self.num_points_input)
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
        
        # Reposition Offsets Tab
        offsets_tab = QWidget()
        offsets_layout = QVBoxLayout(offsets_tab)
        # Repositioning Offsets
        offsets_group = QGroupBox("Repositioning Offsets")
        offsets_group_layout = QVBoxLayout(offsets_group)
        # First row: Root Offsets (X/Y)
        root_row = QHBoxLayout()
        root_label = QLabel("Root Offsets (X/Y):")
        root_row.addWidget(root_label)
        self.offset_x_input = QLineEdit("0")
        root_row.addWidget(self.offset_x_input)
        self.offset_y_input = QLineEdit("0")
        root_row.addWidget(self.offset_y_input)
        root_row.addStretch()
        offsets_group_layout.addLayout(root_row)
        # Second row: Tip Offsets (Z/A)
        tip_row = QHBoxLayout()
        tip_label = QLabel("Tip Offsets (Z/A):")
        tip_row.addWidget(tip_label)
        self.offset_z_input = QLineEdit("0")
        tip_row.addWidget(self.offset_z_input)
        self.offset_a_input = QLineEdit("0")
        tip_row.addWidget(self.offset_a_input)
        tip_row.addStretch()
        offsets_group_layout.addLayout(tip_row)
        offsets_layout.addWidget(offsets_group)
        
        # Status Tab
        status_tab = QWidget()
        status_layout = QVBoxLayout(status_tab)
        status_layout.addWidget(self.dat_label)
        status_layout.addWidget(self.status_label)
        scroll_area = QScrollArea()
        scroll_area.setWidget(self.calc_view)
        scroll_area.setWidgetResizable(True)
        status_layout.addWidget(scroll_area)
        tab_widget.addTab(status_tab, "Status")
        
        tab_widget.addTab(offsets_tab, "Reposition Offsets")
        

        # Place tabs in the layout
        v.addWidget(tab_widget)

        # Connect parameter inputs to auto-generate
        self.feed_input.textChanged.connect(self.debounce_on_airfoil)
        self.clear_input.textChanged.connect(self.debounce_on_airfoil)
        self.root_w_input.textChanged.connect(self.debounce_on_airfoil)
        self.root_h_input.textChanged.connect(self.debounce_on_airfoil)
        self.tip_w_input.textChanged.connect(self.debounce_on_airfoil)
        self.tip_h_input.textChanged.connect(self.debounce_on_airfoil)
        self.length_input.textChanged.connect(self.debounce_on_airfoil)
        self.wire_l_input.textChanged.connect(self.debounce_on_airfoil)
        self.foam_width_input.textChanged.connect(self.debounce_on_airfoil)
        self.foam_height_input.textChanged.connect(self.debounce_on_airfoil)
        self.foam_depth_input.textChanged.connect(self.debounce_on_airfoil)
        self.num_points_input.textChanged.connect(self.debounce_on_airfoil)
        self.offset_x_input.textChanged.connect(self.debounce_on_airfoil)
        self.offset_y_input.textChanged.connect(self.debounce_on_airfoil)
        self.offset_z_input.textChanged.connect(self.debounce_on_airfoil)
        self.offset_a_input.textChanged.connect(self.debounce_on_airfoil)


        # gcode view
        self.gcode_view = QTextEdit()

        # simulation view
        self.simulation_view = QTextEdit()
        self.simulation_view.setPlaceholderText("Simulation output will appear here...")

        # Connect G-code changes to update airfoil views
        self.gcode_view.textChanged.connect(self.update_airfoil_views)

        # Create splitter for left (editor) and right (ISO view)
        splitter = QSplitter(Qt.Horizontal)
        self.left_widget = QTabWidget()
        self.left_widget.addTab(self.gcode_view, "G-code")
        self.left_widget.addTab(self.simulation_view, "Simulation")
        splitter.addWidget(self.left_widget)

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
        splitter.setSizes([450, 550])  # G-code left 450, images right 550

        v.addWidget(splitter)

        # Set stretch factors to allocate more space to bottom splitter
        v.setStretchFactor(tab_widget, 0)
        v.setStretchFactor(splitter, 1)

        self.debounce_timer = QTimer()
        self.debounce_timer.setSingleShot(True)
        self.debounce_timer.timeout.connect(self.on_airfoil)
        self.sim_running = False

        # Settings and projects
        self.settings_file = Path.cwd() / "settings.json"
        self.projects_dir = Path.cwd() / "projects"
        self.projects_dir.mkdir(exist_ok=True)
        self.current_project_path = None

        # Initialize foam dimensions
        self.foam_width = 300.0
        self.foam_height = 50.0
        self.foam_depth = 200.0

        self.on_airfoil_type_changed("File-based")

        # Load settings on startup
        self.load_settings()

        # Auto-generate G-code on app start

    def create_3d_icon(self):
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        font = QFont()
        font.setBold(True)
        font.setPointSize(12)
        painter.setFont(font)
        painter.setPen(Qt.blue)
        painter.drawText(pixmap.rect(), Qt.AlignCenter, "3D")
        painter.end()
        return QIcon(pixmap)

    def create_gcode_icon(self):
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        font = QFont()
        font.setBold(True)
        font.setPointSize(12)
        painter.setFont(font)
        painter.setPen(Qt.green)
        painter.drawText(pixmap.rect(), Qt.AlignCenter, "GC")
        painter.end()
        return QIcon(pixmap)

    def create_toolbar(self):
        toolbar = self.addToolBar('Actions')
        toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)  # Compact icons

        # 3D Visualize
        visualize_btn = QAction(self)
        visualize_btn.setIcon(self.create_3d_icon())
        visualize_btn.setToolTip('3D Visualize')
        visualize_btn.triggered.connect(self.on_visualize)
        toolbar.addAction(visualize_btn)

        # Visualize G-code
        visualize_gcode_btn = QAction(self)
        visualize_gcode_btn.setIcon(self.create_gcode_icon())
        visualize_gcode_btn.setToolTip('Visualize G-code')
        visualize_gcode_btn.triggered.connect(self.on_visualize_gcode)
        toolbar.addAction(visualize_gcode_btn)

        # Save NC
        save_btn = QAction(self)
        save_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        save_btn.setToolTip('Save NC')
        save_btn.triggered.connect(self.on_save)
        toolbar.addAction(save_btn)

        # Simulate Cutting
        self.simulate_action = QAction(self)
        self.simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.simulate_action.setToolTip('Simulate Cutting')
        self.simulate_action.triggered.connect(self.on_simulate)
        toolbar.addAction(self.simulate_action)


    def create_menu_bar(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu('File')
        save_action = QAction('Save', self)
        save_action.setShortcut('Ctrl+S')
        save_action.triggered.connect(self.save_project)
        file_menu.addAction(save_action)
        save_as_action = QAction('Save As...', self)
        save_as_action.setShortcut('Ctrl+Shift+S')
        save_as_action.triggered.connect(self.save_project_as)
        file_menu.addAction(save_as_action)
        file_menu.addSeparator()
        open_action = QAction('Open...', self)
        open_action.setShortcut('Ctrl+O')
        open_action.triggered.connect(self.load_project)
        file_menu.addAction(open_action)

        # Actions menu
        actions_menu = menubar.addMenu('Actions')
        visualize_3d_action = QAction('3D Visualize', self)
        visualize_3d_action.setIcon(self.create_3d_icon())
        visualize_3d_action.triggered.connect(self.on_visualize)
        actions_menu.addAction(visualize_3d_action)
        visualize_gcode_action = QAction('Visualize G-code', self)
        visualize_gcode_action.setIcon(self.create_gcode_icon())
        visualize_gcode_action.triggered.connect(self.on_visualize_gcode)
        actions_menu.addAction(visualize_gcode_action)
        save_nc_action = QAction('Save NC', self)
        save_nc_action.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        save_nc_action.triggered.connect(self.on_save)
        actions_menu.addAction(save_nc_action)
        simulate_action = QAction('Simulate Cutting', self)
        simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        simulate_action.triggered.connect(self.on_simulate)
        actions_menu.addAction(simulate_action)

    def debounce_on_airfoil(self):
        self.debounce_timer.start(500)

    def on_airfoil_type_changed(self, text):
        self.status_label.setText(f"Switched to {text} airfoil type")

        if text == "NACA":
            self.dat_label.setText("")
            self.naca_label.show()
            self.naca_input.show()
            self.file_label.hide()
            self.file_input.hide()
            self.naca_input.textChanged.connect(self.debounce_on_airfoil)
            if hasattr(self, 'browse_action'):
                self.file_input.removeAction(self.browse_action)
            self.selected_dat = None
            self.on_airfoil()
        elif text == "File-based":
            self.selected_dat = self.selected_dat or "k3.dat"
            self.dat_label.setText(f"Using: {Path(self.selected_dat).name}")
            self.naca_label.hide()
            self.naca_input.hide()
            self.file_label.show()
            self.file_input.show()
            self.file_input.setText(self.selected_dat)
            # Add browse action
            if not hasattr(self, 'browse_action'):
                self.browse_action = QAction(self)
                self.browse_action.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
                self.browse_action.triggered.connect(self.on_select_dat)
            self.file_input.addAction(self.browse_action, QLineEdit.TrailingPosition)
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
        try:
            offset_x = float(self.offset_x_input.text())
        except Exception:
            offset_x = 0.0
        try:
            offset_y = float(self.offset_y_input.text())
        except Exception:
            offset_y = 0.0
        try:
            offset_z = float(self.offset_z_input.text())
        except Exception:
            offset_z = 0.0
        try:
            offset_a = float(self.offset_a_input.text())
        except Exception:
            offset_a = 0.0
        return feed, clearance, root_w, root_h_percent, tip_w, tip_h_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a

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
        feed, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a = self._params()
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
            upper, lower = gcodegen.load_airfoil_from_dat("k3.dat")

        # Calculate original thickness
        original_max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
        original_root_thickness = original_max_t * root_chord
        original_tip_thickness = original_max_t * tip_chord

        # Apply percentage change
        desired_root_thickness = original_root_thickness * (1 + root_percent / 100)
        desired_tip_thickness = original_tip_thickness * (1 + tip_percent / 100)

        # Generate G-code for tapered airfoil wing
        g = gcodegen.tapered_airfoil(root_chord, desired_root_thickness, tip_chord, desired_tip_thickness, length, foam_thickness,
                                        feedrate=feed, clearance=clear, wire_length=wire_l,
                                        dat_path=dat_path, naca_code=naca_code, num_points=num_points,
                                        offset_x=offset_x, offset_y=offset_y, offset_z=offset_z, offset_a=offset_a)
        # Temporarily disconnect to avoid triggering update_airfoil_views on setPlainText
        self.gcode_view.textChanged.disconnect(self.update_airfoil_views)
        self.gcode_view.setPlainText(g)
        self.gcode_view.textChanged.connect(self.update_airfoil_views)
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
        # Auto-save settings
        self.save_settings()
        # Auto-save current project if exists
        if self.current_project_path:
            self.save_current_project()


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
        feed, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a = self._params()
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
            upper, lower = gcodegen.load_airfoil_from_dat("k3.dat")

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
        feed, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a = self._params()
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
            self.simulate_action.setText("Simulate Cutting")
            self.simulate_action.setToolTip("Simulate Cutting")
            self.simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            self.status_label.setText("Simulation stopped")
            return

        # Start simulation
        feed, clear, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a = self._params()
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
        self.simulate_action.setText("Stop Simulation")
        self.simulate_action.setToolTip("Stop Simulation")
        self.simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPause))
        self.status_label.setText("Simulation started")
        self.left_widget.setCurrentIndex(1)  # Switch to Simulation tab

    def save_settings(self):
        """Save current settings to settings.json"""
        try:
            settings = {
                "airfoil_type": self.airfoil_type.currentText(),
                "naca_code": self.naca_input.text(),
                "selected_dat": self.selected_dat or "",
                "feedrate": self.feed_input.text(),
                "clearance": self.clear_input.text(),
                "wire_length": self.wire_l_input.text(),
                "root_chord": self.root_w_input.text(),
                "tip_chord": self.tip_w_input.text(),
                "root_thickness_change": self.root_h_input.text(),
                "tip_thickness_change": self.tip_h_input.text(),
                "span_length": self.length_input.text(),
                "num_points": self.num_points_input.text(),
                "foam_width": self.foam_width_input.text(),
                "foam_height": self.foam_height_input.text(),
                "foam_depth": self.foam_depth_input.text(),
                "offset_x": self.offset_x_input.text(),
                "offset_y": self.offset_y_input.text(),
                "offset_z": self.offset_z_input.text(),
                "offset_a": self.offset_a_input.text(),
                "current_project_path": self.current_project_path or ""
            }
            with open(self.settings_file, 'w') as f:
                json.dump(settings, f, indent=2)
            self.status_label.setText("Settings saved")
        except Exception as e:
            self.status_label.setText(f"Error saving settings: {e}")

    def load_settings(self):
        """Load settings from settings.json"""
        if not self.settings_file.exists():
            return
        try:
            with open(self.settings_file, 'r') as f:
                settings = json.load(f)
            # Apply settings to UI
            self.airfoil_type.setCurrentText(settings.get("airfoil_type", "File-based"))
            self.naca_input.setText(settings.get("naca_code", "2412"))
            self.selected_dat = settings.get("selected_dat", "k3.dat")
            self.feed_input.setText(settings.get("feedrate", "200"))
            self.clear_input.setText(settings.get("clearance", "5"))
            self.wire_l_input.setText(settings.get("wire_length", "15"))
            self.root_w_input.setText(settings.get("root_chord", "200"))
            self.tip_w_input.setText(settings.get("tip_chord", "150"))
            self.root_h_input.setText(settings.get("root_thickness_change", "0"))
            self.tip_h_input.setText(settings.get("tip_thickness_change", "0"))
            self.length_input.setText(settings.get("span_length", "100"))
            self.num_points_input.setText(settings.get("num_points", "100"))
            self.foam_width_input.setText(settings.get("foam_width", "300"))
            self.foam_height_input.setText(settings.get("foam_height", "50"))
            self.foam_depth_input.setText(settings.get("foam_depth", "200"))
            self.offset_x_input.setText(settings.get("offset_x", "0"))
            self.offset_y_input.setText(settings.get("offset_y", "0"))
            self.offset_z_input.setText(settings.get("offset_z", "0"))
            self.offset_a_input.setText(settings.get("offset_a", "0"))
            self.current_project_path = settings.get("current_project_path") or None
            # Update airfoil type to refresh UI
            self.on_airfoil_type_changed(self.airfoil_type.currentText())
            # Load current project if exists
            if self.current_project_path:
                self.load_project_from_path(self.current_project_path)
            self.status_label.setText("Settings loaded")
        except Exception as e:
            self.status_label.setText(f"Error loading settings: {e}")

    def load_settings_from_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Settings", str(Path.cwd()), "JSON files (*.json);;All files (*)")
        if not path:
            return
        try:
            with open(path, 'r') as f:
                settings = json.load(f)
            # Apply settings to UI
            self.airfoil_type.setCurrentText(settings.get("airfoil_type", "File-based"))
            self.naca_input.setText(settings.get("naca_code", "2412"))
            self.selected_dat = settings.get("selected_dat", "k3.dat")
            self.feed_input.setText(settings.get("feedrate", "200"))
            self.clear_input.setText(settings.get("clearance", "5"))
            self.wire_l_input.setText(settings.get("wire_length", "15"))
            self.root_w_input.setText(settings.get("root_chord", "200"))
            self.tip_w_input.setText(settings.get("tip_chord", "150"))
            self.root_h_input.setText(settings.get("root_thickness_change", "0"))
            self.tip_h_input.setText(settings.get("tip_thickness_change", "0"))
            self.length_input.setText(settings.get("span_length", "100"))
            self.num_points_input.setText(settings.get("num_points", "100"))
            self.foam_width_input.setText(settings.get("foam_width", "300"))
            self.foam_height_input.setText(settings.get("foam_height", "50"))
            self.foam_depth_input.setText(settings.get("foam_depth", "200"))
            self.offset_x_input.setText(settings.get("offset_x", "0"))
            self.offset_y_input.setText(settings.get("offset_y", "0"))
            self.offset_z_input.setText(settings.get("offset_z", "0"))
            self.offset_a_input.setText(settings.get("offset_a", "0"))
            self.current_project_path = settings.get("current_project_path") or None
            # Update airfoil type to refresh UI
            self.on_airfoil_type_changed(self.airfoil_type.currentText())
            # Load current project if exists
            if self.current_project_path:
                self.load_project_from_path(self.current_project_path)
            self.status_label.setText(f"Settings loaded from {Path(path).name}")
        except FileNotFoundError:
            QMessageBox.warning(self, "File Not Found", f"Settings file '{path}' not found.")
        except json.JSONDecodeError as e:
            QMessageBox.warning(self, "Invalid JSON", f"Failed to parse JSON from '{path}': {e}")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error loading settings from '{path}': {e}")

    def save_project(self):
        """Save to current project or prompt for Save As"""
        if self.current_project_path:
            self.save_current_project()
        else:
            self.save_project_as()

    def save_current_project(self):
        """Save to current project without prompting"""
        try:
            settings = {
                "airfoil_type": self.airfoil_type.currentText(),
                "naca_code": self.naca_input.text(),
                "selected_dat": self.selected_dat or "",
                "feedrate": self.feed_input.text(),
                "clearance": self.clear_input.text(),
                "wire_length": self.wire_l_input.text(),
                "root_chord": self.root_w_input.text(),
                "tip_chord": self.tip_w_input.text(),
                "root_thickness_change": self.root_h_input.text(),
                "tip_thickness_change": self.tip_h_input.text(),
                "span_length": self.length_input.text(),
                "num_points": self.num_points_input.text(),
                "foam_width": self.foam_width_input.text(),
                "foam_height": self.foam_height_input.text(),
                "foam_depth": self.foam_depth_input.text(),
                "offset_x": self.offset_x_input.text(),
                "offset_y": self.offset_y_input.text(),
                "offset_z": self.offset_z_input.text(),
                "offset_a": self.offset_a_input.text()
            }
            with open(self.current_project_path, 'w') as f:
                json.dump(settings, f, indent=2)
            self.status_label.setText(f"Project saved to {Path(self.current_project_path).name}")
        except Exception as e:
            self.status_label.setText(f"Error saving project: {e}")

    def save_project_as(self):
        """Save current settings as a new project"""
        path, _ = QFileDialog.getSaveFileName(self, "Save Project As", str(Path.cwd()), "Project files (*.json);;All files (*)")
        if not path:
            return
        try:
            settings = {
                "airfoil_type": self.airfoil_type.currentText(),
                "naca_code": self.naca_input.text(),
                "selected_dat": self.selected_dat or "",
                "feedrate": self.feed_input.text(),
                "clearance": self.clear_input.text(),
                "wire_length": self.wire_l_input.text(),
                "root_chord": self.root_w_input.text(),
                "tip_chord": self.tip_w_input.text(),
                "root_thickness_change": self.root_h_input.text(),
                "tip_thickness_change": self.tip_h_input.text(),
                "span_length": self.length_input.text(),
                "num_points": self.num_points_input.text(),
                "foam_width": self.foam_width_input.text(),
                "foam_height": self.foam_height_input.text(),
                "foam_depth": self.foam_depth_input.text()
            }
            with open(path, 'w') as f:
                json.dump(settings, f, indent=2)
            self.current_project_path = path
            self.status_label.setText(f"Project saved to {Path(path).name}")
        except Exception as e:
            self.status_label.setText(f"Error saving project: {e}")

    def load_project_from_path(self, path):
        """Load project from path without prompting"""
        try:
            with open(path, 'r') as f:
                settings = json.load(f)
            # Apply settings
            self.airfoil_type.setCurrentText(settings.get("airfoil_type", "File-based"))
            self.naca_input.setText(settings.get("naca_code", "2412"))
            selected_dat = settings.get("selected_dat", "k3.dat")
            if selected_dat and Path(selected_dat).exists():
                self.selected_dat = selected_dat
                self.file_input.setText(selected_dat)
                self.dat_label.setText(f"Using: {Path(selected_dat).name}")
            else:
                self.status_label.setText(f"Warning: Airfoil file '{selected_dat}' not found")
                self.selected_dat = "k3.dat"
                self.file_input.setText("k3.dat")
                self.dat_label.setText("Using: k3.dat (default)")
            self.feed_input.setText(settings.get("feedrate", "200"))
            self.clear_input.setText(settings.get("clearance", "5"))
            self.wire_l_input.setText(settings.get("wire_length", "15"))
            self.root_w_input.setText(settings.get("root_chord", "200"))
            self.tip_w_input.setText(settings.get("tip_chord", "150"))
            self.root_h_input.setText(settings.get("root_thickness_change", "0"))
            self.tip_h_input.setText(settings.get("tip_thickness_change", "0"))
            self.length_input.setText(settings.get("span_length", "100"))
            self.num_points_input.setText(settings.get("num_points", "100"))
            self.foam_width_input.setText(settings.get("foam_width", "300"))
            self.foam_height_input.setText(settings.get("foam_height", "50"))
            self.foam_depth_input.setText(settings.get("foam_depth", "200"))
            self.offset_x_input.setText(settings.get("offset_x", "0"))
            self.offset_y_input.setText(settings.get("offset_y", "0"))
            self.offset_z_input.setText(settings.get("offset_z", "0"))
            self.offset_a_input.setText(settings.get("offset_a", "0"))
            # Update airfoil type and regenerate
            self.on_airfoil_type_changed(self.airfoil_type.currentText())
            self.current_project_path = path
            self.status_label.setText(f"Project loaded from {Path(path).name}")
        except Exception as e:
            self.status_label.setText(f"Error loading project: {e}")

    def load_project(self):
        """Load a project from file"""
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", str(Path.cwd()), "Project files (*.json);;All files (*)")
        if not path:
            return
        self.load_project_from_path(path)

    def update_simulation(self):
        if not hasattr(self, 'sim_log') or self.sim_index >= len(self.sim_log):
            self.sim_timer.stop()
            self.sim_running = False
            self.simulate_action.setText("Simulate Cutting")
            self.simulate_action.setToolTip("Simulate Cutting")
            self.simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            return
        elapsed = (time.time() - self.sim_start_time) * self.sim_scale
        updated = False
        while self.sim_index < len(self.sim_log) and self.sim_log[self.sim_index][0] <= elapsed:
            self.simulation_view.append(self.sim_log[self.sim_index][1])
            self.sim_index += 1
            updated = True
        if updated:
            self.update_airfoil_views_with_points(self.sim_points[:self.sim_index])
        if self.sim_index >= len(self.sim_log):
            self.sim_timer.stop()
            self.sim_running = False
            self.simulate_action.setText("Simulate Cutting")
            self.simulate_action.setToolTip("Simulate Cutting")
            self.simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))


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
