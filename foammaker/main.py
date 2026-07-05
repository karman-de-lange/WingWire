"""Minimal PySide6 GUI for FoamCutter."""
import sys
import math
import time
import json
from pathlib import Path
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from PySide6 import QtWidgets, QtCore, QtGui
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                                   QHBoxLayout, QLabel, QLineEdit, QTextEdit, QFileDialog, QSplitter, QGroupBox, QFormLayout, QStyle, QTabWidget, QInputDialog, QScrollArea, QMessageBox, QCheckBox, QDockWidget, QToolButton, QComboBox, QSizePolicy, QDoubleSpinBox, QSpinBox, QAbstractSpinBox)
from PySide6.QtGui import QAction, QPalette, QColor
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPainter, QPixmap, QFont
import numpy as np
from . import gcodegen
from . import config
from . import plotter
from . import settings_manager
from . import simulation


class CollapsibleSection(QWidget):
    """ImGui-style collapsible section for the options panel."""

    def __init__(self, title: str, expanded: bool = True, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header.setAutoFillBackground(True)
        hpal = header.palette()
        hpal.setColor(QPalette.Window, QColor("#e8e8e8"))
        header.setPalette(hpal)

        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(4, 4, 4, 4)
        header_layout.setSpacing(4)
        self._toggle = QToolButton()
        self._toggle.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self._toggle.setFixedSize(16, 16)
        self._toggle.clicked.connect(self._on_toggle)
        header_layout.addWidget(self._toggle)
        self._title = QLabel(title)
        f = self._title.font()
        f.setBold(True)
        self._title.setFont(f)
        header_layout.addWidget(self._title)
        header_layout.addStretch()
        outer.addWidget(header)

        self._body = QWidget()
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(8, 2, 6, 6)
        self._body_layout.setSpacing(4)
        outer.addWidget(self._body)
        self._expanded = expanded
        self._body.setVisible(expanded)

    def _on_toggle(self):
        self._expanded = not self._expanded
        self._body.setVisible(self._expanded)
        self._toggle.setArrowType(Qt.DownArrow if self._expanded else Qt.RightArrow)
        if self._expanded:
            QTimer.singleShot(0, self._scroll_into_view)

    def _scroll_into_view(self):
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                parent.ensureWidgetVisible(self, 0, 32)
                break
            parent = parent.parentWidget()

    def body_layout(self) -> QVBoxLayout:
        return self._body_layout


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FoamCutter - Professional CNC Wing Generator")
        self.setMinimumSize(config.WINDOW_MIN_WIDTH, config.WINDOW_MIN_HEIGHT)
        self.current_project_path = None
        self.desired_root_points = None
        self.desired_tip_points = None
        self.toolpath_root_points = None
        self.toolpath_tip_points = None

        self._generated_gcode = ""

        self.create_menu_bar()
        self.create_toolbar()
        self.create_ui_tabs()
        self.setup_connections()
        self.setup_layout()
        self.initialize_managers()
        self.initialize_app()

    def _compact_form(self) -> QFormLayout:
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(4)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        form.setLabelAlignment(Qt.AlignLeft)
        return form

    def _pair_row(self, label_a: str, widget_a, label_b: str, widget_b) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(QLabel(label_a))
        layout.addWidget(widget_a, stretch=1)
        layout.addWidget(QLabel(label_b))
        layout.addWidget(widget_b, stretch=1)
        return row

    def _double_spin(
        self,
        value: float,
        *,
        minimum: float = 0.0,
        maximum: float = 10000.0,
        step: float = 1.0,
        decimals: int = 1,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
        spin.setKeyboardTracking(False)
        spin.setRange(minimum, maximum)
        spin.setSingleStep(step)
        spin.setDecimals(decimals)
        spin.setValue(float(value))
        spin.setMinimumHeight(22)
        return spin

    def _int_spin(
        self,
        value: int,
        *,
        minimum: int = 1,
        maximum: int = 10000,
        step: int = 1,
    ) -> QSpinBox:
        spin = QSpinBox()
        spin.setButtonSymbols(QAbstractSpinBox.UpDownArrows)
        spin.setKeyboardTracking(False)
        spin.setRange(minimum, maximum)
        spin.setSingleStep(step)
        spin.setValue(int(value))
        spin.setMinimumHeight(22)
        return spin

    @staticmethod
    def _spin_value_str(spin) -> str:
        if isinstance(spin, QSpinBox):
            return str(spin.value())
        return str(spin.value())

    @staticmethod
    def _set_spin_value(spin, text) -> None:
        try:
            if isinstance(spin, QSpinBox):
                spin.setValue(int(float(text)))
            else:
                spin.setValue(float(text))
        except (TypeError, ValueError):
            pass

    def create_ui_tabs(self):
        self.dat_label = QLabel("Using Clark-Y (default)")
        self.status_label = QLabel("Ready")
        self.status_label.hide()
        self.calc_view = QLabel()
        self.calc_view.setWordWrap(True)

        panel = QWidget()
        panel.setAutoFillBackground(True)
        ppal = panel.palette()
        ppal.setColor(QPalette.Window, QColor("#f4f4f4"))
        panel.setPalette(ppal)

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(4, 4, 4, 4)
        panel_layout.setSpacing(2)

        # --- Airfoil ---
        airfoil_section = CollapsibleSection("Airfoil", expanded=True)
        airfoil_form = self._compact_form()
        self.airfoil_type = QComboBox()
        self.airfoil_type.addItems(["NACA", "File-based"])
        self.airfoil_type.setCurrentText("File-based")
        self.airfoil_type.currentTextChanged.connect(self.on_airfoil_type_changed)
        airfoil_form.addRow("Type", self.airfoil_type)
        self.naca_input = QLineEdit(config.DEFAULT_NACA_CODE)
        self.naca_row = QWidget()
        naca_layout = QHBoxLayout(self.naca_row)
        naca_layout.setContentsMargins(0, 0, 0, 0)
        naca_layout.addWidget(QLabel("NACA"))
        naca_layout.addWidget(self.naca_input)
        self.naca_row.hide()
        airfoil_form.addRow(self.naca_row)
        self.file_input = QLineEdit("")
        self.selected_dat = config.DEFAULT_DAT_FILE
        airfoil_form.addRow("File", self.file_input)
        airfoil_section.body_layout().addLayout(airfoil_form)
        airfoil_section.body_layout().addWidget(self.dat_label)
        panel_layout.addWidget(airfoil_section)

        # --- Cutting ---
        cutting_section = CollapsibleSection("Cutting", expanded=True)
        cutting_form = self._compact_form()
        self.feed_input = self._double_spin(config.DEFAULT_FEEDRATE, minimum=1.0, maximum=5000.0, step=10.0, decimals=0)
        cutting_form.addRow("Feedrate", self.feed_input)
        self.wire_l_input = self._double_spin(config.DEFAULT_WIRE_LENGTH, minimum=1.0, maximum=5000.0, step=10.0, decimals=0)
        cutting_form.addRow("Wire length", self.wire_l_input)
        self.num_points_input = self._int_spin(config.DEFAULT_NUM_POINTS, minimum=10, maximum=500, step=10)
        cutting_form.addRow("Points", self.num_points_input)
        self.kerf_input = self._double_spin(config.DEFAULT_KERF, minimum=0.0, maximum=100.0, step=0.1, decimals=2)
        self.kerf_input.setToolTip("Width of material removed by the hot wire.")
        self.kerf_units = QComboBox()
        self.kerf_units.addItems(["mm", "inches"])
        self.kerf_units.setCurrentText(config.DEFAULT_KERF_UNITS)
        self.kerf_units.setFixedWidth(72)
        kerf_row = QWidget()
        kerf_layout = QHBoxLayout(kerf_row)
        kerf_layout.setContentsMargins(0, 0, 0, 0)
        kerf_layout.addWidget(self.kerf_input, stretch=1)
        kerf_layout.addWidget(self.kerf_units)
        cutting_form.addRow("Kerf", kerf_row)
        self.kerf_enable = QCheckBox("Enable kerf compensation")
        self.kerf_enable.setChecked(True)
        self.kerf_enable.stateChanged.connect(self.on_kerf_enable_changed)
        cutting_form.addRow(self.kerf_enable)
        self.cut_mode_combo = QComboBox()
        self.cut_mode_combo.addItems([
            gcodegen.CUT_MODE_UPPER,
            gcodegen.CUT_MODE_LOWER,
            gcodegen.CUT_MODE_FULL,
        ])
        self.cut_mode_combo.setCurrentText(config.DEFAULT_CUT_MODE)
        self.cut_mode_combo.setToolTip(
            "Upper Only / Lower Only: single hot-wire pass for that surface.\n"
            "Full (closed): single closed contour cut that enters and exits, leaving the core."
        )
        cutting_form.addRow("Cut mode", self.cut_mode_combo)
        cutting_section.body_layout().addLayout(cutting_form)
        panel_layout.addWidget(cutting_section)

        # --- Wing ---
        wing_section = CollapsibleSection("Wing", expanded=True)
        wing_form = self._compact_form()
        self.root_w_input = self._double_spin(config.DEFAULT_ROOT_CHORD, minimum=1.0, maximum=2000.0, step=5.0)
        self.tip_w_input = self._double_spin(config.DEFAULT_TIP_CHORD, minimum=1.0, maximum=2000.0, step=5.0)
        wing_form.addRow("Chord (mm)", self._pair_row("Root", self.root_w_input, "Tip", self.tip_w_input))
        self.root_h_input = self._double_spin(config.DEFAULT_ROOT_THICKNESS_CHANGE, minimum=-90.0, maximum=200.0, step=1.0)
        self.tip_h_input = self._double_spin(config.DEFAULT_TIP_THICKNESS_CHANGE, minimum=-90.0, maximum=200.0, step=1.0)
        wing_form.addRow("Thickness %", self._pair_row("Root", self.root_h_input, "Tip", self.tip_h_input))
        self.length_input = self._double_spin(config.DEFAULT_SPAN_LENGTH, minimum=1.0, maximum=5000.0, step=10.0)
        wing_form.addRow("Span", self.length_input)
        self.washout_input = self._double_spin(config.DEFAULT_TIP_WASHOUT, minimum=-45.0, maximum=45.0, step=0.5)
        wing_form.addRow("Washout °", self.washout_input)
        self.wing_type_combo = QComboBox()
        self.wing_type_combo.addItems(["Right", "Left"])
        self.wing_type_combo.setCurrentText(config.DEFAULT_WING_TYPE)
        wing_form.addRow("Wing side", self.wing_type_combo)
        wing_section.body_layout().addLayout(wing_form)
        panel_layout.addWidget(wing_section)

        # --- Foam block ---
        foam_section = CollapsibleSection("Foam block", expanded=True)
        foam_form = self._compact_form()
        self.foam_width_input = self._double_spin(config.DEFAULT_FOAM_WIDTH, minimum=1.0, maximum=5000.0, step=5.0)
        foam_form.addRow("Width", self.foam_width_input)
        self.foam_height_input = self._double_spin(config.DEFAULT_FOAM_HEIGHT, minimum=1.0, maximum=500.0, step=1.0)
        foam_form.addRow("Height", self.foam_height_input)
        self.foam_depth_input = self._double_spin(config.DEFAULT_FOAM_DEPTH, minimum=1.0, maximum=5000.0, step=10.0)
        foam_form.addRow("Depth", self.foam_depth_input)
        self.slider_separation_input = self._double_spin(config.DEFAULT_SLIDER_SEPARATION, minimum=1.0, maximum=5000.0, step=5.0)
        foam_form.addRow("Slider sep.", self.slider_separation_input)
        self.root_offset_input = self._double_spin(config.DEFAULT_ROOT_OFFSET, minimum=0.0, maximum=5000.0, step=5.0)
        foam_form.addRow("Root offset", self.root_offset_input)
        foam_section.body_layout().addLayout(foam_form)
        panel_layout.addWidget(foam_section)

        # --- Offsets ---
        offsets_section = CollapsibleSection("Offsets", expanded=False)
        offsets_form = self._compact_form()
        self.offset_x_input = self._double_spin(config.DEFAULT_OFFSET_X, minimum=-500.0, maximum=500.0, step=1.0)
        self.offset_y_input = self._double_spin(config.DEFAULT_OFFSET_Y, minimum=-500.0, maximum=500.0, step=1.0)
        offsets_form.addRow("Root X/Y", self._pair_row("X", self.offset_x_input, "Y", self.offset_y_input))
        self.offset_z_input = self._double_spin(config.DEFAULT_OFFSET_Z, minimum=-500.0, maximum=500.0, step=1.0)
        self.offset_a_input = self._double_spin(config.DEFAULT_OFFSET_A, minimum=-500.0, maximum=500.0, step=1.0)
        offsets_form.addRow("Tip Z/A", self._pair_row("Z", self.offset_z_input, "A", self.offset_a_input))
        offsets_section.body_layout().addLayout(offsets_form)
        panel_layout.addWidget(offsets_section)

        # --- Wing features ---
        features_section = CollapsibleSection("Wing features", expanded=False)
        holes_help = QLabel("Holes: span_mm, diameter [, chord%]")
        self.lightning_holes_input = QTextEdit()
        self.lightning_holes_input.setPlaceholderText("25, 10\n50, 15, 40")
        self.lightning_holes_input.setFixedHeight(52)
        spars_help = QLabel("Spars: span%, chord% [, width]")
        self.spars_input = QTextEdit()
        self.spars_input.setPlaceholderText("25, 25\n50, 25, 10")
        self.spars_input.setFixedHeight(52)
        features_section.body_layout().addWidget(holes_help)
        features_section.body_layout().addWidget(self.lightning_holes_input)
        features_section.body_layout().addWidget(spars_help)
        features_section.body_layout().addWidget(self.spars_input)
        panel_layout.addWidget(features_section)

        # --- Calculations (collapsed) ---
        calc_section = CollapsibleSection("Calculations", expanded=False)
        calc_scroll = QScrollArea()
        calc_scroll.setWidget(self.calc_view)
        calc_scroll.setWidgetResizable(True)
        calc_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        calc_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        calc_scroll.setFrameShape(QScrollArea.NoFrame)
        calc_scroll.setMaximumHeight(160)
        calc_section.body_layout().addWidget(calc_scroll)
        panel_layout.addWidget(calc_section)

        panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.options_panel = panel
        for combo in (self.airfoil_type, self.kerf_units, self.cut_mode_combo, self.wing_type_combo):
            self._configure_combo_popup(combo)

    def _configure_combo_popup(self, combo: QComboBox) -> None:
        """Keep dropdown lists readable and above the scroll area."""
        combo.setMaxVisibleItems(10)
        view = combo.view()
        if view is not None:
            popup = view.window()
            popup.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)

    def _initial_plot_layout(self):
        """After the window/docks settle, make the splitter and plots claim all central space."""
        if not hasattr(self, "plot_splitter"):
            return
        try:
            self.plot_splitter.updateGeometry()
            sh = self.plot_splitter.height()
            if sh > 50:
                half = sh // 2
                self.plot_splitter.setSizes([half, sh - half])
        except Exception:
            pass

        if hasattr(self, "plotter"):
            for figure, canvas in (
                (self.root_figure, self.root_canvas),
                (self.tip_figure, self.tip_canvas),
            ):
                if canvas.width() > 20 and canvas.height() > 20:
                    self.plotter.refit_visible_axes(figure)
                    canvas.draw_idle()

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_initial_layout_done", False):
            self._initial_layout_done = True
            # Defer until maximized geometry + dock layout are applied (esp. on macOS).
            QTimer.singleShot(50, self._initial_plot_layout)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "plot_splitter"):
            self._plot_layout_timer.start(80)

    def setup_connections(self):
        # Connect parameter inputs to auto-generate
        for spin in (
            self.feed_input, self.root_w_input, self.root_h_input, self.tip_w_input,
            self.tip_h_input, self.length_input, self.wire_l_input, self.foam_width_input,
            self.foam_height_input, self.foam_depth_input, self.slider_separation_input,
            self.root_offset_input, self.num_points_input, self.kerf_input,
            self.offset_x_input, self.offset_y_input, self.offset_z_input, self.offset_a_input,
            self.washout_input,
        ):
            spin.valueChanged.connect(self.debounce_on_airfoil)
        self.kerf_units.currentTextChanged.connect(self.debounce_on_airfoil)
        self.wing_type_combo.currentTextChanged.connect(self.on_airfoil)
        self.cut_mode_combo.currentTextChanged.connect(self.debounce_on_airfoil)
        self.lightning_holes_input.textChanged.connect(self.debounce_on_airfoil)
        self.spars_input.textChanged.connect(self.debounce_on_airfoil)

        self.gcode_view = QTextEdit()
        self.simulation_view = QTextEdit()
        self.simulation_view.setPlaceholderText("Simulation output will appear here...")

    def setup_layout(self):
        # Central area: root and tip profiles stacked vertically using a splitter so they
        # can truly expand to use most of the available window space. User can drag divider.
        central = QWidget()
        plots_layout = QVBoxLayout(central)
        plots_layout.setContentsMargins(0, 0, 0, 0)
        plots_layout.setSpacing(0)

        # Tiny initial figure so matplotlib does not pin the widget to 1200×400 px.
        self.root_figure = Figure(figsize=(1, 1), dpi=100)
        self.tip_figure = Figure(figsize=(1, 1), dpi=100)
        self.root_canvas = plotter.ExpandingFigureCanvas(self.root_figure)
        self.tip_canvas = plotter.ExpandingFigureCanvas(self.tip_figure)

        def _plot_panel(canvas):
            panel = QWidget()
            panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            layout = QVBoxLayout(panel)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.addWidget(canvas)
            return panel

        self.plot_splitter = QSplitter(Qt.Vertical)
        self.plot_splitter.addWidget(_plot_panel(self.root_canvas))
        self.plot_splitter.addWidget(_plot_panel(self.tip_canvas))
        self.plot_splitter.setStretchFactor(0, 1)
        self.plot_splitter.setStretchFactor(1, 1)
        self.plot_splitter.setHandleWidth(3)
        self.plot_splitter.setChildrenCollapsible(False)
        self.plot_splitter.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        plots_layout.addWidget(self.plot_splitter, stretch=1)
        self.setCentralWidget(central)
        central.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # Right dock: all cutting / wing parameters (scroll when sections expand)
        self.params_scroll = QScrollArea()
        self.params_scroll.setWidget(self.options_panel)
        self.params_scroll.setWidgetResizable(True)
        self.params_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.params_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.params_scroll.setFrameShape(QScrollArea.NoFrame)
        self.params_dock = QDockWidget("Cutting Options", self)
        self.params_dock.setWidget(self.params_scroll)
        self.params_dock.setMinimumWidth(240)
        # No hard maximum so on large screens or when user wants the plots can have even more room.
        # The form inside will stay usable; user can drag the dock sash.
        self.addDockWidget(Qt.RightDockWidgetArea, self.params_dock)

        self.left_widget = QTabWidget()
        self.left_widget.addTab(self.gcode_view, "G-code")
        self.left_widget.addTab(self.simulation_view, "Simulation")
        self.gcode_dock = QDockWidget("G-code / Simulation", self)
        self.gcode_dock.setWidget(self.left_widget)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.gcode_dock)
        self.gcode_dock.hide()

        self.statusBar().showMessage("Ready")

        self.debounce_timer = QTimer()
        self.debounce_timer.setSingleShot(True)
        self.debounce_timer.timeout.connect(self.on_airfoil)

        self._plot_layout_timer = QTimer()
        self._plot_layout_timer.setSingleShot(True)
        self._plot_layout_timer.timeout.connect(self._initial_plot_layout)

    def initialize_managers(self):
        self.simulation_manager = simulation.SimulationManager(
            on_log_update=lambda line: self.simulation_view.append(line),
            on_plot_update=lambda points: self.update_airfoil_views_with_points(points),
            on_simulation_end=self.on_simulation_end,
        )

        self.settings_file = Path.cwd() / "settings.json"
        self.projects_dir = Path.cwd() / "projects"
        self.settings_manager = settings_manager.SettingsManager(self.settings_file, self.projects_dir)

        # Initialize foam dimensions
        self.foam_width = config.DEFAULT_FOAM_WIDTH
        self.foam_height = config.DEFAULT_FOAM_HEIGHT
        self.foam_depth = config.DEFAULT_FOAM_DEPTH

        self.plotter = plotter.AirfoilPlotter(
            self.root_figure, self.root_canvas, self.tip_figure, self.tip_canvas,
            self.foam_width, self.foam_height, self.foam_depth, parent=self,
        )
        self.root_canvas._plotter = self.plotter
        self.tip_canvas._plotter = self.plotter

    def initialize_app(self):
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

    def create_toolbar(self):
        toolbar = self.addToolBar('Actions')
        toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)  # Compact icons

        # 3D Visualize
        visualize_btn = QAction(self)
        visualize_btn.setIcon(self.create_3d_icon())
        visualize_btn.setToolTip('3D Visualize')
        visualize_btn.triggered.connect(self.on_visualize)
        toolbar.addAction(visualize_btn)

        # Save NC
        save_btn = QAction(self)
        save_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        save_btn.setToolTip('Save NC')
        save_btn.triggered.connect(self.on_save)
        toolbar.addAction(save_btn)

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

        view_menu = menubar.addMenu('View')
        self.show_gcode_action = QAction('Show G-code Panel', self)
        self.show_gcode_action.setCheckable(True)
        self.show_gcode_action.setChecked(False)
        self.show_gcode_action.triggered.connect(self.toggle_gcode_panel)
        view_menu.addAction(self.show_gcode_action)
        self.show_params_action = QAction('Show Cutting Options', self)
        self.show_params_action.setCheckable(True)
        self.show_params_action.setChecked(True)
        self.show_params_action.triggered.connect(self.toggle_params_panel)
        view_menu.addAction(self.show_params_action)

        # Actions menu
        actions_menu = menubar.addMenu('Actions')
        visualize_3d_action = QAction('3D Visualize', self)
        visualize_3d_action.setIcon(self.create_3d_icon())
        visualize_3d_action.triggered.connect(self.on_visualize)
        actions_menu.addAction(visualize_3d_action)
        save_nc_action = QAction('Save NC', self)
        save_nc_action.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        save_nc_action.triggered.connect(self.on_save)
        actions_menu.addAction(save_nc_action)
        simulate_action = QAction('Simulate Cutting', self)
        simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        simulate_action.triggered.connect(self.on_simulate)
        actions_menu.addAction(simulate_action)

        # Shapes menu
        shapes_menu = menubar.addMenu('Shapes')
        line_action = QAction('Line', self)
        line_action.triggered.connect(lambda: self.on_generate_shape('line'))
        shapes_menu.addAction(line_action)
        circle_action = QAction('Circle', self)
        circle_action.triggered.connect(lambda: self.on_generate_shape('circle'))
        shapes_menu.addAction(circle_action)
        rect_action = QAction('Rectangle/Square', self)
        rect_action.triggered.connect(lambda: self.on_generate_shape('rectangle'))
        shapes_menu.addAction(rect_action)

    def debounce_on_airfoil(self):
        self.debounce_timer.start(500)

    def toggle_gcode_panel(self, checked: bool):
        self.gcode_dock.setVisible(checked)
        if checked and self._generated_gcode:
            self.gcode_view.setPlainText(self._generated_gcode)

    def toggle_params_panel(self, checked: bool):
        self.params_dock.setVisible(checked)

    def _refresh_main_plots(self):
        """Redraw foam-face plots: workpiece vs slider-compensated carriage toolpath."""
        if self.simulation_manager.state == 'running':
            return
        if self.desired_root_points and self.desired_tip_points:
            self.plotter.plot_foam_face_profiles(
                workpiece_root_points=self.desired_root_points,
                workpiece_tip_points=self.desired_tip_points,
                toolpath_root_points=self.toolpath_root_points,
                toolpath_tip_points=self.toolpath_tip_points,
                wing_type=self.wing_type_combo.currentText(),
            )

    def on_kerf_enable_changed(self, state):
        self.kerf_input.setEnabled(state == 2)  # 2 is checked
        self.kerf_units.setEnabled(state == 2)
        self.debounce_on_airfoil()

    def on_airfoil_type_changed(self, text):
        self.statusBar().showMessage(f"Switched to {text} airfoil type")

        if text == "NACA":
            self.dat_label.setText("")
            self.naca_row.show()
            self.file_input.hide()
            if not getattr(self, "_naca_connected", False):
                self.naca_input.textChanged.connect(self.debounce_on_airfoil)
                self._naca_connected = True
            if hasattr(self, 'browse_action'):
                self.file_input.removeAction(self.browse_action)
            self.selected_dat = None
            self.on_airfoil()
        elif text == "File-based":
            self.selected_dat = self.selected_dat or config.DEFAULT_DAT_FILE
            self.dat_label.setText(f"Using: {Path(self.selected_dat).name}")
            self.naca_row.hide()
            self.file_input.show()
            self.file_input.setText(self.selected_dat)
            if not hasattr(self, 'browse_action'):
                self.browse_action = QAction(self)
                self.browse_action.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
                self.browse_action.triggered.connect(self.on_select_dat)
            self.file_input.addAction(self.browse_action, QLineEdit.TrailingPosition)
            self.on_airfoil()

    def clear_airfoil_views(self):
        """Clear the 2D airfoil profile views."""
        self.update_airfoil_views_with_desired(None, None)

    def update_airfoil_views_with_desired(self, desired_root_points, desired_tip_points):
        """Update the 2D airfoil profile views with desired points (only final foam profile)."""
        if desired_root_points and desired_tip_points:
            self.plotter.plot_desired_airfoil_profiles(desired_root_points, desired_tip_points)
        else:
            self.root_figure.clear()
            self.root_canvas.draw()
            self.tip_figure.clear()
            self.tip_canvas.draw()

    def update_airfoil_views_with_points(self, points):
        """Update plots with incremental G-code moves during simulation."""
        self.plotter.plot_cut_simulation(
            move_points=points,
            workpiece_root_points=self.desired_root_points,
            workpiece_tip_points=self.desired_tip_points,
            wing_type=self.wing_type_combo.currentText(),
            full_root_xlim=getattr(self, 'full_root_xlim', None),
            full_root_ylim=getattr(self, 'full_root_ylim', None),
            full_tip_xlim=getattr(self, 'full_tip_xlim', None),
            full_tip_ylim=getattr(self, 'full_tip_ylim', None),
        )

    def _params(self):
        feed = self.feed_input.value()
        if feed <= 0:
            feed = config.FALLBACK_FEED
        root_w = self.root_w_input.value()
        if root_w <= 0:
            root_w = config.FALLBACK_ROOT_CHORD
        root_h_percent = self.root_h_input.value()
        tip_w = self.tip_w_input.value()
        if tip_w <= 0:
            tip_w = config.FALLBACK_TIP_CHORD
        tip_h_percent = self.tip_h_input.value()
        length = self.length_input.value()
        if length <= 0:
            length = config.FALLBACK_SPAN_LENGTH
        wire_l = self.wire_l_input.value()
        if wire_l <= 0:
            wire_l = config.FALLBACK_WIRE_LENGTH
        foam_width = self.foam_width_input.value()
        if foam_width <= 0:
            foam_width = config.FALLBACK_FOAM_WIDTH
        foam_height = self.foam_height_input.value()
        if foam_height <= 0:
            foam_height = config.FALLBACK_FOAM_HEIGHT
        foam_thickness = foam_height
        foam_depth = self.foam_depth_input.value()
        if foam_depth <= 0:
            foam_depth = config.FALLBACK_FOAM_DEPTH
        slider_separation = self.slider_separation_input.value()
        if slider_separation <= 0:
            slider_separation = config.FALLBACK_SLIDER_SEPARATION
        root_offset = self.root_offset_input.value()
        if root_offset < 0:
            root_offset = config.FALLBACK_ROOT_OFFSET
        num_points = self.num_points_input.value()
        if num_points <= 0:
            num_points = config.FALLBACK_NUM_POINTS
        offset_x = self.offset_x_input.value()
        offset_y = self.offset_y_input.value()
        offset_z = self.offset_z_input.value()
        offset_a = self.offset_a_input.value()
        washout = self.washout_input.value()
        if self.kerf_enable.isChecked():
            kerf = max(0.0, self.kerf_input.value())
            if self.kerf_units.currentText() == "inches":
                kerf *= 25.4
        else:
            kerf = 0.0
        wing_type = self.wing_type_combo.currentText()
        cut_mode = self.cut_mode_combo.currentText()
        lightning_holes = gcodegen.parse_holes_text(self.lightning_holes_input.toPlainText())
        spars = gcodegen.parse_spars_text(self.spars_input.toPlainText())
        if slider_separation > 0 and root_offset >= 0 and foam_depth > 0:
            if not (root_offset == 0 and foam_depth == slider_separation):
                gcodegen.validate_slider_geometry(slider_separation, root_offset, foam_depth)
        return feed, root_w, root_h_percent, tip_w, tip_h_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a, kerf, slider_separation, root_offset, washout, wing_type, cut_mode, lightning_holes, spars

    def on_select_dat(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select Airfoil .dat File", str(Path.cwd()), "DAT files (*.dat);;All files (*)")
        if p:
            self.selected_dat = p
            self.file_input.setText(p)
            self.dat_label.setText(f"Using: {Path(p).name}")
            self.status_label.setText(f"Selected airfoil file: {Path(p).name}")
            # Auto-generate G-code when file is selected
            self.on_airfoil()

    def generate_gcode(self, feed, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a, kerf, airfoil_type, naca_code, dat_path, slider_separation, root_offset, upper=None, lower=None, is_naca=False, washout=0.0, wing_type="Right", cut_mode=config.DEFAULT_CUT_MODE, lightning_holes=None, spars=None):
        if upper is None or lower is None:
            try:
                if naca_code:
                    upper, lower = gcodegen.get_naca_airfoil(naca_code, num_points=num_points)
                    is_naca = True
                elif dat_path:
                    upper, lower = gcodegen.load_airfoil_from_dat(dat_path)
                    is_naca = False
                else:
                    upper, lower = gcodegen.load_airfoil_from_dat(config.DEFAULT_DAT_FILE)
                    is_naca = False
            except Exception as e:
                raise ValueError(f"Failed to load airfoil data: {e}")

        # Calculate original thickness
        original_max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
        original_root_thickness = original_max_t * root_chord
        original_tip_thickness = original_max_t * tip_chord

        # Apply percentage change
        desired_root_thickness = original_root_thickness * (1 + root_percent / 100)
        desired_tip_thickness = original_tip_thickness * (1 + tip_percent / 100)

        # Generate G-code for tapered airfoil wing
        g = gcodegen.tapered_airfoil(root_chord, desired_root_thickness, tip_chord, desired_tip_thickness, length, foam_thickness,
                                             feedrate=feed, wire_length=wire_l,
                                             dat_path=dat_path, naca_code=naca_code, num_points=num_points,
                                             offset_x=offset_x, offset_y=offset_y, offset_z=offset_z, offset_a=offset_a, kerf=kerf,
                                             slider_separation=slider_separation, root_offset=root_offset, foam_depth=foam_depth,
                                             washout=washout, wing_type=wing_type, cut_mode=cut_mode,
                                             lightning_holes=lightning_holes or None, spars=spars or None)
        return g, original_root_thickness, original_tip_thickness, desired_root_thickness, desired_tip_thickness

    def update_calculations(self, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_width, foam_height, foam_depth, airfoil_type, num_points, original_root_thickness, original_tip_thickness, desired_root_thickness, desired_tip_thickness, kerf, slider_separation, root_offset, washout, wing_type, cut_mode, lightning_holes, spars, slider_stats=None):
        # Compute tip_offset and check validity
        tip_offset = slider_separation - root_offset - foam_depth
        warning = ""
        if tip_offset < 0:
            warning = f"\nWARNING: Tip offset is negative ({tip_offset:.1f}mm). Adjust slider separation or offsets."
            QMessageBox.warning(self, "Invalid Configuration", f"Tip offset is negative ({tip_offset:.1f}mm). The foam block depth ({foam_depth}mm) exceeds the available space between sliders ({slider_separation}mm) minus root offset ({root_offset}mm). Please adjust the values.")

        # display calculations
        slider_line = ""
        if slider_stats:
            rs, ts = slider_stats["root"], slider_stats["tip"]
            slider_line = (
                f"\nSlider toolpath vs foam face: "
                f"Root carriage +{rs['chord_pct']:.1f}% chord / +{rs['thickness_pct']:.1f}% thick, "
                f"Tip carriage {ts['chord_pct']:.1f}% chord / {ts['thickness_pct']:.1f}% thick"
            )
        calc_text = f"Root Chord: {root_chord}mm, Original Thickness: {original_root_thickness:.1f}mm, Change: {root_percent:.1f}%, Final: {desired_root_thickness:.1f}mm\n" \
                    f"Tip Chord: {tip_chord}mm, Original Thickness: {original_tip_thickness:.1f}mm, Change: {tip_percent:.1f}%, Final: {desired_tip_thickness:.1f}mm\n" \
                    f"Span: {length}mm, Wire Length: {wire_l}mm, Tip Washout: {washout:.1f}°, Wing Type: {wing_type}, Cut Mode: {cut_mode}\n" \
                    f"Foam Block: {foam_width}x{foam_height}x{foam_depth} mm\n" \
                    f"Machine: Slider Separation: {slider_separation}mm, Root Offset: {root_offset}mm, Tip Offset: {tip_offset:.1f}mm" \
                    f"{slider_line}\n" \
                    f"Features: {len(lightning_holes)} lightning hole(s), {len(spars)} spar slot(s)\n" \
                    f"Airfoil: {airfoil_type}, Points: {num_points}, Kerf: {kerf:.3f}mm{warning}"
        self.calc_view.setText(calc_text)

    def on_airfoil(self):
        try:
            feed, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a, kerf, slider_separation, root_offset, washout, wing_type, cut_mode, lightning_holes, spars = self._params()
        except ValueError as e:
            QMessageBox.warning(self, "Invalid machine geometry", str(e))
            self.statusBar().showMessage(str(e))
            return
        # Store offsets for plotting
        self.offset_x = offset_x
        self.offset_y = offset_y
        self.offset_z = offset_z
        self.offset_a = offset_a
        airfoil_type = self.airfoil_type.currentText()
        naca_code = None
        dat_path = None

        if airfoil_type == "NACA":
            naca_code = self.naca_input.text().strip()
        elif airfoil_type == "File-based":
            dat_path = self.file_input.text().strip() or self.selected_dat

        try:
            # Load airfoil data
            if naca_code:
                upper, lower = gcodegen.get_naca_airfoil(naca_code, num_points=num_points)
                is_naca = True
            elif dat_path:
                upper, lower = gcodegen.load_airfoil_from_dat(dat_path)
                is_naca = False
            else:
                upper, lower = gcodegen.load_airfoil_from_dat(config.DEFAULT_DAT_FILE)
                is_naca = False

            g, original_root_thickness, original_tip_thickness, desired_root_thickness, desired_tip_thickness = self.generate_gcode(
                feed, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a, kerf, airfoil_type, naca_code, dat_path, slider_separation, root_offset, upper, lower, is_naca, washout, wing_type, cut_mode, lightning_holes, spars
            )

            self._generated_gcode = g
            if self.gcode_dock.isVisible():
                self.gcode_view.setPlainText(g)
            self.foam_width = foam_width
            self.foam_height = foam_height
            self.foam_depth = foam_depth
            self.plotter.update_foam_dims(foam_width, foam_height, foam_depth)
            self.plotter.update_machine_dims(slider_separation, root_offset)

            desired_root_points, desired_tip_points = gcodegen.prepare_display_profiles(
                root_chord, desired_root_thickness, tip_chord, desired_tip_thickness, foam_height,
                dat_path=dat_path, naca_code=naca_code if airfoil_type == "NACA" else None,
                num_points=num_points, offset_x=offset_x, offset_y=offset_y,
                offset_z=offset_z, offset_a=offset_a,
                washout=washout, wing_type=wing_type,
                cut_mode=cut_mode, upper=upper, lower=lower,
            )
            toolpath_root_points, toolpath_tip_points = gcodegen.prepare_toolpath_profiles(
                root_chord, desired_root_thickness, tip_chord, desired_tip_thickness, foam_height,
                dat_path=dat_path, naca_code=naca_code if airfoil_type == "NACA" else None,
                num_points=num_points, offset_x=offset_x, offset_y=offset_y,
                offset_z=offset_z, offset_a=offset_a,
                slider_separation=slider_separation, root_offset=root_offset,
                foam_depth=foam_depth, washout=washout, wing_type=wing_type,
                cut_mode=cut_mode, upper=upper, lower=lower, kerf=kerf,
            )
            slider_stats = gcodegen.slider_compensation_stats(
                desired_root_points, desired_tip_points,
                toolpath_root_points, toolpath_tip_points,
            )
            self.update_calculations(root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_width, foam_height, foam_depth, airfoil_type, num_points, original_root_thickness, original_tip_thickness, desired_root_thickness, desired_tip_thickness, kerf, slider_separation, root_offset, washout, wing_type, cut_mode, lightning_holes, spars, slider_stats)

            self.desired_root_points = desired_root_points
            self.desired_tip_points = desired_tip_points
            self.toolpath_root_points = toolpath_root_points
            self.toolpath_tip_points = toolpath_tip_points

            self.status_label.setText("G-code generated successfully")
            self.statusBar().showMessage("G-code generated successfully")
            if self.simulation_manager.state != 'running':
                self._refresh_main_plots()
            self.save_settings()
            if self.settings_manager.get_current_project_path():
                self.save_current_project()
        except ValueError as e:
            QMessageBox.warning(self, "G-code generation failed", str(e))
            self.statusBar().showMessage(str(e))
        except Exception as e:
            QMessageBox.critical(self, "G-code generation failed", str(e))
            self.statusBar().showMessage(str(e))


    def on_save(self):
        text = self._generated_gcode or self.gcode_view.toPlainText()
        if not text:
            return
        p, _ = QFileDialog.getSaveFileName(self, "Save NC", str(Path.cwd() / "output.nc"), "NC files (*.nc);;Text files (*.txt)")
        if p:
            try:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
                self.status_label.setText(f"G-code saved to {Path(p).name}")
            except Exception as e:
                QMessageBox.critical(self, "Save Error", f"Failed to save G-code to {p}: {e}")

    def on_simulate(self):
        if self.simulation_manager.state == 'running':
            self.simulation_manager.stop_simulation()
            self.status_label.setText("Simulation stopped")
            return

        try:
            feed, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a, kerf, slider_separation, root_offset, washout, wing_type, *_ = self._params()
            gcode_text = (self._generated_gcode or self.gcode_view.toPlainText()).strip()
            if not gcode_text:
                QMessageBox.warning(self, "Simulation Error", "No G-code to simulate")
                return

            self.gcode_dock.show()
            self.show_gcode_action.setChecked(True)
            self.gcode_view.setPlainText(gcode_text)
            self.simulation_view.clear()
            self.update_airfoil_views_with_points([])

            scale = config.SIM_SCALE
            self.simulation_manager.start_simulation(gcode_text, scale, foam_width, foam_height)

            self.full_root_xlim = self.simulation_manager.full_root_xlim
            self.full_root_ylim = self.simulation_manager.full_root_ylim
            self.full_tip_xlim = self.simulation_manager.full_tip_xlim
            self.full_tip_ylim = self.simulation_manager.full_tip_ylim

            self.simulate_action.setToolTip("Stop Simulation")
            self.simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPause))
            self.status_label.setText("Simulation started")
            self.statusBar().showMessage("Simulation running…")
            self.left_widget.setCurrentIndex(1)
        except ValueError as e:
            QMessageBox.warning(self, "Simulation Error", str(e))
        except Exception as e:
            QMessageBox.critical(self, "Simulation Error", f"Failed to start simulation: {e}")

    def on_simulation_end(self):
        self.simulate_action.setToolTip("Simulate Cutting")
        self.simulate_action.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.status_label.setText("Simulation completed")
        self.statusBar().showMessage("Simulation completed")
        self._refresh_main_plots()

    def on_visualize(self):
        try:
            feed, root_chord, root_percent, tip_chord, tip_percent, length, wire_l, foam_thickness, foam_width, foam_height, foam_depth, num_points, offset_x, offset_y, offset_z, offset_a, kerf, slider_separation, root_offset, washout, wing_type, *_ = self._params()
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
                upper, lower = gcodegen.load_airfoil_from_dat(config.DEFAULT_DAT_FILE)

            # Calculate original thickness
            original_max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
            original_root_thickness = original_max_t * root_chord
            original_tip_thickness = original_max_t * tip_chord

            # Apply percentage change
            desired_root_thickness = original_root_thickness * (1 + root_percent / 100)
            desired_tip_thickness = original_tip_thickness * (1 + tip_percent / 100)
                
            root_points = gcodegen.get_airfoil_points(root_chord, desired_root_thickness, upper, lower)
            tip_points = gcodegen.get_airfoil_points(tip_chord, desired_tip_thickness, upper, lower)
            # Apply washout to tip points
            if washout != 0:
                import math
                theta = math.radians(-washout)
                cx = tip_chord
                cy = 0
                tip_points = [(cx + (x - cx) * math.cos(theta) - (y - cy) * math.sin(theta),
                               cy + (x - cx) * math.sin(theta) + (y - cy) * math.cos(theta)) for x, y in tip_points]

            # Swap for Right so that Left and Right have opposite span directions in 3D
            # (inboard at opposite ends of the Y axis). This prevents left/right from appearing swopped.
            if wing_type == "Right":
                root_points, tip_points = tip_points, root_points
                root_chord, tip_chord = tip_chord, root_chord

            if not root_points or not tip_points:
                QMessageBox.warning(self, "Visualization Error", "No valid airfoil points to visualize")
                return
            profile_name = f"NACA {naca_code}" if naca_code else (Path(self.selected_dat).stem if self.selected_dat else "Clark-Y")
            profile_name = f"{profile_name} ({wing_type})"
            self.plotter.plot_3d_wing_surface(root_points, tip_points, root_chord, tip_chord, length, profile_name)
            self.status_label.setText("3D wing visualization opened")
        except Exception as e:
            QMessageBox.critical(self, "Visualization Error", f"Failed to create 3D wing visualization: {e}")

    def save_settings(self):
        """Save current settings to settings.json"""
        try:
            settings = {
                "airfoil_type": self.airfoil_type.currentText(),
                "naca_code": self.naca_input.text(),
                "selected_dat": self.selected_dat or "",
                "feedrate": self._spin_value_str(self.feed_input),
                "wire_length": self._spin_value_str(self.wire_l_input),
                "root_chord": self._spin_value_str(self.root_w_input),
                "tip_chord": self._spin_value_str(self.tip_w_input),
                "root_thickness_change": self._spin_value_str(self.root_h_input),
                "tip_thickness_change": self._spin_value_str(self.tip_h_input),
                "span_length": self._spin_value_str(self.length_input),
                "num_points": self._spin_value_str(self.num_points_input),
                "foam_width": self._spin_value_str(self.foam_width_input),
                "foam_height": self._spin_value_str(self.foam_height_input),
                "foam_depth": self._spin_value_str(self.foam_depth_input),
                "offset_x": self._spin_value_str(self.offset_x_input),
                "offset_y": self._spin_value_str(self.offset_y_input),
                "offset_z": self._spin_value_str(self.offset_z_input),
                "offset_a": self._spin_value_str(self.offset_a_input),
                "kerf": self._spin_value_str(self.kerf_input),
                "kerf_units": self.kerf_units.currentText(),
                "kerf_enable": self.kerf_enable.isChecked(),
                "slider_separation": self._spin_value_str(self.slider_separation_input),
                "root_offset": self._spin_value_str(self.root_offset_input),
                "washout": self._spin_value_str(self.washout_input),
                "wing_type": self.wing_type_combo.currentText(),
                "cut_mode": self.cut_mode_combo.currentText(),
                "lightning_holes": self.lightning_holes_input.toPlainText(),
                "spars": self.spars_input.toPlainText(),
                "current_project_path": self.settings_manager.get_current_project_path() or ""
            }
            self.settings_manager.save_settings(settings)
            self.status_label.setText("Settings saved")
        except Exception as e:
            self.status_label.setText(f"Error saving settings: {e}")

    def load_settings(self):
        """Load settings from settings.json"""
        try:
            settings = self.settings_manager.load_settings()
            # Apply settings to UI
            self.airfoil_type.setCurrentText(settings.get("airfoil_type", "File-based"))
            self.naca_input.setText(settings.get("naca_code", config.DEFAULT_NACA_CODE))
            self.selected_dat = settings.get("selected_dat", config.DEFAULT_DAT_FILE)
            self._set_spin_value(self.feed_input, settings.get("feedrate", str(config.DEFAULT_FEEDRATE)))
            self._set_spin_value(self.wire_l_input, settings.get("wire_length", str(config.DEFAULT_WIRE_LENGTH)))
            self._set_spin_value(self.root_w_input, settings.get("root_chord", str(config.DEFAULT_ROOT_CHORD)))
            self._set_spin_value(self.tip_w_input, settings.get("tip_chord", str(config.DEFAULT_TIP_CHORD)))
            self._set_spin_value(self.root_h_input, settings.get("root_thickness_change", str(config.DEFAULT_ROOT_THICKNESS_CHANGE)))
            self._set_spin_value(self.tip_h_input, settings.get("tip_thickness_change", str(config.DEFAULT_TIP_THICKNESS_CHANGE)))
            self._set_spin_value(self.length_input, settings.get("span_length", str(config.DEFAULT_SPAN_LENGTH)))
            self._set_spin_value(self.num_points_input, settings.get("num_points", str(config.DEFAULT_NUM_POINTS)))
            self._set_spin_value(self.foam_width_input, settings.get("foam_width", str(config.DEFAULT_FOAM_WIDTH)))
            self._set_spin_value(self.foam_height_input, settings.get("foam_height", str(config.DEFAULT_FOAM_HEIGHT)))
            self._set_spin_value(self.foam_depth_input, settings.get("foam_depth", str(config.DEFAULT_FOAM_DEPTH)))
            self._set_spin_value(self.offset_x_input, settings.get("offset_x", str(config.DEFAULT_OFFSET_X)))
            self._set_spin_value(self.offset_y_input, settings.get("offset_y", str(config.DEFAULT_OFFSET_Y)))
            self._set_spin_value(self.offset_z_input, settings.get("offset_z", str(config.DEFAULT_OFFSET_Z)))
            self._set_spin_value(self.offset_a_input, settings.get("offset_a", str(config.DEFAULT_OFFSET_A)))
            self._set_spin_value(self.kerf_input, settings.get("kerf", str(config.DEFAULT_KERF)))
            self.kerf_units.setCurrentText(settings.get("kerf_units", config.DEFAULT_KERF_UNITS))
            self.kerf_enable.setChecked(settings.get("kerf_enable", True))
            self._set_spin_value(self.slider_separation_input, settings.get("slider_separation", str(config.DEFAULT_SLIDER_SEPARATION)))
            self._set_spin_value(self.root_offset_input, settings.get("root_offset", str(config.DEFAULT_ROOT_OFFSET)))
            self._set_spin_value(self.washout_input, settings.get("washout", str(config.DEFAULT_TIP_WASHOUT)))
            self.wing_type_combo.setCurrentText(settings.get("wing_type", config.DEFAULT_WING_TYPE))
            self.cut_mode_combo.setCurrentText(settings.get("cut_mode", config.DEFAULT_CUT_MODE))
            self.lightning_holes_input.setPlainText(settings.get("lightning_holes", ""))
            self.spars_input.setPlainText(settings.get("spars", ""))
            # Update airfoil type to refresh UI
            self.on_airfoil_type_changed(self.airfoil_type.currentText())
            # Load current project if exists
            current_project_path = self.settings_manager.get_current_project_path()
            self.current_project_path = current_project_path
            if current_project_path:
                self.load_project_from_path(current_project_path)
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
            self.naca_input.setText(settings.get("naca_code", config.DEFAULT_NACA_CODE))
            self.selected_dat = settings.get("selected_dat", config.DEFAULT_DAT_FILE)
            self._set_spin_value(self.feed_input, settings.get("feedrate", str(config.DEFAULT_FEEDRATE)))
            self._set_spin_value(self.wire_l_input, settings.get("wire_length", str(config.DEFAULT_WIRE_LENGTH)))
            self._set_spin_value(self.root_w_input, settings.get("root_chord", str(config.DEFAULT_ROOT_CHORD)))
            self._set_spin_value(self.tip_w_input, settings.get("tip_chord", str(config.DEFAULT_TIP_CHORD)))
            self._set_spin_value(self.root_h_input, settings.get("root_thickness_change", str(config.DEFAULT_ROOT_THICKNESS_CHANGE)))
            self._set_spin_value(self.tip_h_input, settings.get("tip_thickness_change", str(config.DEFAULT_TIP_THICKNESS_CHANGE)))
            self._set_spin_value(self.length_input, settings.get("span_length", str(config.DEFAULT_SPAN_LENGTH)))
            self._set_spin_value(self.num_points_input, settings.get("num_points", str(config.DEFAULT_NUM_POINTS)))
            self._set_spin_value(self.foam_width_input, settings.get("foam_width", str(config.DEFAULT_FOAM_WIDTH)))
            self._set_spin_value(self.foam_height_input, settings.get("foam_height", str(config.DEFAULT_FOAM_HEIGHT)))
            self._set_spin_value(self.foam_depth_input, settings.get("foam_depth", str(config.DEFAULT_FOAM_DEPTH)))
            self._set_spin_value(self.offset_x_input, settings.get("offset_x", str(config.DEFAULT_OFFSET_X)))
            self._set_spin_value(self.offset_y_input, settings.get("offset_y", str(config.DEFAULT_OFFSET_Y)))
            self._set_spin_value(self.offset_z_input, settings.get("offset_z", str(config.DEFAULT_OFFSET_Z)))
            self._set_spin_value(self.offset_a_input, settings.get("offset_a", str(config.DEFAULT_OFFSET_A)))
            self._set_spin_value(self.slider_separation_input, settings.get("slider_separation", str(config.DEFAULT_SLIDER_SEPARATION)))
            self._set_spin_value(self.root_offset_input, settings.get("root_offset", str(config.DEFAULT_ROOT_OFFSET)))
            self._set_spin_value(self.washout_input, settings.get("washout", str(config.DEFAULT_TIP_WASHOUT)))
            self.wing_type_combo.setCurrentText(settings.get("wing_type", config.DEFAULT_WING_TYPE))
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
            current_path = self.settings_manager.get_current_project_path()
            if not current_path:
                raise Exception("No current project set")
            project_name = Path(current_path).stem
            settings = {
                "airfoil_type": self.airfoil_type.currentText(),
                "naca_code": self.naca_input.text(),
                "selected_dat": self.selected_dat or "",
                "feedrate": self._spin_value_str(self.feed_input),
                "wire_length": self._spin_value_str(self.wire_l_input),
                "root_chord": self._spin_value_str(self.root_w_input),
                "tip_chord": self._spin_value_str(self.tip_w_input),
                "root_thickness_change": self._spin_value_str(self.root_h_input),
                "tip_thickness_change": self._spin_value_str(self.tip_h_input),
                "span_length": self._spin_value_str(self.length_input),
                "num_points": self._spin_value_str(self.num_points_input),
                "foam_width": self._spin_value_str(self.foam_width_input),
                "foam_height": self._spin_value_str(self.foam_height_input),
                "foam_depth": self._spin_value_str(self.foam_depth_input),
                "offset_x": self._spin_value_str(self.offset_x_input),
                "offset_y": self._spin_value_str(self.offset_y_input),
                "offset_z": self._spin_value_str(self.offset_z_input),
                "offset_a": self._spin_value_str(self.offset_a_input),
                "kerf": self._spin_value_str(self.kerf_input),
                "kerf_units": self.kerf_units.currentText(),
                "kerf_enable": self.kerf_enable.isChecked(),
                "slider_separation": self._spin_value_str(self.slider_separation_input),
                "root_offset": self._spin_value_str(self.root_offset_input),
                "washout": self._spin_value_str(self.washout_input),
                "wing_type": self.wing_type_combo.currentText(),
                "cut_mode": self.cut_mode_combo.currentText(),
                "lightning_holes": self.lightning_holes_input.toPlainText(),
                "spars": self.spars_input.toPlainText(),
            }
            self.settings_manager.save_project(settings, project_name)
            self.current_project_path = current_path
            self.status_label.setText(f"Project saved to {project_name}")
        except Exception as e:
            self.status_label.setText(f"Error saving project: {e}")

    def save_project_as(self):
        """Save current settings as a new project"""
        path, _ = QFileDialog.getSaveFileName(self, "Save Project As", str(self.settings_manager.projects_dir), "Project files (*.json);;All files (*)")
        if not path:
            return
        try:
            project_name = Path(path).stem
            settings = {
                "airfoil_type": self.airfoil_type.currentText(),
                "naca_code": self.naca_input.text(),
                "selected_dat": self.selected_dat or "",
                "feedrate": self._spin_value_str(self.feed_input),
                "wire_length": self._spin_value_str(self.wire_l_input),
                "root_chord": self._spin_value_str(self.root_w_input),
                "tip_chord": self._spin_value_str(self.tip_w_input),
                "root_thickness_change": self._spin_value_str(self.root_h_input),
                "tip_thickness_change": self._spin_value_str(self.tip_h_input),
                "span_length": self._spin_value_str(self.length_input),
                "num_points": self._spin_value_str(self.num_points_input),
                "foam_width": self._spin_value_str(self.foam_width_input),
                "foam_height": self._spin_value_str(self.foam_height_input),
                "foam_depth": self._spin_value_str(self.foam_depth_input),
                "offset_x": self._spin_value_str(self.offset_x_input),
                "offset_y": self._spin_value_str(self.offset_y_input),
                "offset_z": self._spin_value_str(self.offset_z_input),
                "offset_a": self._spin_value_str(self.offset_a_input),
                "kerf": self._spin_value_str(self.kerf_input),
                "kerf_units": self.kerf_units.currentText(),
                "kerf_enable": self.kerf_enable.isChecked(),
                "slider_separation": self._spin_value_str(self.slider_separation_input),
                "root_offset": self._spin_value_str(self.root_offset_input),
                "washout": self._spin_value_str(self.washout_input),
                "wing_type": self.wing_type_combo.currentText(),
                "cut_mode": self.cut_mode_combo.currentText(),
                "lightning_holes": self.lightning_holes_input.toPlainText(),
                "spars": self.spars_input.toPlainText(),
            }
            self.settings_manager.save_project(settings, project_name)
            self.status_label.setText(f"Project saved to {project_name}")
        except Exception as e:
            self.status_label.setText(f"Error saving project: {e}")

    def load_project_from_path(self, path):
        """Load project from path without prompting"""
        try:
            self.current_project_path = path
            project_name = Path(path).stem
            settings = self.settings_manager.load_project(project_name)
            # Apply settings
            self.airfoil_type.setCurrentText(settings.get("airfoil_type", "File-based"))
            self.naca_input.setText(settings.get("naca_code", config.DEFAULT_NACA_CODE))
            selected_dat = settings.get("selected_dat", config.DEFAULT_DAT_FILE)
            if selected_dat and Path(selected_dat).exists():
                self.selected_dat = selected_dat
                self.file_input.setText(selected_dat)
                self.dat_label.setText(f"Using: {Path(selected_dat).name}")
            else:
                self.status_label.setText(f"Warning: Airfoil file '{selected_dat}' not found")
                self.selected_dat = config.DEFAULT_DAT_FILE
                self.file_input.setText(config.DEFAULT_DAT_FILE)
                self.dat_label.setText(f"Using: {config.DEFAULT_DAT_FILE} (default)")
            self._set_spin_value(self.feed_input, settings.get("feedrate", str(config.DEFAULT_FEEDRATE)))
            self._set_spin_value(self.wire_l_input, settings.get("wire_length", str(config.DEFAULT_WIRE_LENGTH)))
            self._set_spin_value(self.root_w_input, settings.get("root_chord", str(config.DEFAULT_ROOT_CHORD)))
            self._set_spin_value(self.tip_w_input, settings.get("tip_chord", str(config.DEFAULT_TIP_CHORD)))
            self._set_spin_value(self.root_h_input, settings.get("root_thickness_change", str(config.DEFAULT_ROOT_THICKNESS_CHANGE)))
            self._set_spin_value(self.tip_h_input, settings.get("tip_thickness_change", str(config.DEFAULT_TIP_THICKNESS_CHANGE)))
            self._set_spin_value(self.length_input, settings.get("span_length", str(config.DEFAULT_SPAN_LENGTH)))
            self._set_spin_value(self.num_points_input, settings.get("num_points", str(config.DEFAULT_NUM_POINTS)))
            self._set_spin_value(self.foam_width_input, settings.get("foam_width", str(config.DEFAULT_FOAM_WIDTH)))
            self._set_spin_value(self.foam_height_input, settings.get("foam_height", str(config.DEFAULT_FOAM_HEIGHT)))
            self._set_spin_value(self.foam_depth_input, settings.get("foam_depth", str(config.DEFAULT_FOAM_DEPTH)))
            self._set_spin_value(self.offset_x_input, settings.get("offset_x", str(config.DEFAULT_OFFSET_X)))
            self._set_spin_value(self.offset_y_input, settings.get("offset_y", str(config.DEFAULT_OFFSET_Y)))
            self._set_spin_value(self.offset_z_input, settings.get("offset_z", str(config.DEFAULT_OFFSET_Z)))
            self._set_spin_value(self.offset_a_input, settings.get("offset_a", str(config.DEFAULT_OFFSET_A)))
            self._set_spin_value(self.kerf_input, settings.get("kerf", str(config.DEFAULT_KERF)))
            self.kerf_units.setCurrentText(settings.get("kerf_units", config.DEFAULT_KERF_UNITS))
            self.kerf_enable.setChecked(settings.get("kerf_enable", True))
            self._set_spin_value(self.washout_input, settings.get("washout", str(config.DEFAULT_TIP_WASHOUT)))
            self.wing_type_combo.setCurrentText(settings.get("wing_type", config.DEFAULT_WING_TYPE))
            self.cut_mode_combo.setCurrentText(settings.get("cut_mode", config.DEFAULT_CUT_MODE))
            self.lightning_holes_input.setPlainText(settings.get("lightning_holes", ""))
            self.spars_input.setPlainText(settings.get("spars", ""))
            self._set_spin_value(self.slider_separation_input, settings.get("slider_separation", str(config.DEFAULT_SLIDER_SEPARATION)))
            self._set_spin_value(self.root_offset_input, settings.get("root_offset", str(config.DEFAULT_ROOT_OFFSET)))
            # Update airfoil type and regenerate
            self.on_airfoil_type_changed(self.airfoil_type.currentText())
            self.status_label.setText(f"Project loaded from {project_name}")
        except Exception as e:
            self.status_label.setText(f"Error loading project: {e}")

    def load_project(self):
        """Load a project from file"""
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", str(self.settings_manager.projects_dir), "Project files (*.json);;All files (*)")
        if not path:
            return
        self.load_project_from_path(path)

    def on_generate_shape(self, shape_type):
        """Handle shape generation from menu with improved popup dialogs."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QDialogButtonBox

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Generate {shape_type.title()}")
        dialog.setMinimumWidth(350)
        layout = QVBoxLayout(dialog)

        feed_label = QLabel(f"Feedrate (mm/min):")
        feed_input = QLineEdit(str(self.feed_input.value()))
        layout.addWidget(feed_label)
        layout.addWidget(feed_input)

        kerf_label = QLabel("Kerf Width (mm):")
        kerf_input = QLineEdit(str(self.kerf_input.value()))
        layout.addWidget(kerf_label)
        layout.addWidget(kerf_input)
        
        if shape_type == 'line':
            layout.addWidget(QLabel("Line Length (mm):"))
            length_input = QLineEdit("100")
            layout.addWidget(length_input)
            button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            button_box.accepted.connect(dialog.accept)
            button_box.rejected.connect(dialog.reject)
            layout.addWidget(button_box)
            
            if dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    feed = float(feed_input.text())
                    kerf = float(kerf_input.text())
                    length = float(length_input.text())
                    self.generate_line_gcode(length, feed, kerf)
                except ValueError:
                    self.status_label.setText("Invalid length, feedrate, or kerf value")
                    
        elif shape_type == 'circle':
            layout.addWidget(QLabel("Circle Diameter (mm):"))
            diameter_input = QLineEdit("100")
            layout.addWidget(diameter_input)
            button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            button_box.accepted.connect(dialog.accept)
            button_box.rejected.connect(dialog.reject)
            layout.addWidget(button_box)
            
            if dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    feed = float(feed_input.text())
                    kerf = float(kerf_input.text())
                    diameter = float(diameter_input.text())
                    self.generate_circle_gcode(diameter, feed, kerf)
                except ValueError:
                    self.status_label.setText("Invalid diameter, feedrate, or kerf value")
                    
        elif shape_type == 'rectangle':
            layout.addWidget(QLabel("Width (mm):"))
            width_input = QLineEdit("100")
            layout.addWidget(width_input)
            layout.addWidget(QLabel("Height (mm):"))
            height_input = QLineEdit("50")
            layout.addWidget(height_input)
            button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            button_box.accepted.connect(dialog.accept)
            button_box.rejected.connect(dialog.reject)
            layout.addWidget(button_box)
            
            if dialog.exec() == QDialog.DialogCode.Accepted:
                try:
                    feed = float(feed_input.text())
                    kerf = float(kerf_input.text())
                    width = float(width_input.text())
                    height = float(height_input.text())
                    self.generate_rectangle_gcode(width, height, feed, kerf)
                except ValueError:
                    self.status_label.setText("Invalid dimensions, feedrate, or kerf")

    def generate_line_gcode(self, length, feedrate, kerf):
        """Generate G-code for straight line of given length."""
        from . import gcodegen
        gcode = gcodegen.line(length, feedrate=feedrate, kerf=kerf)
        self._generated_gcode = gcode
        if self.gcode_dock.isVisible():
            self.gcode_view.setPlainText(gcode)
        self.status_label.setText(f"Line G-code generated (length: {length}mm, feed: {feedrate}mm/min, kerf: {kerf}mm)")
        self.clear_airfoil_views()

    def generate_circle_gcode(self, diameter, feedrate, kerf):
        """Generate G-code for circle of given diameter."""
        from . import gcodegen
        gcode = gcodegen.circle(diameter, feedrate=feedrate, kerf=kerf)
        self._generated_gcode = gcode
        if self.gcode_dock.isVisible():
            self.gcode_view.setPlainText(gcode)
        self.status_label.setText(f"Circle G-code generated (diameter: {diameter}mm, feed: {feedrate}mm/min, kerf: {kerf}mm)")
        self.clear_airfoil_views()

    def generate_rectangle_gcode(self, width, height, feedrate, kerf):
        """Generate G-code for rectangle of given dimensions."""
        from . import gcodegen
        gcode = gcodegen.rectangle(width, height, feedrate=feedrate, kerf=kerf)
        self._generated_gcode = gcode
        if self.gcode_dock.isVisible():
            self.gcode_view.setPlainText(gcode)
        self.status_label.setText(f"Rectangle G-code generated ({width}x{height}mm, feed: {feedrate}mm/min, kerf: {kerf}mm)")
        self.clear_airfoil_views()


def main():
    # Set application identity *before* creating QApplication.
    # This helps macOS show "FoamCutter" instead of "Python" in the menu bar
    # and App Switcher (especially when running via `python`).
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.setApplicationName("FoamCutter")
    QCoreApplication.setApplicationDisplayName("FoamCutter")
    QCoreApplication.setOrganizationName("FoamCutter")

    # macOS-specific: try to override the process name shown in menu bar / cmd-tab
    try:
        import ctypes
        ctypes.CDLL(None).setprogname(b"FoamCutter")
    except Exception:
        pass

    app = QApplication(sys.argv)
    # Also set on the instance (good for other platforms + consistency)
    app.setApplicationName("FoamCutter")
    app.setApplicationDisplayName("FoamCutter")
    app.setOrganizationName("FoamCutter")

    # Force light appearance (removes macOS dark mode / dark theme)
    app.setStyle("Fusion")

    pal = QPalette()
    pal.setColor(QPalette.Window, QColor("#f4f4f4"))
    pal.setColor(QPalette.WindowText, QColor("#1a1a1a"))
    pal.setColor(QPalette.Base, QColor("#ffffff"))
    pal.setColor(QPalette.AlternateBase, QColor("#f0f0f0"))
    pal.setColor(QPalette.ToolTipBase, QColor("#ffffdc"))
    pal.setColor(QPalette.ToolTipText, QColor("#1a1a1a"))
    pal.setColor(QPalette.Text, QColor("#1a1a1a"))
    pal.setColor(QPalette.Button, QColor("#e8e8e8"))
    pal.setColor(QPalette.ButtonText, QColor("#1a1a1a"))
    pal.setColor(QPalette.BrightText, QColor("#ffffff"))
    pal.setColor(QPalette.Highlight, QColor("#2d7dd2"))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    app.setPalette(pal)

    # Minimal extra for dock title bars (keeps them light)
    app.setStyleSheet("""
        QDockWidget::title {
            background: #e0e0e0;
            padding: 3px;
        }
    """)

    w = MainWindow()
    w.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
