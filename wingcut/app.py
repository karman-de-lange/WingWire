"""Small window: wing numbers, the cut you want, and the two foam faces."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME
from .draw import draw_cnc_path, draw_face, draw_machine_3d, set_equal_scale
from .history import EditHistory, redo_title, restored_text, undo_title
from .model import MODE_BOTTOM, MODE_CORE, MODE_LABELS, MODE_TOP, JobSpec
from .plan import plan_job
from .projects import ProjectDocument, dump_project, load_document, project_files

SETTINGS_PATH = Path(__file__).resolve().parents[1] / "wingcut_settings.json"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 820)
        self._loading = True
        self._plan = None
        self._ax3d = None
        self._view_elev = None
        self._view_azim = None
        self._view_zoom = 1.0
        self._syncing_scale = False
        self._project_path: str | None = None
        self._history = EditHistory()
        self._build()
        self._load_settings()
        self._fill_projects()
        self._title()
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._rebuild)
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(self._commit_gesture)
        self._connect()
        self._rebuild()
        self._history.reset(self._capture())
        self._undo_timer.stop()
        self._refresh_undo_actions()

    def _build(self) -> None:
        self.source = QComboBox()
        self.source.addItem("NACA 4-digit", "naca")
        self.source.addItem("Airfoil file", "file")
        self.naca = QLineEdit("2412")
        self.naca.setMaximumWidth(80)
        self.dat_path = QLineEdit()
        self.dat_path.setPlaceholderText("clark_y.dat, Selig or Lednicer")
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse_dat)
        file_row = QWidget()
        file_layout = QHBoxLayout(file_row)
        file_layout.setContentsMargins(0, 0, 0, 0)
        file_layout.addWidget(self.dat_path)
        file_layout.addWidget(browse)
        self.file_row = file_row
        self.points = self._int(80, 8, 400)

        self.root_chord = self._mm(200)
        self.tip_chord = self._mm(150)
        self.side = QComboBox()
        self.side.addItem("Right", "right")
        self.side.addItem("Left", "left")
        self.span = self._mm(600, step=10)
        self.washout = self._mm(0, minimum=-20, maximum=20, step=0.5, decimals=1)
        self.root_thick = self._mm(0, minimum=-50, maximum=100, step=1, decimals=0)
        self.tip_thick = self._mm(0, minimum=-50, maximum=100, step=1, decimals=0)

        self.mode = QComboBox()
        for key, label in MODE_LABELS.items():
            self.mode.addItem(label, key)
        self.mode_help = QLabel()
        self.mode_help.setWordWrap(True)
        self.kerf = self._mm(0.8, maximum=10, step=0.1, decimals=2)
        self.front_gap = self._mm(2.0, maximum=30, step=0.5, decimals=1)
        self.te_margin = self._mm(12, maximum=200, step=1, decimals=0)
        self.le_margin = self._mm(15, maximum=200, step=1, decimals=0)

        self.foam_height = self._mm(50, maximum=400, step=1, decimals=0)
        self.foam_width = self._mm(227, maximum=5000, step=1, decimals=0)
        self.auto_width = QCheckBox("Fit block to the chord")
        self.auto_width.setChecked(True)
        self.tower = self._mm(900, maximum=5000, step=10, decimals=0)
        self.root_offset = self._mm(150, maximum=5000, step=5, decimals=0)
        self.feed = self._mm(200, minimum=1, maximum=5000, step=10, decimals=0)
        self.warmup = self._mm(5, maximum=60, step=1, decimals=0)

        form = QWidget()
        layout = QVBoxLayout(form)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self._project_box())
        layout.addWidget(self._airfoil_box())
        layout.addWidget(self._wing_box())
        layout.addWidget(self._cut_box())
        layout.addWidget(self._machine_box())
        self.save_btn = QPushButton("Save G-code…")
        self.save_btn.clicked.connect(self._save_gcode)
        layout.addWidget(self.save_btn)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form)
        scroll.setMinimumWidth(340)
        scroll.setMaximumWidth(420)

        self.summary = QLabel(" ")
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.view = QComboBox()
        self.view.addItem("Foam faces", "faces")
        self.view.addItem("CNC path", "path")
        self.view.addItem("3D", "3d")
        self.show_travel = QCheckBox("Show travel moves")
        self.show_travel.setToolTip("Dashed lines above the block. The solid line is the feed, which is the cut.")
        view_row = QWidget()
        view_layout = QHBoxLayout(view_row)
        view_layout.setContentsMargins(0, 0, 0, 0)
        view_layout.addWidget(QLabel("View"))
        view_layout.addWidget(self.view)
        view_layout.addWidget(self.show_travel)
        self.zoom_out_btn = QPushButton("−")
        self.zoom_in_btn = QPushButton("+")
        for button, tip in (
            (self.zoom_out_btn, "Zoom out. The scroll wheel does the same."),
            (self.zoom_in_btn, "Zoom in. The scroll wheel does the same."),
        ):
            button.setFixedWidth(28)
            button.setToolTip(tip)
            button.setEnabled(False)
        self.zoom_out_btn.clicked.connect(lambda: self._zoom_3d(1 / 1.25))
        self.zoom_in_btn.clicked.connect(lambda: self._zoom_3d(1.25))
        view_layout.addWidget(self.zoom_out_btn)
        view_layout.addWidget(self.zoom_in_btn)
        view_layout.addStretch(1)
        self.figure = Figure(figsize=(7, 6), dpi=100, facecolor="#f7f6f3")
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)
        toolbar = NavigationToolbar2QT(self.canvas, self)

        def home_and_reset(*args, **kwargs):
            self._view_zoom = 1.0
            NavigationToolbar2QT.home(toolbar, *args, **kwargs)
            self._sync_3d_scale()
            self.canvas.draw_idle()

        toolbar.home = home_and_reset
        home_action = toolbar._actions.get("home")
        if home_action is not None:
            home_action.triggered.disconnect()
            home_action.triggered.connect(home_and_reset)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 8, 8, 8)
        right_layout.addWidget(self.summary)
        right_layout.addWidget(view_row)
        right_layout.addWidget(toolbar)
        right_layout.addWidget(self.canvas, stretch=1)

        splitter = QSplitter()
        splitter.addWidget(scroll)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        self.setCentralWidget(splitter)
        self._build_menu()

        self._style_help(self.mode_help)
        self.kerf.setToolTip("Width of foam the hot wire melts. The wire path shifts by half of this, into the waste.")
        self.front_gap.setToolTip("Clearance between the mold halves ahead of the nose, so clamping the back does not also pinch the front.")
        self.te_margin.setToolTip("Flat foam behind the trailing edge. The two mold halves clamp on this land. The core cut enters here.")
        self.le_margin.setToolTip("Foam ahead of the leading edge. The mold cut runs out through it.")
        self.root_offset.setToolTip("Distance from the root tower to the root face of the block.")
        self.tower.setToolTip("Distance between the root carriage and the tip carriage.")
        self.washout.setToolTip("Tip nose-down angle, rotated about the trailing edge.")
        self.side.setToolTip("Right puts the root chord at the X/Y tower. Left puts the root chord at the A/Z tower. The block stays in the same place.")
        self.root_thick.setToolTip("0 keeps the airfoil's own thickness. 10 makes that face 10% thicker.")
        self.warmup.setToolTip("Seconds to wait after the wire turns on, before the first move. 0 skips the dwell.")

    def _project_box(self) -> QGroupBox:
        box = QGroupBox("Project")
        layout = QVBoxLayout(box)
        self.project = QComboBox()
        self.project.setToolTip("Wings saved in the projects folder, including FlyingWing.")
        layout.addWidget(self.project)
        row = QHBoxLayout()
        open_btn = QPushButton("Open…")
        save_btn = QPushButton("Save")
        save_as_btn = QPushButton("Save As…")
        open_btn.setToolTip("Open a saved wing.")
        save_btn.setToolTip("Save this wing. G-code stays on the button below.")
        save_as_btn.setToolTip("Save this wing under a new name.")
        open_btn.clicked.connect(self._open_project_dialog)
        save_btn.clicked.connect(self._save_project)
        save_as_btn.clicked.connect(self._save_project_as)
        row.addWidget(open_btn)
        row.addWidget(save_btn)
        row.addWidget(save_as_btn)
        layout.addLayout(row)
        edits = QHBoxLayout()
        self.undo_btn = QPushButton("Undo")
        self.redo_btn = QPushButton("Redo")
        self.undo_btn.setToolTip("Put back the number you just changed. ⌘Z does the same.")
        self.redo_btn.setToolTip("Apply that change again. ⇧⌘Z does the same.")
        self.undo_btn.clicked.connect(self._undo)
        self.redo_btn.clicked.connect(self._redo)
        edits.addWidget(self.undo_btn)
        edits.addWidget(self.redo_btn)
        layout.addLayout(edits)
        return box

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        open_action = QAction("Open…", self)
        open_action.setShortcut(QKeySequence.Open)
        open_action.triggered.connect(self._open_project_dialog)
        save_action = QAction("Save", self)
        save_action.setShortcut(QKeySequence.Save)
        save_action.triggered.connect(self._save_project)
        save_as_action = QAction("Save As…", self)
        save_as_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        save_as_action.triggered.connect(self._save_project_as)
        file_menu.addAction(open_action)
        file_menu.addAction(save_action)
        file_menu.addAction(save_as_action)

        edit_menu = self.menuBar().addMenu("Edit")
        self.undo_action = QAction("Undo", self)
        self.undo_action.setShortcut(QKeySequence.Undo)
        self.undo_action.setShortcutContext(Qt.ApplicationShortcut)
        self.undo_action.setMenuRole(QAction.MenuRole.NoRole)
        self.undo_action.triggered.connect(self._undo)
        self.redo_action = QAction("Redo", self)
        self.redo_action.setShortcut(QKeySequence.Redo)
        self.redo_action.setShortcutContext(Qt.ApplicationShortcut)
        self.redo_action.setMenuRole(QAction.MenuRole.NoRole)
        self.redo_action.triggered.connect(self._redo)
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)

    def _airfoil_box(self) -> QGroupBox:
        box = QGroupBox("Airfoil")
        form = QFormLayout(box)
        form.addRow("Source", self.source)
        form.addRow("NACA", self.naca)
        form.addRow("File", self.file_row)
        form.addRow("Points", self.points)
        return box

    def _wing_box(self) -> QGroupBox:
        box = QGroupBox("Wing")
        form = QFormLayout(box)
        form.addRow("Side", self.side)
        form.addRow("Root chord", self.root_chord)
        form.addRow("Tip chord", self.tip_chord)
        form.addRow("Span", self.span)
        form.addRow("Washout °", self.washout)
        form.addRow("Root extra thickness %", self.root_thick)
        form.addRow("Tip extra thickness %", self.tip_thick)
        return box

    def _cut_box(self) -> QGroupBox:
        box = QGroupBox("Cut")
        layout = QVBoxLayout(box)
        job = QFormLayout()
        job.addRow("Job", self.mode)
        layout.addLayout(job)
        layout.addWidget(self.mode_help)
        form = QFormLayout()
        form.addRow("Kerf mm", self.kerf)
        form.addRow("Front gap mm", self.front_gap)
        form.addRow("Back land mm", self.te_margin)
        form.addRow("Front foam mm", self.le_margin)
        layout.addLayout(form)
        return box

    def _machine_box(self) -> QGroupBox:
        box = QGroupBox("Machine")
        form = QFormLayout(box)
        form.addRow("Block height", self.foam_height)
        form.addRow("Block width", self.foam_width)
        form.addRow(self.auto_width)
        form.addRow("Tower separation", self.tower)
        form.addRow("Root offset", self.root_offset)
        form.addRow("Feed mm/min", self.feed)
        form.addRow("Wire warmup s", self.warmup)
        return box

    def _connect(self) -> None:
        self.source.currentIndexChanged.connect(self._on_source)
        self.mode.currentIndexChanged.connect(self._schedule)
        self.side.currentIndexChanged.connect(self._schedule)
        self.view.currentIndexChanged.connect(self._redraw)
        self.show_travel.toggled.connect(self._redraw)
        self.auto_width.toggled.connect(self._on_auto_width)
        self.project.currentIndexChanged.connect(self._on_project_picked)
        self.naca.editingFinished.connect(self._schedule)
        self.dat_path.editingFinished.connect(self._schedule)
        for spin in (
            self.points, self.root_chord, self.tip_chord, self.span, self.washout,
            self.root_thick, self.tip_thick, self.kerf, self.front_gap, self.te_margin,
            self.le_margin, self.foam_height, self.foam_width, self.tower, self.root_offset,
            self.feed, self.warmup,
        ):
            spin.valueChanged.connect(self._schedule)
            spin.installEventFilter(self)
        for widget in (self.source, self.side, self.mode, self.naca, self.dat_path, self.auto_width):
            widget.installEventFilter(self)
        self._on_source()
        self._on_auto_width(self.auto_width.isChecked())

    def eventFilter(self, watched, event) -> bool:
        # Focus moving to another box closes the previous scroll, which is already in the form.
        if event.type() == QEvent.Type.FocusIn and not self._loading and self._history.pending is not None:
            self._commit_gesture()
        return super().eventFilter(watched, event)

    def _schedule(self, *_args) -> None:
        if self._loading:
            return
        self._note_user_edit()
        self._timer.start(60)

    def _note_user_edit(self) -> None:
        self._history.note()
        self._undo_timer.start(700)
        self._refresh_undo_actions()

    def _commit_gesture(self) -> None:
        self._undo_timer.stop()
        if self._history.baseline is None:
            return
        self._history.commit(self._capture())
        self._refresh_undo_actions()

    def _capture(self) -> dict:
        return {
            "project_path": self._project_path,
            "source": self.source.currentData(),
            "naca": self.naca.text().strip(),
            "dat_path": self.dat_path.text().strip(),
            "points": self.points.value(),
            "side": self.side.currentData(),
            "root_chord": self.root_chord.value(),
            "tip_chord": self.tip_chord.value(),
            "span": self.span.value(),
            "washout": self.washout.value(),
            "root_thick": self.root_thick.value(),
            "tip_thick": self.tip_thick.value(),
            "mode": self.mode.currentData(),
            "kerf": self.kerf.value(),
            "front_gap": self.front_gap.value(),
            "te_margin": self.te_margin.value(),
            "le_margin": self.le_margin.value(),
            "foam_height": self.foam_height.value(),
            "foam_width": self.foam_width.value(),
            "auto_width": self.auto_width.isChecked(),
            "tower": self.tower.value(),
            "root_offset": self.root_offset.value(),
            "feed": self.feed.value(),
            "warmup": self.warmup.value(),
        }

    def _undo(self) -> None:
        focus = QApplication.focusWidget()
        if focus in (self.naca, self.dat_path) and focus.isUndoAvailable():
            focus.undo()
            return
        self._undo_timer.stop()
        current = self._capture()
        pair = self._history.undo_pair(current)
        state = self._history.undo(current)
        if state is None:
            self._refresh_undo_actions()
            return
        self._restore(state)
        if pair is not None:
            self.statusBar().showMessage(restored_text(pair[0], pair[1]), 6000)
        self._refresh_undo_actions()

    def _redo(self) -> None:
        focus = QApplication.focusWidget()
        if focus in (self.naca, self.dat_path) and focus.isRedoAvailable():
            focus.redo()
            return
        self._undo_timer.stop()
        current = self._capture()
        state = self._history.redo(current)
        if state is None:
            self._refresh_undo_actions()
            return
        self._restore(state)
        self.statusBar().showMessage(restored_text(state, current), 6000)
        self._refresh_undo_actions()

    def _restore(self, state: dict) -> None:
        self._loading = True
        self._project_path = state.get("project_path")
        self._set_combo(self.source, state["source"])
        self.naca.setText(state["naca"])
        self.dat_path.setText(state["dat_path"])
        self.points.setValue(state["points"])
        self._set_combo(self.side, state["side"])
        self.root_chord.setValue(state["root_chord"])
        self.tip_chord.setValue(state["tip_chord"])
        self.span.setValue(state["span"])
        self.washout.setValue(state["washout"])
        self.root_thick.setValue(state["root_thick"])
        self.tip_thick.setValue(state["tip_thick"])
        self._set_combo(self.mode, state["mode"])
        self.kerf.setValue(state["kerf"])
        self.front_gap.setValue(state["front_gap"])
        self.te_margin.setValue(state["te_margin"])
        self.le_margin.setValue(state["le_margin"])
        self.foam_height.setValue(state["foam_height"])
        self.foam_width.setValue(state["foam_width"])
        self.auto_width.setChecked(state["auto_width"])
        self.tower.setValue(state["tower"])
        self.root_offset.setValue(state["root_offset"])
        self.feed.setValue(state["feed"])
        self.warmup.setValue(state["warmup"])
        self._title()
        self._fill_projects()
        self._loading = False
        self._rebuild()

    def _refresh_undo_actions(self) -> None:
        if not hasattr(self, "undo_action"):
            return
        current = self._capture()
        undo = self._history.undo_pair(current)
        redo = self._history.redo_pair(current)
        self.undo_action.setEnabled(undo is not None)
        self.undo_btn.setEnabled(undo is not None)
        self.undo_action.setText("Undo" if undo is None else undo_title(*undo))
        self.redo_action.setEnabled(redo is not None)
        self.redo_btn.setEnabled(redo is not None)
        self.redo_action.setText("Redo" if redo is None else redo_title(*redo))

    def _on_source(self, *_args) -> None:
        is_file = self.source.currentData() == "file"
        self.naca.setEnabled(not is_file)
        self.file_row.setEnabled(is_file)
        self._schedule()

    def _on_auto_width(self, checked: bool) -> None:
        self.foam_width.setEnabled(not checked)
        self.le_margin.setEnabled(checked)
        self._schedule()

    def _browse_dat(self) -> None:
        start = str(Path(self.dat_path.text()).parent) if self.dat_path.text() else str(SETTINGS_PATH.parent)
        path, _ = QFileDialog.getOpenFileName(self, "Airfoil file", start, "Airfoil (*.dat *.DAT);;All files (*)")
        if not path:
            return
        self.dat_path.setText(path)
        self.source.setCurrentIndex(1)
        self._schedule()

    def _spec(self) -> JobSpec:
        return JobSpec(
            source=self.source.currentData(),
            naca=self.naca.text().strip(),
            dat_path=self.dat_path.text().strip(),
            points=self.points.value(),
            root_chord=self.root_chord.value(),
            tip_chord=self.tip_chord.value(),
            side=self.side.currentData(),
            span=self.span.value(),
            washout=self.washout.value(),
            root_thickness_pct=self.root_thick.value(),
            tip_thickness_pct=self.tip_thick.value(),
            mode=self.mode.currentData(),
            kerf=self.kerf.value(),
            front_gap=self.front_gap.value(),
            te_margin=self.te_margin.value(),
            le_margin=self.le_margin.value() if self.auto_width.isChecked() else 0.0,
            foam_height=self.foam_height.value(),
            foam_width=0.0 if self.auto_width.isChecked() else self.foam_width.value(),
            tower_separation=self.tower.value(),
            root_offset=self.root_offset.value(),
            feed=self.feed.value(),
            warmup_s=self.warmup.value(),
        )

    def _rebuild(self) -> None:
        if self._loading:
            return
        spec = self._spec()
        self._plan = plan_job(spec)
        self._save_settings(spec)
        plan = self._plan
        if plan.error:
            self._show_summary(plan.error, warning=True)
            self.save_btn.setEnabled(False)
            self._redraw()
            return
        self.save_btn.setEnabled(True)
        if self.auto_width.isChecked():
            self._loading = True
            self.foam_width.setValue(plan.foam_width)
            self._loading = False
            fitted = self._history.baseline
            if fitted is not None and self._history.pending is None:
                fitted["foam_width"] = self.foam_width.value()
        self._set_mode_help(spec.mode)
        self._redraw()

    def _redraw(self, *_args) -> None:
        if self._loading:
            return
        if self._ax3d is not None:
            self._view_elev = self._ax3d.elev
            self._view_azim = self._ax3d.azim
        self.figure.clear()
        self._ax3d = None
        plan = self._plan
        if plan is None or plan.error or plan.root is None or plan.tip is None:
            self.canvas.draw_idle()
            return
        view = self.view.currentData()
        self.show_travel.setEnabled(view != "faces")
        self.zoom_in_btn.setEnabled(view == "3d")
        self.zoom_out_btn.setEnabled(view == "3d")
        lines = [plan.summary, self._view_caption(view)]
        if plan.warnings:
            lines.append(" ".join(plan.warnings))
        self._show_summary("\n".join(lines), warning=bool(plan.warnings))
        if view == "3d":
            ax = self.figure.add_subplot(111, projection="3d")
            self._ax3d = ax
            draw_machine_3d(ax, plan, show_travel=self.show_travel.isChecked())
            if self._view_elev is not None and self._view_azim is not None:
                ax.view_init(elev=self._view_elev, azim=self._view_azim)
            set_equal_scale(ax, zoom=self._view_zoom)
            ax.callbacks.connect("xlim_changed", self._sync_3d_scale)
            ax.callbacks.connect("ylim_changed", self._sync_3d_scale)
            ax.callbacks.connect("zlim_changed", self._sync_3d_scale)
            self.figure.subplots_adjust(left=0.02, right=0.98, top=0.95, bottom=0.04)
        elif view == "path":
            root_ax = self.figure.add_subplot(2, 1, 1)
            tip_ax = self.figure.add_subplot(2, 1, 2)
            draw_cnc_path(
                root_ax, plan.moves, end="root", show_travel=self.show_travel.isChecked(),
                title="Root carriage cut",
            )
            draw_cnc_path(
                tip_ax, plan.moves, end="tip", show_travel=self.show_travel.isChecked(),
                title="Tip carriage cut",
            )
            self.figure.subplots_adjust(hspace=0.45, left=0.07, right=0.98, top=0.95, bottom=0.08)
        else:
            root_ax = self.figure.add_subplot(2, 1, 1)
            tip_ax = self.figure.add_subplot(2, 1, 2)
            near, far, near_title, far_title = self._tower_faces(plan)
            draw_face(root_ax, near, foam_width=plan.foam_width, foam_height=plan.foam_height, mode=plan.mode, title=near_title)
            draw_face(tip_ax, far, foam_width=plan.foam_width, foam_height=plan.foam_height, mode=plan.mode, title=far_title)
            self.figure.subplots_adjust(hspace=0.45, left=0.06, right=0.98, top=0.95, bottom=0.08)
        self.canvas.draw_idle()
        self._save_settings(self._spec())

    @staticmethod
    def _view_caption(view: str) -> str:
        if view == "path":
            return "Solid line is the feed the CNC runs. Root is X and Y. Tip is A and Z. Nothing else is drawn."
        if view == "3d":
            return "Green is the wing in the block. Orange is the hot wire. Scroll or +/− to zoom. One millimetre stays the same length on every axis."
        return "Green is the foam you keep. Orange is the wire on the foam face. The pale lines on either side of it are the kerf."

    def _on_scroll(self, event) -> None:
        if self.view.currentData() != "3d" or event.inaxes is not self._ax3d:
            return
        if event.button == "up":
            self._zoom_3d(1.15)
        elif event.button == "down":
            self._zoom_3d(1 / 1.15)

    def _zoom_3d(self, factor: float) -> None:
        if self._ax3d is None or self.view.currentData() != "3d":
            return
        self._view_zoom = min(8.0, max(0.5, self._view_zoom * factor))
        self._sync_3d_scale(self._ax3d)
        self.canvas.draw_idle()

    def _sync_3d_scale(self, _ax=None) -> None:
        ax = self._ax3d
        if ax is None or self._syncing_scale:
            return
        self._syncing_scale = True
        try:
            set_equal_scale(ax, zoom=self._view_zoom)
        finally:
            self._syncing_scale = False

    @staticmethod
    def _tower_faces(plan):
        if plan.side == "left":
            return plan.tip, plan.root, "X/Y side — tip", "A/Z side — root"
        return plan.root, plan.tip, "X/Y side — root", "A/Z side — tip"

    def _show_summary(self, text: str, *, warning: bool) -> None:
        self.summary.setText(text)
        self.summary.setStyleSheet("color: #9b2c2c;" if warning else "color: #243039;")

    def _set_mode_help(self, mode: str) -> None:
        if mode == MODE_CORE:
            text = "One closed cut. The core drops out of the block."
        elif mode == MODE_TOP:
            text = "Top mold, blank upside down. The foam you keep is on the bench. Dashed line is the bottom block."
        elif mode == MODE_BOTTOM:
            text = "Bottom mold. The foam you keep is on the bench. Dashed line is the top block."
        else:
            text = ""
        self.mode_help.setText(text)

    def _save_gcode(self) -> None:
        if self._plan is None or not self._plan.gcode:
            return
        mode = self._plan.mode
        path, _ = QFileDialog.getSaveFileName(self, "Save G-code", f"wing_{mode}.nc", "G-code (*.nc *.gcode);;All files (*)")
        if not path:
            return
        try:
            Path(path).write_text(self._plan.gcode)
        except OSError as exc:
            QMessageBox.warning(self, "Save G-code", str(exc))

    def _project_payload(self) -> dict:
        return dump_project(
            self._spec(),
            auto_width=self.auto_width.isChecked(),
            le_margin=self.le_margin.value(),
            view=self.view.currentData(),
            show_travel=self.show_travel.isChecked(),
        )

    def _save_project(self) -> None:
        if not self._project_path:
            self._save_project_as()
            return
        self._write_project(Path(self._project_path))

    def _save_project_as(self) -> None:
        start = self._project_path or str(SETTINGS_PATH.parent / "projects" / "wing.json")
        path, _ = QFileDialog.getSaveFileName(self, "Save Project As", start, "Projects (*.json);;All files (*)")
        if not path:
            return
        self._write_project(Path(path))

    def _write_project(self, path: Path) -> None:
        if path.suffix == "":
            path = path.with_suffix(".json")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self._project_payload(), indent=2) + "\n")
        except OSError as exc:
            QMessageBox.warning(self, "Save Project", str(exc))
            return
        self._project_path = str(path.resolve())
        self._title()
        self._fill_projects()
        self._save_settings(self._spec())
        if self._plan is not None and not self._plan.error:
            self._redraw()
        self.statusBar().showMessage(f"Saved {path.stem}", 5000)

    def _open_project_dialog(self) -> None:
        start = str(SETTINGS_PATH.parent / "projects")
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", start, "Projects (*.json);;All files (*)")
        if not path:
            return
        self._open_project(Path(path))

    def _on_project_picked(self, *_args) -> None:
        if self._loading:
            return
        path = self.project.currentData()
        if not path:
            self._fill_projects()
            return
        if path == self._project_path:
            return
        self._open_project(Path(path))

    def _open_project(self, path: Path) -> None:
        try:
            document = load_document(json.loads(path.read_text()))
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Open Project", str(exc))
            self._fill_projects()
            return
        previous = None
        if self._history.baseline is not None:
            self._commit_gesture()
            previous = self._capture()
        self._loading = True
        self._project_path = str(path.resolve())
        self._apply_document(document)
        self._fill_projects()
        self._title()
        self._loading = False
        self._rebuild()
        if previous is not None:
            self._history.replace(previous, self._capture())
        self._refresh_undo_actions()
        self.statusBar().showMessage(f"Opened {path.stem}", 5000)

    def _fill_projects(self) -> None:
        current = self._project_path
        self.project.blockSignals(True)
        self.project.clear()
        self.project.addItem("Choose a project…", "")
        seen: set[str] = set()
        for file in project_files():
            resolved = str(file.resolve())
            seen.add(resolved)
            self.project.addItem(file.stem, resolved)
        if current and current not in seen and Path(current).is_file():
            self.project.addItem(Path(current).stem, current)
        index = self.project.findData(current or "")
        self.project.setCurrentIndex(index if index >= 0 else 0)
        self.project.blockSignals(False)

    def _title(self) -> None:
        if self._project_path:
            self.setWindowTitle(f"{APP_NAME} — {Path(self._project_path).stem}")
        else:
            self.setWindowTitle(APP_NAME)

    def _apply_document(self, document: ProjectDocument) -> None:
        spec = document.spec
        self._set_combo(self.source, spec.source)
        self.naca.setText(spec.naca)
        self.dat_path.setText(spec.dat_path)
        self.points.setValue(int(spec.points))
        self.root_chord.setValue(spec.root_chord)
        self.tip_chord.setValue(spec.tip_chord)
        self._set_combo(self.side, spec.side)
        self.span.setValue(spec.span)
        self.washout.setValue(spec.washout)
        self.root_thick.setValue(spec.root_thickness_pct)
        self.tip_thick.setValue(spec.tip_thickness_pct)
        self._set_combo(self.mode, spec.mode)
        self.kerf.setValue(spec.kerf)
        self.front_gap.setValue(spec.front_gap)
        self.te_margin.setValue(spec.te_margin)
        self.le_margin.setValue(document.le_margin)
        self.foam_height.setValue(spec.foam_height)
        if spec.foam_width > 0:
            self.foam_width.setValue(spec.foam_width)
        self.tower.setValue(spec.tower_separation)
        self.root_offset.setValue(spec.root_offset)
        self.feed.setValue(spec.feed)
        self.warmup.setValue(spec.warmup_s)
        self.auto_width.setChecked(document.auto_width)
        if document.view:
            self._set_combo(self.view, document.view)
        if document.show_travel is not None:
            self.show_travel.setChecked(document.show_travel)
        self._set_mode_help(spec.mode)

    def _save_settings(self, spec: JobSpec) -> None:
        data = dump_project(
            spec,
            auto_width=self.auto_width.isChecked(),
            le_margin=self.le_margin.value(),
            view=self.view.currentData(),
            show_travel=self.show_travel.isChecked(),
        )
        data["current_project_path"] = self._project_path or ""
        try:
            SETTINGS_PATH.write_text(json.dumps(data, indent=2) + "\n")
        except OSError:
            pass

    def _load_settings(self) -> None:
        if not SETTINGS_PATH.is_file():
            self._set_mode_help(MODE_CORE)
            return
        try:
            data = json.loads(SETTINGS_PATH.read_text())
            document = load_document(data)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            self._set_mode_help(MODE_CORE)
            return
        self._apply_document(document)
        raw = data.get("current_project_path") or ""
        project = Path(raw) if raw else None
        if project is not None and project.is_file():
            self._project_path = str(project.resolve())
            try:
                saved = load_document(json.loads(project.read_text()))
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                self._project_path = None
            else:
                self._apply_document(saved)
        else:
            self._project_path = None

    def _set_combo(self, combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    @staticmethod
    def _style_help(label: QLabel) -> None:
        label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        label.setStyleSheet("color: #5c6770; padding: 2px 0 6px 0;")

    @staticmethod
    def _mm(value: float, *, minimum: float = 0, maximum: float = 5000, step: float = 1, decimals: int = 1) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSingleStep(step)
        spin.setKeyboardTracking(False)
        spin.setValue(float(value))
        return spin

    @staticmethod
    def _int(value: int, minimum: int, maximum: int) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setKeyboardTracking(False)
        spin.setValue(value)
        return spin


def main() -> None:
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setOrganizationName(APP_NAME)
    try:
        import ctypes
        ctypes.CDLL(None).setprogname(APP_NAME.encode())
    except (OSError, AttributeError):
        pass
    app = QApplication(sys.argv)
    app.setApplicationDisplayName(APP_NAME)
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#f4f4f4"))
    palette.setColor(QPalette.WindowText, QColor("#1a1a1a"))
    palette.setColor(QPalette.Base, QColor("#ffffff"))
    palette.setColor(QPalette.Text, QColor("#1a1a1a"))
    palette.setColor(QPalette.Button, QColor("#e8e8e8"))
    palette.setColor(QPalette.ButtonText, QColor("#1a1a1a"))
    palette.setColor(QPalette.Highlight, QColor("#1b7f6b"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
