from gft_opto.gui.pdf_export import PdfExportMixin
from gft_opto.gui.evaluation_view import EvaluationViewMixin
from gft_opto.gui.project_files import ProjectFilesMixin
# Builds the main application window and connects editing, layout files, zone studies, and report export.

"""
GFT_Analysis_Tool — main window.

The canvas, symbols, wires, and undo commands live in sibling modules.
This file builds the panels around the workspace and starts the application.
"""

from gft_opto import __version__
from gft_opto.gui import messages

import copy
import functools
import sys
import math

from PySide6.QtCore import Qt, QByteArray, QMimeData, QRectF, QEvent
from PySide6.QtGui import (
    QAction, QColor, QPen, QBrush, QPalette, QPainterPath, QPainterPathStroker, QDrag, QIcon, QImage, QKeySequence, QPixmap, QUndoStack,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox, QSplitter,
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGraphicsScene, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QSlider, QTextEdit, QVBoxLayout, QWidget, QGraphicsPathItem, QSpinBox, QScrollArea, QSizePolicy,
)

from gft_opto.gui.circuit_check import check_circuit, symbol_kind
from gft_opto.gui.custom_widget_tool import ComponentDialog, SYMBOL_TYPE_CHOICES, current_fields_for
from gft_opto.gui.pdf_background import PdfBackgroundError, render_first_page
from gft_opto.gui.routing import (
    DEFAULT_GRID_OPACITY,
    DEFAULT_WORKSPACE_HEIGHT,
    DEFAULT_WORKSPACE_WIDTH,
    GFT_LOGO_HEIGHT,
    GFT_LOGO_PATH,
    GFT_ICON_PATH,
    MIME_EQUIPMENT,
    SCENE_UNITS_PER_INCH,
)
from gft_opto.gui.symbols import (
    BUILTIN_SYMBOLS, EQUIPMENT_DEFS, BusItem, ConnectionItem, CurrentTransformerItem, OneLineSymbolItem, make_user_equipment,
)
from gft_opto.gui.workspace import WorkspaceView
from gft_opto.gui.commands import EditPropertyCommand, ReplaceZonesCommand, MoveEquipmentCommand
from gft_opto.gui.routing import default_snap_port, position_for_snapped_port
from gft_opto.logic.momentary_calc2 import MAX_DEVICE_CURRENT_A, netlist_from_scene
from gft_opto.logic.protection_zones import connection_key, identify_zones
from gft_opto.logic.protection_study import (
    UNNAMED_KINDS, cut_off_devices, id_key, propose_zones, restore_loads, set_aside_loads, topology_records,
)
from gft_opto.gui.zone_dialog import ZoneDialog
from gft_opto.gui.theme import SCROLLBAR_STYLE, readable_palette, ui_font
from gft_opto.gui.resizable_panel import ResizablePanel
from gft_opto.gui.ribbon import RibbonBar, populate_ribbon
from gft_opto.logic.breaker_settings import breaker_settings, SETTING_KEYS, SUPPLY_KEYS
from gft_opto.logic.dc_supplies import default_supplies, default_supply_name, supply_label, supply_users
from gft_opto.gui.dc_supplies_dialog import DcSuppliesDialog
from pathlib import Path
from collections import defaultdict

from gft_opto.logic.netlist_manager import build_netlist

# Layout constants (sheet size, grid, handles, branding) live in routing.py
# and are imported above; keep a single definition there.


class _ZoneShape(QGraphicsPathItem):
    """Reference drawing footprint, independent of electrical membership."""

    def paint(self, painter, option, widget=None):
        background = QColor(self.brush().color())
        background.setAlpha(24)
        painter.fillPath(self.path(), background)
        super().paint(painter, option, widget)


_instance_counters: dict[str, int] = defaultdict(int)


# ---------------------------------------------------------------------------
# Helpers — logo, IDs, grid snap, wire geometry
# ---------------------------------------------------------------------------

def load_gft_logo_pixmap(height: int = GFT_LOGO_HEIGHT) -> QPixmap:
    """Load the GFT wordmark, clear near-white background, and size for the header."""
    image = QImage(str(GFT_LOGO_PATH))
    if image.isNull():
        return QPixmap()

    # Shrink first so chroma-keying stays cheap at startup.
    work_h = max(height * 3, 96)
    image = image.scaledToHeight(work_h, Qt.TransformationMode.SmoothTransformation)
    image = image.convertToFormat(QImage.Format.Format_ARGB32)

    width, height_px = image.width(), image.height()
    min_x, min_y = width, height_px
    max_x, max_y = -1, -1
    for y in range(height_px):
        for x in range(width):
            c = image.pixelColor(x, y)
            if c.red() > 220 and c.green() > 220 and c.blue() > 220:
                c.setAlpha(0)
                image.setPixelColor(x, y, c)
            elif c.alpha() > 0:
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)

    if max_x >= min_x and max_y >= min_y:
        pad = 2
        image = image.copy(
            max(0, min_x - pad),
            max(0, min_y - pad),
            min(width, max_x + pad + 1) - max(0, min_x - pad),
            min(height_px, max_y + pad + 1) - max(0, min_y - pad),
        )

    return QPixmap.fromImage(image).scaledToHeight(
        height, Qt.TransformationMode.SmoothTransformation
    )


class EquipmentList(QListWidget):
    """List of equipment types; dragging an entry drops a new symbol on the canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setSelectionMode(QListWidget.SelectionMode.SingleSelection)

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if not item:
            return
        equip_id = item.data(Qt.ItemDataRole.UserRole)
        if not equip_id:
            return

        mime = QMimeData()
        mime.setData(MIME_EQUIPMENT, QByteArray(str(equip_id).encode("utf-8")))

        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class SubstationGuiMockup(ProjectFilesMixin, EvaluationViewMixin, PdfExportMixin, QMainWindow):
    """Top-level window assembling header, panels, canvas, and footer."""

    def __init__(self):
        super().__init__()
        self.layout_path = None
        self.pdf_path = None
        self._loading = True
        self._saved_snapshot = None
        self.last_netlist: dict | None = None
        self.last_result: dict | None = None
        self.protection_zones = []
        # The station's batteries. Coils and loads refer to them by name.
        self.dc_supplies = default_supplies()
        self._zone_overlays = []
        self._zone_report = None
        self._zones_visible = True
        self.setWindowTitle("GFT_Analysis_Tool")
        self.setWindowIcon(QIcon(str(GFT_ICON_PATH)))
        self.setMinimumSize(1000, 700)
        self._apply_stylesheet()
        self._build_ui()
        self._setup_undo_redo()
        self._setup_actions()
        populate_ribbon(self)
        self._loading = False
        self._saved_snapshot = self._layout_data()
        self.project_box.editingFinished.connect(self._mark_modified)
        for control in (self.grid_show_cb, self.grid_snap_cb, self.pdf_show_cb):
            control.toggled.connect(self._mark_modified)
        self.grid_opacity_slider.valueChanged.connect(self._mark_modified)
        self._on_selection_changed()

    def _apply_stylesheet(self):
        self.setFont(ui_font())
        self.setPalette(readable_palette(self.palette()))
        self.setStyleSheet("""
    QWidget { font-size: 10pt; font-weight: normal; }
    QMainWindow { background-color: #f4f6f8; }
    QLabel#appTitle { font-size: 11pt; font-weight: 600; }

    QMenuBar, QMenu {
        background-color: #ffffff;
        color: #1f2933;
        font-size: 10pt;
    }
    QMenuBar::item { background: transparent; padding: 6px 12px; }
    QMenuBar::item:selected, QMenu::item:selected {
        background-color: #006A4E;
        color: #ffffff;
    }
    QMenu::item { padding: 7px 24px; }
    QMenu::item:disabled { color: #64748b; }

    QLabel, QGroupBox { color: #1f2933; }

    QCheckBox {
        color: #1f2933;
        spacing: 8px;
        font-size: 10pt;
        font-weight: normal;
    }

    QCheckBox::indicator {
        width: 18px;
        height: 18px;
        border: 1px solid #cbd2d9;
        border-radius: 4px;
        background: white;
    }

    QCheckBox::indicator:checked {
        background: #006A4E;
        border-color: #006A4E;
    }
    QCheckBox:disabled { color: #64748b; }

    QSlider::groove:horizontal {
        height: 6px;
        background: #d9e2ec;
        border-radius: 3px;
    }

    QSlider::handle:horizontal {
        width: 14px;
        margin: -5px 0;
        border-radius: 7px;
        background: #006A4E;
    }

    QGroupBox {
        background: white;
        border: 1px solid #d9e2ec;
        border-radius: 12px;
        margin-top: 20px;
        font-weight: bold;
        font-size: 11pt;
        padding-top: 25px;
    }

    QGroupBox::title {
        subcontrol-origin: margin;
        left: 16px;
        padding: 0 8px;
        color: #1f2933;
    }

    QPushButton {
        background-color: #006A4E; color: white; border: none;
        border-radius: 8px; padding: 8px 16px; font-weight: 600;
    }

    QPushButton:disabled {
        background-color: #9fb3c8;
        color: #e4e7eb;
    }

    QLineEdit, QTextEdit, QComboBox, QListWidget, QSpinBox {
        background: white; border: 1px solid #cbd2d9;
        border-radius: 8px; padding: 8px; color: #1f2933;
        selection-background-color: #006a4e; selection-color: #ffffff;
    }
    QComboBox QAbstractItemView {
        background-color: #ffffff; color: #1f2933;
        selection-background-color: #006a4e; selection-color: #ffffff;
        font-size: 10pt; font-weight: normal;
    }
    QGroupBox#selectedProperties QWidget {
        color: #1f2933;
        font-size: 10pt; font-weight: normal;
    }
    QGroupBox#selectedProperties QLabel { background-color: transparent; }
    QGroupBox#selectedProperties QLineEdit,
    QGroupBox#selectedProperties QComboBox,
    QGroupBox#selectedProperties QSpinBox {
        background-color: #ffffff; color: #1f2933;
        selection-background-color: #006a4e; selection-color: #ffffff;
        padding: 6px; min-height: 20px;
    }
    QGroupBox#selectedProperties QComboBox:disabled {
        background-color: #f4f6f8; color: #52606d;
    }
    QScrollArea#propertiesScroll { border: none; background-color: #f4f6f8; }
    QFrame#canvasFrame { background: white; border: 2px dashed #9fb3c8; border-radius: 14px; }
    QFrame#toolbarFrame { background: white; border: 1px solid #d9e2ec; border-radius: 12px; }
    QToolTip { background: #ffffff; color: #1f2933; border: 1px solid #cbd2d9; padding: 4px; }

    QMessageBox {
        background-color: #ffffff;
    }
    QMessageBox QLabel {
        color: #1f2933;
        background-color: transparent;
        font-size: 10pt;
    }
""" + SCROLLBAR_STYLE)

    # --- Undo / redo wiring -------------------------------------------------

    def _setup_undo_redo(self):
        self.undo_stack = QUndoStack(self)
        if hasattr(self, "workspace_view"):
            self.workspace_view.undo_stack = self.undo_stack

        self.undo_action = self.undo_stack.createUndoAction(self, "Undo")
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.redo_action = self.undo_stack.createRedoAction(self, "Redo")
        self.redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        self.addAction(self.undo_action)
        self.addAction(self.redo_action)

        self.undo_action.setIconText("Undo")
        self.redo_action.setIconText("Redo")

        self.undo_stack.indexChanged.connect(self._on_undo_index_changed)

    def _on_undo_index_changed(self, _index: int):
        self._mark_modified()
        if not hasattr(self, "footer_status_label"):
            return
        text = self.undo_stack.undoText() if self.undo_stack.canUndo() else ""
        self.footer_status_label.setText(
            f"Ready — last action: {text}" if text else "Ready"
        )

    def _setup_actions(self):
        # All command buttons use these actions, including shortcut and enabled
        # state. Clipboard/delete/rotate shortcuts remain local to the workspace
        # so that text fields retain their normal editing behavior.
        for name, title, caption, shortcut, callback in (
            ("new_layout", "New Layout", "New", "Ctrl+N", self.new_layout),
            ("open_layout", "Open Layout…", "Open", "Ctrl+O", self.open_layout),
            ("save_layout", "Save Layout", "Save", "Ctrl+S", self.save_layout),
            ("save_as", "Save Layout As…", "Save As", "Ctrl+Shift+S", lambda: self.save_layout(save_as=True)),
            ("import_pdf", "Import PDF", "Import PDF", None, self.on_import_pdf_clicked),
            ("import_netlist", "Import Netlist JSON", "Import Netlist", None, self.import_netlist_json),
            ("export_results", "Save Calculation PDF", "Export Results", None, self._on_save_results_clicked),
            ("save_netlist_pdf", "Save Netlist PDF", "Netlist PDF", None, self._on_save_netlist_pdf),
            ("save_annotated_one_line_pdf", "Save Annotated One-Line PDF", "Annotated One-Line PDF", None, self._on_save_annotated_one_line_pdf),
            ("save_results_csv", "Save Results CSV", "Results CSV", None, self._on_save_results_csv),
            ("export_netlist", "Export Netlist JSON", "Export Netlist", None, self._on_save_netlist_json),
            ("about", "About GFT_Analysis_Tool", "About", None, self._show_about),
            ("copy", "Copy Selected Components", "Copy", None, self.workspace_view.copy_selected),
            ("paste", "Paste Components", "Paste", None, self.workspace_view.paste_components),
            ("delete", "Delete Selected", "Delete", None, self.workspace_view.delete_selected),
            ("rotate", "Rotate Selected 90°", "Rotate 90°", None, self.workspace_view.rotate_selected),
            ("create_component", "Create Component", "Create Component", None, self._on_create_component_clicked),
            ("validate", "Validate Circuit", "Validate", None, self._on_check_circuit_clicked),
            ("dc_supplies", "DC Supplies (Batteries)", "DC Supplies", None, self._edit_dc_supplies),
            ("configure_zones", "Configure Protection Zones", "Configure Zones", None, self._configure_protection_zones),
            ("align_grid", "Align to Grid", "Align to Grid", None, self._align_to_grid),
            ("evaluate", "Run Evaluation", "Run Evaluation", None, self._on_run_evaluation_clicked),
            ("expand_analysis", "Expand Analysis", "Expand Analysis", None, self._expand_zone_analysis),
        ):
            action = QAction(title, self)
            action.setIconText(caption)
            action.setToolTip(f"{title} ({shortcut})" if shortcut else title)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(lambda checked=False, callback=callback: callback())
            setattr(self, name + "_action", action)
            self.addAction(action)
        self.export_results_action.setEnabled(False)
        self.save_annotated_one_line_pdf_action.setEnabled(False)
        self.save_results_csv_action.setEnabled(False)
        self.dc_supplies_action.setToolTip(
            "Name the station's batteries and their voltages. Breaker coils and "
            "other loads are assigned to these supplies, and each gets its own total."
        )
        self.export_netlist_action.setToolTip(
            "Save the drawing's components and connections as a netlist JSON file"
        )
        self.import_netlist_action.setToolTip(
            "Replace the current drawing with a validated netlist JSON file"
        )
        self.copy_action.setToolTip("Copy selected components (Ctrl+C in workspace)")
        self.paste_action.setToolTip("Paste components (Ctrl+V in workspace)")

    def _align_to_grid(self):
        items = [item for item in self.workspace_scene.selectedItems() if isinstance(item, OneLineSymbolItem)]
        if not items:
            items = [item for item in self.workspace_scene.items() if isinstance(item, OneLineSymbolItem)]
        moves = []
        for item in items:
            port = default_snap_port(item)
            position = position_for_snapped_port(item.pos(), item.port_scene_pos(port) - item.pos())
            if position != item.pos():
                moves.append((item, item.pos(), position))
        if moves:
            command = MoveEquipmentCommand(moves)
            command.setText("Align to Grid")
            self.undo_stack.push(command)


    def _mark_modified(self, *_args):
        if self._loading:
            return
        data = self._layout_data()
        modified = self._document_content(data) != self._document_content(self._saved_snapshot)
        self.setWindowTitle(f"{data['project']}{' *' if modified else ''} — GFT_Analysis_Tool")
        if (self.last_result is not None
                and self._evaluation_content(data) != self._evaluation_content(self._evaluated_snapshot)):
            self._invalidate_results()
        elif self.last_result is not None and data["project"] != self._evaluated_snapshot.get("project"):
            self._retitle_results(data["project"])


# import JSON netlist file function


    # --- Layout assembly ----------------------------------------------------

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(16, 12, 16, 12)
        main_layout.setSpacing(12)

        main_layout.addWidget(self._build_header())
        main_layout.addWidget(self._build_content(), 1)
        main_layout.addWidget(self._build_footer())

        if hasattr(self, "workspace_view"):
            self.workspace_view.status_callback = self.footer_status_label.setText
        self._setup_grid_controls()

    def _setup_grid_controls(self):
        self.grid_show_cb = QCheckBox("Show Grid")
        self.grid_show_cb.setChecked(True)
        self.grid_show_cb.toggled.connect(self.workspace_view.set_grid_visible)

        self.pdf_show_cb = QCheckBox("Show PDF")
        self.pdf_show_cb.setChecked(True)
        self.pdf_show_cb.setEnabled(False)
        self.pdf_show_cb.setToolTip("Import a PDF first to enable this option")
        self.pdf_show_cb.toggled.connect(self.workspace_view.set_pdf_visible)

        self.zones_show_cb = QCheckBox("Show Zones")
        self.zones_show_cb.setChecked(self._zones_visible)
        self.zones_show_cb.setToolTip("Show or hide zone shading without changing the study")
        self.zones_show_cb.toggled.connect(self._set_zones_visible)

        self.circuit_show_cb = QCheckBox("Show Circuit")
        self.circuit_show_cb.setChecked(True)
        self.circuit_show_cb.setToolTip("Show or hide drawn equipment and wires without deleting them")
        self.circuit_show_cb.toggled.connect(self._sync_circuit_visibility)

        self.grid_snap_cb = QCheckBox("Snap to Grid")
        self.grid_snap_cb.setChecked(True)
        self.grid_snap_cb.toggled.connect(self.workspace_view.set_snap_to_grid)

        self.grid_opacity_controls = QWidget()
        opacity_row = QHBoxLayout(self.grid_opacity_controls)
        opacity_row.setContentsMargins(0, 0, 0, 0)
        opacity_row.setSpacing(4)
        opacity_row.addWidget(QLabel("Grid Opacity:"))
        self.grid_opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.grid_opacity_slider.setRange(0, 100)
        self.grid_opacity_slider.setFixedWidth(120)
        self.grid_opacity_slider.setAccessibleName("Grid opacity")
        self.grid_opacity_label = QLabel(f"{self.grid_opacity_slider.value()}%")
        opacity_row.addWidget(self.grid_opacity_slider)
        opacity_row.addWidget(self.grid_opacity_label)
        opacity_row.addStretch(1)

        def _on_opacity_changed(value: int):
            self.grid_opacity_label.setText(f"{value}%")
            self.workspace_view.set_grid_opacity(value)

        self.grid_opacity_slider.valueChanged.connect(_on_opacity_changed)
        self.grid_opacity_slider.setValue(round(DEFAULT_GRID_OPACITY * 100))

    def _build_footer(self):
        footer = QFrame()
        footer.setStyleSheet(
            "QFrame { background: white; border: 1px solid #d9e2ec; border-radius: 10px; }"
            "QLabel { color: #52606d; }"
        )
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(12, 6, 12, 6)

        self.response_time_label = QLabel("Response time: -- ms")
        self.footer_status_label = QLabel("Ready")

        footer_layout.addWidget(self.response_time_label)
        footer_layout.addStretch(1)
        footer_layout.addWidget(self.footer_status_label)
        return footer

    def _build_header(self):
        frame = QFrame()
        frame.setObjectName("toolbarFrame")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(16)

        identity = QWidget()
        identity.setObjectName("headerIdentity")
        identity.setMaximumWidth(480)
        identity.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        identity_layout = QHBoxLayout(identity)
        identity_layout.setContentsMargins(0, 0, 0, 0)
        identity_layout.setSpacing(6)

        logo = QLabel()
        logo.setObjectName("headerLogo")
        logo_pix = load_gft_logo_pixmap(height=40)
        if not logo_pix.isNull():
            logo.setPixmap(logo_pix)
            logo.setFixedSize(logo_pix.size())
        logo.setToolTip("GFT Inc")
        logo.setStyleSheet("background: transparent; border: none;")

        title = QLabel("GFT_Analysis_Tool")
        title.setObjectName("appTitle")
        title.setWordWrap(True)
        title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        title.setMinimumWidth(156)
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

        project_box = QLineEdit("Untitled Project")
        project_box.setMinimumWidth(180)
        project_box.setMaximumWidth(320)
        project_box.setAccessibleName("Project name")
        self.project_box = project_box

        project_row = QHBoxLayout()
        project_row.setSpacing(6)
        project_row.addWidget(QLabel("Project:"))
        project_row.addWidget(project_box, 1)
        identity_layout.addWidget(logo)
        identity_layout.addWidget(title, 1)
        layout.addWidget(identity)

        self.ribbon = RibbonBar()
        layout.addWidget(self.ribbon, 2)
        layout.addLayout(project_row)
        return frame

    def _build_content(self):
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setObjectName("workspacePanels")
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(8)
        self.main_splitter.setStyleSheet("""
            QSplitter { background-color: #f4f6f8; }
            QSplitter::handle { background: transparent; border: none; }
        """)
        self.equipment_panel = ResizablePanel(self._build_left_panel(), title="Equipment Library")
        self.sandbox_panel = ResizablePanel(self._build_center_panel(), title="Sandbox")
        for panel, minimum, stretch in (
                (self.equipment_panel, 160, 2),
                (self.sandbox_panel, 260, 5),
                (self._build_right_panel(), 300, 3)):
            panel.setMinimumWidth(minimum)
            self.main_splitter.addWidget(panel)
            self.main_splitter.setStretchFactor(self.main_splitter.count() - 1, stretch)
        self.main_splitter.setSizes([240, 600, 360])
        self._connect_panel_corners(self.equipment_panel, 0)
        self._connect_panel_corners(self.sandbox_panel, 1)
        self._connect_panel_corners(self.properties_panel, 2, 0)
        self._connect_panel_corners(self.analysis_panel, 2, 1)
        return self.main_splitter

    def _connect_panel_corners(self, panel, column, vertical_row=None):
        for corner, grip in panel.grips.items():
            self._connect_panel_corner(panel, grip, corner, column, vertical_row)

    def _connect_panel_corner(self, panel, grip, corner, column, vertical_row):
        start = {}
        horizontal_boundary = column if corner.endswith("left") else column + 1
        horizontal_shared = horizontal_boundary in (1, 2)
        vertical_shared = (vertical_row == 0 and corner.startswith("bottom") or
                           vertical_row == 1 and corner.startswith("top"))

        def begin():
            if panel.is_minimized:
                panel.toggle_minimized()
            start["rect"] = panel.content.geometry()
            if horizontal_shared:
                start["x"] = self.main_splitter.handle(horizontal_boundary).x()
            if vertical_shared:
                start["y"] = self.right_splitter.handle(1).y()

        def drag(delta):
            if horizontal_shared:
                self.main_splitter.moveSplitter(start["x"] + delta.x(), horizontal_boundary)
            else:
                panel.resize_local_edge("left" if corner.endswith("left") else "right",
                                        start["rect"], delta.x())
            if vertical_shared:
                self.right_splitter.moveSplitter(start["y"] + delta.y(), 1)
            else:
                panel.resize_local_edge("top" if corner.startswith("top") else "bottom",
                                        start["rect"], delta.y())

        grip.drag_started.connect(begin)
        grip.dragged.connect(drag)

    def _build_left_panel(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(16)
        layout.setContentsMargins(0, 0, 0, 0)

        # Equipment palette
        palette_group = QGroupBox("Equipment Library")
        palette_layout = QVBoxLayout(palette_group)

        search = QLineEdit()
        self.equipment_search = search
        search.setPlaceholderText("Search equipment...")
        palette_layout.addWidget(search)

        self.equipment_list = EquipmentList()
        for equip_id, meta in EQUIPMENT_DEFS.items():
            item = QListWidgetItem(meta["label"])
            item.setData(Qt.ItemDataRole.UserRole, equip_id)
            self.equipment_list.addItem(item)
        palette_layout.addWidget(self.equipment_list)

        def _filter_equipment(text: str):
            t = (text or "").strip().lower()
            for i in range(self.equipment_list.count()):
                it = self.equipment_list.item(i)
                it.setHidden(t not in (it.text() or "").lower())

        search.textChanged.connect(_filter_equipment)

        layout.addWidget(palette_group, 1)
        return container

    def _build_center_panel(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(16)
        layout.setContentsMargins(0, 0, 0, 0)

        canvas = QFrame()
        canvas.setObjectName("canvasFrame")
        canvas_layout = QVBoxLayout(canvas)

        self.workspace_scene = QGraphicsScene(self)
        self.workspace_scene.changed.connect(self._sync_circuit_visibility)
        self.workspace_scene.setSceneRect(
            QRectF(0, 0, DEFAULT_WORKSPACE_WIDTH, DEFAULT_WORKSPACE_HEIGHT)
        )
        self.workspace_view = WorkspaceView(self.workspace_scene, self)
        self.workspace_view.setStyleSheet("QGraphicsView { background: white; border: none; }")

        self._workspace_original = None
        canvas_layout.addWidget(self.workspace_view, 1)

        layout.addWidget(canvas, 1)
        return container

    def _build_right_panel(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(16)
        layout.setContentsMargins(0, 0, 0, 0)

        # Properties for the selected symbol or connection
        properties_group = QGroupBox("Selected Element Properties")
        properties_group.setObjectName("selectedProperties")
        palette = QPalette(properties_group.palette())
        for role, color in ((QPalette.ColorRole.Window, "#ffffff"), (QPalette.ColorRole.Base, "#ffffff"),
                            (QPalette.ColorRole.Text, "#1f2933"), (QPalette.ColorRole.WindowText, "#1f2933"),
                            (QPalette.ColorRole.ButtonText, "#1f2933"), (QPalette.ColorRole.Button, "#ffffff"),
                            (QPalette.ColorRole.Highlight, "#006a4e"), (QPalette.ColorRole.HighlightedText, "#ffffff")):
            palette.setColor(role, QColor(color))
        properties_group.setPalette(palette)
        properties_layout = QGridLayout(properties_group)
        properties_layout.setHorizontalSpacing(16)
        properties_layout.setVerticalSpacing(12)

        properties_layout.addWidget(QLabel("Type:"), 0, 0)
        self.prop_type = QLineEdit("—")
        self.prop_type.setReadOnly(True)
        properties_layout.addWidget(self.prop_type, 0, 1)
        properties_layout.addWidget(QLabel("ID:"), 1, 0)
        self.prop_name = QLineEdit("—")
        self.prop_name.editingFinished.connect(lambda: self._on_property_id_changed(self.prop_name.text()))
        properties_layout.addWidget(self.prop_name, 1, 1)

        self.prop_status_label = QLabel("Status:")
        properties_layout.addWidget(self.prop_status_label, 2, 0)
        self.prop_status = QComboBox()
        self.prop_status.addItems(["Closed", "Open", "Normally Open", "Maintenance"])
        self.prop_status.currentTextChanged.connect(self._on_property_status_changed)
        properties_layout.addWidget(self.prop_status, 2, 1)

        self.prop_trip_coil_1_label = QLabel("Trip Coil 1 (A):")
        properties_layout.addWidget(self.prop_trip_coil_1_label, 3, 0)
        self.prop_trip_coil_1 = QLineEdit("—")
        self.prop_trip_coil_1.editingFinished.connect(
            lambda: self._on_numeric_property_changed("trip_coil_1_a", self.prop_trip_coil_1.text())
        )
        properties_layout.addWidget(self.prop_trip_coil_1, 3, 1)

        self.prop_trip_coil_2_label = QLabel("Trip Coil 2 (A):")
        properties_layout.addWidget(self.prop_trip_coil_2_label, 4, 0)
        self.prop_trip_coil_2 = QLineEdit("—")
        self.prop_trip_coil_2.editingFinished.connect(
            lambda: self._on_numeric_property_changed("trip_coil_2_a", self.prop_trip_coil_2.text())
        )
        properties_layout.addWidget(self.prop_trip_coil_2, 4, 1)

        self.prop_close_coil_label = QLabel("Close Coil (A):")
        properties_layout.addWidget(self.prop_close_coil_label, 5, 0)
        self.prop_close_coil = QLineEdit("—")
        self.prop_close_coil.editingFinished.connect(
            lambda: self._on_numeric_property_changed("close_coil_a", self.prop_close_coil.text())
        )
        properties_layout.addWidget(self.prop_close_coil, 5, 1)

        self.prop_motor_inrush_label = QLabel("Motor Inrush Current (A):")
        properties_layout.addWidget(self.prop_motor_inrush_label, 6, 0)
        self.prop_motor_inrush = QLineEdit("—")
        self.prop_motor_inrush.editingFinished.connect(
            lambda: self._on_numeric_property_changed("motor_inrush_a", self.prop_motor_inrush.text())
        )
        properties_layout.addWidget(self.prop_motor_inrush, 6, 1)

        self.prop_motor_run_label = QLabel("Motor Run Current (A):")
        properties_layout.addWidget(self.prop_motor_run_label, 7, 0)
        self.prop_motor_run = QLineEdit("—")
        self.prop_motor_run.editingFinished.connect(
            lambda: self._on_numeric_property_changed("motor_run_a", self.prop_motor_run.text())
        )
        properties_layout.addWidget(self.prop_motor_run, 7, 1)

        self.prop_voltage_label = QLabel("Voltage (kV):")
        properties_layout.addWidget(self.prop_voltage_label, 8, 0)
        self.prop_voltage = QLineEdit("—")
        self.prop_voltage.setPlaceholderText("kV")
        self.prop_voltage.editingFinished.connect(lambda: self._on_property_voltage_changed(self.prop_voltage.text()))
        properties_layout.addWidget(self.prop_voltage, 8, 1)

        self.breaker_fields = {}
        self._breaker_widgets = []
        choices = {
            "coil_current_basis": [("Whole breaker", "whole_breaker"), ("Per mechanism", "per_mechanism")],
            "mechanism_arrangement": [("Shared mechanism", "shared"), ("Independent per pole", "independent")],
        }
        labels = {"coil_current_basis": "Coil current basis:", "mechanism_arrangement": "Mechanisms:",
                  "pole_count": "Breaker poles:", "trip_coil_1_supply": "Trip Coil 1 supply:",
                  "trip_coil_2_supply": "Trip Coil 2 supply:", "close_coil_supply": "Close Coil supply:",
                  "motor_supply": "Motor supply:"}
        for row, key in enumerate(SETTING_KEYS, 9):
            label = QLabel(labels[key])
            if key in choices:
                field = QComboBox()
                for text, value in choices[key]:
                    field.addItem(text, value)
                field.currentIndexChanged.connect(lambda _index, key=key: self._on_breaker_setting_changed(key))
            elif key == "pole_count":
                field = QSpinBox()
                field.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
                field.setRange(1, 3)
                field.valueChanged.connect(lambda _value, key=key: self._on_breaker_setting_changed(key))
            else:
                field = QComboBox()
                field.setToolTip("Supplies are listed under Analysis > DC Supplies")
                field.currentIndexChanged.connect(lambda _index, key=key: self._on_breaker_setting_changed(key))
            properties_layout.addWidget(label, row, 0)
            properties_layout.addWidget(field, row, 1)
            self.breaker_fields[key] = field
            self._breaker_widgets.extend((label, field))
        self.breaker_fields["coil_current_basis"].setToolTip(
            "Applies to trip and close coils. Motor currents are always entered for the whole device."
        )
        # Pack the rows at the top. Without this, spare height is shared between
        # rows, so selections with few fields (transformer, PT, bus) spread out.
        properties_layout.setRowStretch(properties_layout.rowCount(), 1)

        self._non_bus_property_widgets = [
            self.prop_status_label,
            self.prop_status,
            self.prop_trip_coil_1_label,
            self.prop_trip_coil_1,
            self.prop_trip_coil_2_label,
            self.prop_trip_coil_2,
            self.prop_close_coil_label,
            self.prop_close_coil,
            self.prop_motor_inrush_label,
            self.prop_motor_inrush,
            self.prop_motor_run_label,
            self.prop_motor_run,
        ]
        self._set_bus_property_mode(False)

        analysis_group = QGroupBox("Analysis Output")
        analysis_layout = QVBoxLayout(analysis_group)
        self.zone_view = QComboBox()
        self.zone_view.addItem("Run Evaluation to display zones")
        self.zone_view.currentIndexChanged.connect(self._show_zone_highlights)
        analysis_layout.addWidget(self.zone_view)
        self.output_box = QTextEdit()
        self.output_box.setPlaceholderText("Analysis results will appear here...")
        self.output_box.setReadOnly(True)
        analysis_layout.addWidget(self.output_box)

        properties_scroll = QScrollArea()
        properties_scroll.setObjectName("propertiesScroll")
        properties_scroll.viewport().setAutoFillBackground(True)
        properties_scroll.viewport().setPalette(palette)
        properties_scroll.setWidgetResizable(True)
        properties_scroll.setWidget(properties_group)
        self.properties_scroll = properties_scroll
        for editor in properties_group.findChildren(QWidget):
            if isinstance(editor, (QComboBox, QAbstractSpinBox, QLineEdit)):
                editor.installEventFilter(self)
        properties_scroll.setMinimumHeight(180)
        analysis_group.setMinimumHeight(160)
        self.right_splitter = QSplitter(Qt.Orientation.Vertical)
        self.right_splitter.setObjectName("propertiesAnalysisPanels")
        self.right_splitter.setChildrenCollapsible(False)
        self.right_splitter.setHandleWidth(8)
        self.properties_panel = ResizablePanel(properties_scroll, "bottom_left", title="Element Properties")
        self.analysis_panel = ResizablePanel(analysis_group, "top_left", title="Analysis Output")
        self.right_splitter.addWidget(self.properties_panel)
        self.right_splitter.addWidget(self.analysis_panel)
        self.right_splitter.setStretchFactor(0, 3)
        self.right_splitter.setStretchFactor(1, 4)
        self.right_splitter.setSizes([300, 400])
        layout.addWidget(self.right_splitter)

        if hasattr(self, "workspace_scene"):
            self.workspace_scene.selectionChanged.connect(self._on_selection_changed)

        return container

    # --- Event handlers -----------------------------------------------------

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Wheel and hasattr(self, "properties_scroll"):
            QApplication.sendEvent(self.properties_scroll.viewport(), event)
            return True
        return super().eventFilter(watched, event)

    def _show_about(self):
        """Name, version and purpose of the tool, for support requests."""
        import platform
        import PySide6
        from PySide6.QtCore import qVersion
        QMessageBox.about(
            self, "About GFT_Analysis_Tool",
            f"<b>GFT_Analysis_Tool</b><br>Version {__version__}<br><br>"
            "Substation momentary DC load calculator. It rebuilds one-line diagrams, "
            "proposes protection zones and calculates the momentary current each DC "
            "supply must deliver.<br><br>"
            "Developed by the GFT_OPTO senior design team at UNC Charlotte for "
            "GFT Infrastructure, Inc.<br><br>"
            f"Python {platform.python_version()}, Qt {qVersion()}, PySide6 {PySide6.__version__}",
        )

    def _on_check_circuit_clicked(self):
        """Report open terminals and short circuits in the drawn one-line."""
        if not hasattr(self, "workspace_scene"):
            return
        report = check_circuit(self.workspace_scene)
        lines = [
            "Circuit check: OK" if report["ok"] else messages.SUBSTATION_GUI4_CIRCUIT_PROBLEMS,
            "",
        ]
        open_ends = report["open_ends"]
        shorts = report["shorts"]
        lines.append(messages.SUBSTATION_GUI4_OPEN_ENDS if open_ends else "Open ends: none")
        for issue in open_ends:
            lines.append(f"  • {issue}")
        lines.append("")
        lines.append(messages.SUBSTATION_GUI4_SHORT_CIRCUITS if shorts else messages.SUBSTATION_GUI4_SHORT_CIRCUITS_NONE)
        for issue in shorts:
            lines.append(f"  • {issue}")
        duplicates = report.get("duplicate_ids", [])
        if duplicates:
            lines.append("")
            lines.append("Repeated IDs (give each component its own):")
            for issue in duplicates:
                lines.append(f"  • {issue}")
        if hasattr(self, "footer_status_label"):
            if report["ok"]:
                self.footer_status_label.setText("Circuit check passed")
            elif open_ends == [messages.CIRCUIT_CHECK_NO_COMPONENTS_ON_THE_CANVAS]:
                self.footer_status_label.setText(messages.SUBSTATION_GUI4_PLACE_COMPONENTS_BEFORE_CHECK)
            else:
                text = messages.SUBSTATION_GUI4_CIRCUIT_COUNTS.format(len(open_ends), len(shorts))
                if duplicates:
                    text += f", {len(duplicates)} repeated ID(s)"
                self.footer_status_label.setText(text)
        message = "\n".join(lines)
        if report["ok"]:
            QMessageBox.information(self, "Validate", message)
        else:
            QMessageBox.warning(self, messages.SUBSTATION_GUI4_VALIDATE, message)

    def _protection_netlist(self):
        netlist = netlist_from_scene(self.workspace_scene,
            system_name=self.project_box.text().strip() or "Untitled Project")
        labels = {item.instance_id: item.visible_id() for item in self.workspace_scene.items()
                  if isinstance(item, OneLineSymbolItem)}
        for component in netlist["components"]:
            component["label"] = labels[component["id"]]
        netlist["dc_supplies"] = copy.deepcopy(self.dc_supplies)
        return netlist

    def _build_current_netlist(self):
        netlist = build_netlist(
            self.workspace_scene,
            project_name=self.project_box.text().strip() or "Untitled Project",
        )
        netlist["dc_supplies"] = copy.deepcopy(self.dc_supplies)
        return netlist

    def _scene_topology(self):
        """Detect real scene components and conductors; never save live Zone objects."""
        items = [item for item in self.workspace_scene.items()
                 if isinstance(item, OneLineSymbolItem)]
        primary = identify_zones(items, (CurrentTransformerItem,), respect_switch_state=True)
        return topology_records(primary)

    def _configure_protection_zones(self):
        try:
            netlist = self._protection_netlist()
            dialog = ZoneDialog(netlist, self.protection_zones or propose_zones(netlist), self)
        except (ValueError, TypeError) as error:
            QMessageBox.warning(self, messages.SUBSTATION_GUI4_PROTECTION_ZONE_SETTINGS, str(error))
            return
        if dialog.exec() == QDialog.DialogCode.Accepted:
            changes = []
            for item in self.workspace_scene.items():
                if isinstance(item, OneLineSymbolItem) and item.equip_type == "breaker":
                    props = dialog.components[item.instance_id]["properties"]
                    changes.extend((item, key, props[key]) for key in SETTING_KEYS
                                   if key in props and getattr(item, "properties", {}).get(key) != props[key])
            if changes or self.protection_zones != dialog.zones:
                self.undo_stack.beginMacro("Configure protection zones and breaker settings")
                self.undo_stack.push(ReplaceZonesCommand(
                    {"zones": self.protection_zones},
                    {"zones": dialog.zones}, self._apply_study_settings))
                for item, key, value in changes:
                    self.undo_stack.push(EditPropertyCommand(item, key, value, self._on_selection_changed))
                self.undo_stack.endMacro()
            self._mark_modified()
            self._on_run_evaluation_clicked()

    def _apply_study_settings(self, settings):
        if "dc_supplies" in settings:
            self.dc_supplies = copy.deepcopy(settings["dc_supplies"])
        self._apply_protection_zones(settings["zones"])

    def _default_supply(self):
        return default_supply_name({"dc_supplies": self.dc_supplies})

    def _edit_dc_supplies(self):
        users = supply_users(self._protection_netlist(), self.protection_zones)
        dialog = DcSuppliesDialog(self.dc_supplies, users, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._apply_dc_supplies(dialog.supplies, dialog.renames)

    def _apply_dc_supplies(self, supplies, renames):
        """Replace the supply list as one undoable edit.

        A renamed supply is renamed on every coil and load row that uses it.
        Coils that relied on the default supply get it written out, so that
        changing the list never moves them to another supply.
        """
        if supplies == self.dc_supplies and not renames:
            return
        old_default = self._default_supply()
        new_default = default_supply_name({"dc_supplies": supplies})
        changes = []
        if renames or new_default != old_default:
            for item in self.workspace_scene.items():
                if not (isinstance(item, OneLineSymbolItem) and item.equip_type == "breaker"):
                    continue
                props = self._symbol_properties(item)
                settings = breaker_settings({"id": item.instance_id, "properties": props},
                                            self.protection_zones, old_default)
                for key in dict.fromkeys(SUPPLY_KEYS.values()):
                    if settings[key]:
                        target = renames.get(settings[key], settings[key])
                        if props.get(key) != target:
                            changes.append((item, key, target))
        zones = copy.deepcopy(self.protection_zones)
        for zone in zones:
            for action in zone["actions"]:
                if action.get("supply") in renames:
                    action["supply"] = renames[action["supply"]]
        self.undo_stack.beginMacro("Edit DC supplies")
        self.undo_stack.push(ReplaceZonesCommand(
            {"zones": self.protection_zones, "dc_supplies": self.dc_supplies},
            {"zones": zones, "dc_supplies": supplies}, self._apply_study_settings))
        for item, key, value in changes:
            self.undo_stack.push(EditPropertyCommand(item, key, value, self._on_selection_changed))
        self.undo_stack.endMacro()
        self._mark_modified()
        self.footer_status_label.setText(
            "DC supplies: " + ", ".join(supply_label(entry["name"], supplies) for entry in supplies))

    def _fill_supply_field(self, field, current):
        """List the defined supplies, plus the breaker's own if it is not defined."""
        field.clear()
        for entry in self.dc_supplies:
            field.addItem(supply_label(entry["name"], self.dc_supplies), entry["name"])
        if current and field.findData(current) < 0:
            field.addItem(f"{current} (not in DC Supplies)", current)
        field.setCurrentIndex(field.findData(current) if current else -1)

    def _apply_protection_zones(self, zones):
        self.protection_zones = zones
        self._on_selection_changed()


    def _sync_circuit_visibility(self, *_):
        control = getattr(self, "circuit_show_cb", None)
        visible = control.isChecked() if control is not None else True
        for item in self.workspace_scene.items():
            if isinstance(item, (OneLineSymbolItem, ConnectionItem)):
                if not visible and item.isSelected():
                    item.setSelected(False)
                if item.isVisible() != visible:
                    item.setVisible(visible)
        self._set_zones_visible(self._zones_visible)

    def _set_zones_visible(self, visible):
        self._zones_visible = visible
        shown = visible and self.circuit_show_cb.isChecked()
        for overlay in self._zone_overlays:
            if overlay.isVisible() != shown:
                overlay.setVisible(shown)

    def _clear_zone_highlights(self):
        for overlay in self._zone_overlays:
            if overlay.scene() is not None:
                overlay.scene().removeItem(overlay)
        self._zone_overlays = []

    def _show_zone_highlights(self, *_):
        self._clear_zone_highlights()
        if self._zone_report is None:
            return
        selected = self.zone_view.currentData()
        topology_mode = isinstance(selected, (tuple, list)) and selected[0] == "topology"
        selected_id = selected[1] if topology_mode else selected
        rows = self._zone_report["topology_regions"] if topology_mode else self._zone_report["zones"]
        symbols = {item.instance_id: item for item in self.workspace_scene.items()
                   if isinstance(item, OneLineSymbolItem)}
        wires = [item for item in self.workspace_scene.items() if isinstance(item, ConnectionItem)]
        colors = ("#0072b2", "#d55e00", "#009e73", "#cc79a7", "#e69f00", "#56b4e9")
        for index, zone in enumerate(rows):
            if selected_id and zone["id"] != selected_id:
                continue
            color = (QColor(colors[index]) if index < len(colors) else
                     QColor.fromHsvF((index * 0.61803398875) % 1.0, 0.65, 0.8))
            pen = QPen(color, 3)
            if topology_mode:
                pen.setStyle(Qt.PenStyle.DotLine)
            elif not zone["complete"]:
                pen.setStyle(Qt.PenStyle.DashLine)
            tooltip = zone["name"] + (" (topology only; no automatic current)" if topology_mode else "")
            if not topology_mode:
                tooltip += f" ({zone.get('kind', 'Manual')} zone)"
            # Follow primary geometry instead of filling its bounding rectangle.
            # Labels and empty space between branches do not define coverage.
            coverage = QPainterPath()
            stroker = QPainterPathStroker()
            stroker.setWidth(120)
            stroker.setCapStyle(Qt.PenCapStyle.SquareCap)
            stroker.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            exact_keys = {tuple(tuple(endpoint) for endpoint in edge) for edge in zone["connections"]}
            visible_members = set(zone["members"])
            visible_wires = [wire for wire in wires if connection_key(wire) in exact_keys]
            # Apply the same display rules to configured and detected regions.
            # Use saved symbol metadata for equipment created from templates.
            visible_members -= {ident for ident, symbol in symbols.items()
                                if getattr(symbol, "properties", {}).get("symbol_type", symbol.equip_type)
                                in {"pt", "surge_arrester", "ground"}
                                or getattr(symbol, "properties", {}).get("circuit_role") == "voltage_measurement"}
            while True:
                visible_wires = [wire for wire in visible_wires
                                 if wire.from_item.instance_id in visible_members
                                 and wire.to_item.instance_id in visible_members]
                degrees = defaultdict(int)
                for wire in visible_wires:
                    degrees[wire.from_item.instance_id] += 1
                    degrees[wire.to_item.instance_id] += 1
                leaves = {ident for ident in visible_members if ident in symbols
                          and symbols[ident].equip_type == "junction" and degrees[ident] <= 1}
                if not leaves:
                    break
                visible_members -= leaves
            for ident in visible_members:
                if ident in symbols:
                    symbol = symbols[ident]
                    body = symbol._local_transform().mapRect(symbol._rect)
                    piece = QPainterPath()
                    piece.addRect(symbol.mapRectToScene(body).adjusted(-50, -50, 50, 50))
                    coverage = coverage.united(piece)
            for wire in visible_wires:
                coverage = coverage.united(stroker.createStroke(wire.mapToScene(wire.path())))
            if coverage.isEmpty():
                continue
            footprint = next((z.get("display_polygon") for z in self.protection_zones
                              if z["id"] == zone["id"]), None) if not topology_mode else None
            if (isinstance(footprint, list) and len(footprint) >= 3
                    and all(isinstance(p, list) and len(p) == 2
                            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in p)
                            for p in footprint)):
                path = QPainterPath()
                path.moveTo(*footprint[0])
                for point in footprint[1:]:
                    path.lineTo(*point)
                path.closeSubpath()
                overlay = _ZoneShape(path)
                tooltip += " — reference drawing footprint; verify CT boundaries separately"
            else:
                overlay = _ZoneShape(coverage.simplified())
            overlay.setPen(pen)
            fill = QColor(color)
            fill.setAlpha(65)
            overlay.setBrush(QBrush(fill, Qt.BrushStyle.BDiagPattern))
            # A pale solid background plus hatching resembles the reference sheet.
            overlay.setData(2, QColor(color).name())
            overlay._zone_connection_keys = exact_keys
            self._add_zone_overlay(overlay, tooltip, zone["id"])

    def _add_zone_overlay(self, overlay, name, zone_id=None):
        overlay.setZValue(-0.5)
        overlay.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        overlay.setToolTip(name)
        overlay.setData(0, "protection-zone-overlay")
        overlay.setData(1, zone_id)
        self.workspace_scene.addItem(overlay)
        overlay.setVisible(self._zones_visible and self.circuit_show_cb.isChecked())
        self._zone_overlays.append(overlay)


    def _on_create_component_clicked(self):
        """
        Open the Create Component popup (from customWidgetTool.py). On
        accept, register the new component as an EQUIPMENT_DEFS entry (so
        it appears in the Equipment Library) and add a matching list entry
        so it can be dragged into the sandbox like any built-in symbol.
        """
        dialog = ComponentDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        data = dialog.component_data()
        name = data["name"]
        symbol_key = str(data.get("symbol_type", "custom"))
        if not name:
            QMessageBox.warning(self, messages.SUBSTATION_GUI4_CREATE_COMPONENT, messages.SUBSTATION_GUI4_PLEASE_ENTER_A_COMPONENT_NAME)
            return

        # Bus only sends Rating; other types send coil / motor currents.
        # Use .get() so neither branch KeyErrors on the other's fields.
        properties = {
            "rating_kv": data.get("Rating", 0),
            "trip_coil_1_a": data.get("TripCoil1", 0),
            "trip_coil_2_a": data.get("TripCoil2", 0),
            "close_coil_a": data.get("CloseCoil", 0),
            "motor_inrush_a": data.get("MotorInrushCurrent", 0),
            "motor_run_a": data.get("MotorRunCurrent", 0),
            "symbol_type": symbol_key,
        }
        if not properties["rating_kv"]:
            properties.pop("rating_kv")
        if symbol_key == "surge_arrester":
            properties = {key: value for key, value in properties.items()
                          if key in {"rating_kv", "symbol_type"}}
        elif symbol_key in {"xfmr_2w", "xfmr_3w", "pt"}:
            properties = {key: value for key, value in properties.items()
                          if key in {"motor_inrush_a", "motor_run_a", "symbol_type"}}
        elif symbol_key == "incoming_line":
            properties = {"symbol_type": symbol_key}

        slug = "".join(ch if ch.isalnum() else "_" for ch in name.strip().lower())
        equip_id = f"custom_{slug}" if slug else f"custom_{len(EQUIPMENT_DEFS)}"
        base_id = equip_id
        suffix = 1
        while equip_id in EQUIPMENT_DEFS:
            suffix += 1
            equip_id = f"{base_id}_{suffix}"

        EQUIPMENT_DEFS[equip_id] = {
            "label": name,
            "definition": {"symbol": symbol_key, "name": name, "properties": properties},
            "factory": functools.partial(
                make_user_equipment,
                symbol_key,
                name,
                properties,
            ),
        }

        item = QListWidgetItem(name)
        item.setData(Qt.ItemDataRole.UserRole, equip_id)
        self.equipment_list.addItem(item)
        self._mark_modified()

        glyph = next(
            (label for key, label in SYMBOL_TYPE_CHOICES if key == symbol_key),
            symbol_key,
        )
        if hasattr(self, "footer_status_label"):
            self.footer_status_label.setText(
                f"Added '{name}' ({glyph}) to the Equipment Library"
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "workspace_view") and getattr(self, "_workspace_original", None):
            self.workspace_view.fitInView(self.workspace_scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def on_import_pdf_clicked(self):
        """Render the first page of a PDF as the canvas background."""
        pdf_path, _ = QFileDialog.getOpenFileName(self, "Select PDF", "", "PDF Files (*.pdf)")
        if not pdf_path:
            return

        try:
            background = render_first_page(pdf_path)
        except PdfBackgroundError as error:
            if hasattr(self, "footer_status_label"):
                self.footer_status_label.setText(messages.SUBSTATION_GUI4_IMPORT_FAILED.format(error))
            QMessageBox.warning(self, "Import PDF", str(error))
            return
        # PDF coordinates are points (72 per inch). Converting them to the
        # grid's scene scale makes a 48 × 36 inch sheet 2400 × 1800 units.
        pm = background.pixmap
        scene_width, scene_height = background.scene_width, background.scene_height

        self._workspace_original = pm
        self.pdf_path = str(Path(pdf_path).resolve())
        fit_layout = any(isinstance(item, OneLineSymbolItem) for item in self.workspace_scene.items())
        if hasattr(self, "workspace_view"):
            self.workspace_view.set_background_pixmap(
                pm,
                scene_width=scene_width,
                scene_height=scene_height,
                fit_existing_sheet=fit_layout,
            )
        if hasattr(self, "pdf_show_cb"):
            self.pdf_show_cb.setEnabled(True)
            self.pdf_show_cb.setChecked(True)
            self.pdf_show_cb.setToolTip("Show or hide the imported PDF background")
        if hasattr(self, "footer_status_label"):
            sheet_width = scene_width / SCENE_UNITS_PER_INCH
            sheet_height = scene_height / SCENE_UNITS_PER_INCH
            self.footer_status_label.setText(
                f"Imported: {pdf_path} "
                + ("(fitted to layout sheet)" if fit_layout else f"({sheet_width:g} × {sheet_height:g} in)")
                + (" — page 1 only" if background.page_count > 1 else "")
            )
        self._mark_modified()
        if background.page_count > 1:
            QMessageBox.information(self, "Import PDF", messages.PDF_BACKGROUND_FIRST_PAGE_ONLY.format(
                Path(pdf_path).name, background.page_count))

    def _on_selection_changed(self):
        """Update the properties panel when the user selects a symbol or wire."""
        if not hasattr(self, "workspace_scene"):
            return
        items = self.workspace_scene.selectedItems()
        breaker = items[0] if len(items) == 1 and isinstance(items[0], OneLineSymbolItem) and items[0].equip_type == "breaker" else None
        for widget in self._breaker_widgets:
            widget.setVisible(breaker is not None)
        if breaker is not None:
            settings = breaker_settings({"id": breaker.instance_id, "properties": self._symbol_properties(breaker)},
                                        self.protection_zones, self._default_supply())
            for key, field in self.breaker_fields.items():
                field.blockSignals(True)
                if key.endswith("_supply"):
                    self._fill_supply_field(field, settings[key])
                elif isinstance(field, QComboBox):
                    field.setCurrentIndex(field.findData(settings[key]))
                elif isinstance(field, QSpinBox):
                    field.setValue(settings[key])
                field.blockSignals(False)
        if len(items) != 1:
            self.prop_type.setText("—")
            self.prop_name.setReadOnly(True)
            self.prop_name.setText("—")
            self.prop_status.setEnabled(False)
            self._set_bus_property_mode(False)
            self._clear_custom_component_properties()
            return

        item = items[0]
        if isinstance(item, OneLineSymbolItem):
            self.prop_name.setReadOnly(False)
            self.prop_name.blockSignals(True)
            self.prop_name.setText(item.visible_id())
            self.prop_name.blockSignals(False)
        if isinstance(item, BusItem) or (isinstance(item, OneLineSymbolItem) and item.equip_type == "surge_arrester"):
            self.prop_type.setText(
                BUILTIN_SYMBOLS.get(item.equip_type, {}).get("label", "Bus")
            )
            self.prop_status.setEnabled(False)
            self._set_bus_property_mode(True)
            self.prop_voltage_label.setText("MCOV (kV):" if item.equip_type == "surge_arrester" else "Voltage (kV):")
            props = getattr(item, "properties", None)
            rating = props.get("rating_kv") if isinstance(props, dict) else None
            self.prop_voltage.blockSignals(True)
            self.prop_voltage.setText("" if rating is None else f"{rating:g}")
            self.prop_voltage.blockSignals(False)
        elif isinstance(item, OneLineSymbolItem):
            self.prop_type.setText(item.label)
            self.prop_status.setEnabled(True)
            self._set_bus_property_mode(False)
            self._set_custom_component_properties(self._symbol_properties(item))
            symbol_type = getattr(item, "properties", {}).get("symbol_type", item.equip_type)
            if item.equip_type in {"incoming_line", "junction"} or symbol_type == "ground":
                # No status or current applies: junctions only join wires, and a
                # ground or line end never carries an operating load.
                for widget in self._non_bus_property_widgets:
                    widget.setVisible(False)
            else:
                # Offer the current fields Create Component offers for this type.
                # Transformers and PTs record motor currents only, which never
                # enter the DC calculation. They, CTs and line traps have no
                # status: only switching devices open and close.
                offered = current_fields_for(symbol_type)
                shown = set() if symbol_type in {"xfmr_2w", "xfmr_3w", "pt", "ct", "line_trap"} else {
                    self.prop_status_label, self.prop_status}
                for key, label, field in self._current_property_rows():
                    if key in offered:
                        shown.update((label, field))
                for widget in self._non_bus_property_widgets:
                    widget.setVisible(widget in shown)
        elif isinstance(item, ConnectionItem):
            self.prop_type.setText("Connection")
            self.prop_name.setReadOnly(True)
            self.prop_status.setEnabled(False)
            self.prop_name.setText(
                f"{item.from_item.visible_id()}:{item.from_port} → "
                f"{item.to_item.visible_id()}:{item.to_port}"
            )
            self._set_bus_property_mode(False)
            self._clear_custom_component_properties()
        else:
            self.prop_type.setText(type(item).__name__)
            self.prop_name.setReadOnly(True)
            self.prop_status.setEnabled(False)
            self._set_bus_property_mode(False)
            self._clear_custom_component_properties()

    def _on_property_id_changed(self, text: str):
        """The id typed in the properties panel is drawn beside the symbol."""
        if not hasattr(self, "workspace_scene"):
            return
        selected = self.workspace_scene.selectedItems()
        if len(selected) != 1 or not isinstance(selected[0], OneLineSymbolItem):
            return
        new_id = text.strip()
        if not new_id or new_id == "—":
            self._on_selection_changed()
            return
        symbol = selected[0]
        if new_id == symbol.visible_id():
            return
        if symbol_kind(symbol) not in UNNAMED_KINDS:
            taken = {id_key(item.visible_id()) for item in self.workspace_scene.items()
                     if isinstance(item, OneLineSymbolItem) and item is not symbol
                     and symbol_kind(item) not in UNNAMED_KINDS}
            if id_key(new_id) in taken:
                self.footer_status_label.setText(messages.SUBSTATION_GUI4_ID_ALREADY_USED.format(new_id))
                self._on_selection_changed()
                return
        self._edit_property(symbol, "display_id", new_id)

    def _on_breaker_setting_changed(self, key):
        symbol = self._selected_editable_symbol()
        if symbol is None or symbol.equip_type != "breaker":
            return
        field = self.breaker_fields[key]
        value = field.currentData() if isinstance(field, QComboBox) else field.value() if isinstance(field, QSpinBox) else field.text().strip()
        if value is None or value == "":
            self.footer_status_label.setText("Choose a DC supply for this breaker load")
            self._on_selection_changed()
            return
        settings = breaker_settings({"id": symbol.instance_id, "properties": self._symbol_properties(symbol)},
                                    self.protection_zones, self._default_supply())
        settings[key] = value
        # Materialize compatible legacy defaults together, making this equipment
        # authoritative for every zone. One Undo restores the entire edit.
        changes = [(name, val) for name, val in settings.items()
                   if val != "" and symbol.properties.get(name) != val]
        if changes:
            self.undo_stack.beginMacro(f"Edit {symbol.visible_id()} breaker settings")
            for name, val in changes:
                self.undo_stack.push(EditPropertyCommand(symbol, name, val, self._on_selection_changed))
            self.undo_stack.endMacro()

    def _edit_property(self, symbol, key, value):
        old = symbol.display_id if key == "display_id" else getattr(symbol, "properties", {}).get(key)
        if old != value:
            self.undo_stack.push(EditPropertyCommand(symbol, key, value, self._on_selection_changed))
        else:
            self._on_selection_changed()

    def _symbol_properties(self, symbol: OneLineSymbolItem) -> dict:
        props = getattr(symbol, "properties", None)
        if not isinstance(props, dict):
            props = {}
            symbol.properties = props
        return props

    def _selected_editable_symbol(self) -> OneLineSymbolItem | None:
        if not hasattr(self, "workspace_scene"):
            return None
        selected = self.workspace_scene.selectedItems()
        if len(selected) != 1 or not isinstance(selected[0], OneLineSymbolItem):
            return None
        if isinstance(selected[0], BusItem):
            return None
        symbol_type = (getattr(selected[0], "properties", None) or {}).get("symbol_type", selected[0].equip_type)
        if selected[0].equip_type in {"incoming_line", "junction"} or symbol_type == "ground":
            return None  # These have no status or current fields.
        return selected[0]

    def _on_property_status_changed(self, text: str):
        """Store the status chosen for the selected component.

        If the new status cuts equipment off from zones it has loads in (for
        example, opening a disconnect between a breaker and its line), ask
        whether to remove those loads. One Undo restores both changes.
        """
        symbol = self._selected_editable_symbol()
        if symbol is None or text in ("", "—"):
            return
        if getattr(symbol, "properties", {}).get("status") == text:
            return
        before = self._cut_off_loads()
        self.undo_stack.beginMacro(f"Set {symbol.visible_id()} to {text}")
        restored = []
        try:
            self._edit_property(symbol, "status", text)
            zones = copy.deepcopy(self.protection_zones)
            added = {key: names for key, names in self._cut_off_loads().items() if key not in before}
            if added and self._ask_remove_cut_off_loads(symbol.visible_id(), text, added):
                for index, zone in enumerate(zones):
                    cut = {device for zone_id, device in added if zone_id == zone["id"]}
                    if cut:
                        zones[index] = set_aside_loads(zone, cut)
            # Loads set aside when equipment was cut off come back once it is reconnected.
            if any(zone.get("cut_off_actions") for zone in zones):
                netlist = self._protection_netlist()
                labels = {c["id"]: c.get("label") or c["id"] for c in netlist["components"]}
                for index, zone in enumerate(zones):
                    try:
                        zones[index], devices = restore_loads(netlist, zone)
                    except (ValueError, TypeError):
                        continue  # Problems with the zone are reported by the evaluation.
                    restored += [f"{labels.get(device, device)} in {zone['name']}" for device in devices]
            if zones != self.protection_zones:
                self.undo_stack.push(ReplaceZonesCommand(
                    {"zones": self.protection_zones}, {"zones": zones}, self._apply_study_settings))
        finally:
            self.undo_stack.endMacro()
        if restored:
            self.footer_status_label.setText(messages.CUT_OFF_RESTORED.format(", ".join(restored)))

    def _cut_off_loads(self):
        """{(zone ID, device ID): (zone name, device ID shown)} for equipment
        that has loads in a zone the drawing no longer connects it to."""
        if not self.protection_zones:
            return {}
        try:
            netlist = self._protection_netlist()
            found = cut_off_devices(netlist, self.protection_zones)
        except (ValueError, TypeError):
            return {}  # Problems with the zones are reported by the evaluation.
        labels = {component["id"]: component.get("label") or component["id"]
                  for component in netlist["components"]}
        names = {zone["id"]: zone["name"] for zone in self.protection_zones}
        return {(zone_id, device): (names[zone_id], labels.get(device, device))
                for zone_id, devices in found.items() for device in devices}

    def _ask_remove_cut_off_loads(self, switch, status, cut_off):
        """True to remove the loads, False to keep them for review."""
        listed = "\n".join(f"• {device} from {zone}" for zone, device in sorted(cut_off.values()))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(messages.CUT_OFF_PROMPT_TITLE)
        box.setText(messages.CUT_OFF_PROMPT_TEXT.format(switch, status, listed))
        box.setInformativeText(messages.CUT_OFF_PROMPT_DETAIL)
        remove = box.addButton(messages.CUT_OFF_PROMPT_REMOVE, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(messages.CUT_OFF_PROMPT_KEEP, QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(remove)
        box.exec()
        return box.clickedButton() is remove

    def _current_property_rows(self):
        """(property key, label, field) for each current row of the panel."""
        return (
            ("trip_coil_1_a", self.prop_trip_coil_1_label, self.prop_trip_coil_1),
            ("trip_coil_2_a", self.prop_trip_coil_2_label, self.prop_trip_coil_2),
            ("close_coil_a", self.prop_close_coil_label, self.prop_close_coil),
            ("motor_inrush_a", self.prop_motor_inrush_label, self.prop_motor_inrush),
            ("motor_run_a", self.prop_motor_run_label, self.prop_motor_run),
        )

    def _on_numeric_property_changed(self, key: str, text: str):
        """Store a typed amp value on the selected component."""
        symbol = self._selected_editable_symbol()
        if symbol is None:
            return
        symbol_type = (getattr(symbol, "properties", None) or {}).get("symbol_type", symbol.equip_type)
        if key not in current_fields_for(symbol_type):
            return  # This type has no such field.
        raw = text.strip()
        try:
            value = float(raw) if raw else 0.0
            if not math.isfinite(value) or not 0 <= value <= MAX_DEVICE_CURRENT_A:
                raise ValueError
        except ValueError:
            self.footer_status_label.setText(
                messages.SUBSTATION_GUI4_CURRENT_OUTSIDE_RANGE.format(MAX_DEVICE_CURRENT_A))
            self._on_selection_changed()
            return
        # "-0" is zero; do not store a negative zero.
        self._edit_property(symbol, key, value + 0.0)

    def _on_property_voltage_changed(self, text: str):
        """Store a typed bus voltage and refresh the rating drawn on the bar."""
        if not hasattr(self, "workspace_scene"):
            return
        selected = self.workspace_scene.selectedItems()
        if len(selected) != 1 or not isinstance(selected[0], OneLineSymbolItem) or selected[0].equip_type not in {"bus", "surge_arrester"}:
            return
        bus = selected[0]
        raw = text.strip().lower().removesuffix("kv").strip()
        if not raw:
            rating = None
        else:
            try:
                rating = float(raw)
                if not math.isfinite(rating) or rating <= 0:
                    raise ValueError
            except ValueError:
                self.footer_status_label.setText(messages.SUBSTATION_GUI4_BUS_VOLTAGE_MUST_BE_A_FINITE_POSITIVE_NUMBER_OR)
                self._on_selection_changed()
                return
        self._edit_property(bus, "rating_kv", rating)

    def _set_bus_property_mode(self, is_bus: bool):
        """A bus shows voltage only. Other selections keep the coil fields."""
        for widget in self._non_bus_property_widgets:
            widget.setVisible(not is_bus)
        self.prop_voltage_label.setVisible(is_bus)
        self.prop_voltage.setVisible(is_bus)
        if not is_bus:
            self.prop_voltage.blockSignals(True)
            self.prop_voltage.setText("—")
            self.prop_voltage.blockSignals(False)

    def _set_custom_component_properties(self, properties: dict):
        """Fill status and the current rows from the selected component."""
        self._enable_component_property_fields()
        status = str(properties.get("status", "Closed"))
        fields = (
            (self.prop_trip_coil_1, properties.get("trip_coil_1_a", 0)),
            (self.prop_trip_coil_2, properties.get("trip_coil_2_a", 0)),
            (self.prop_close_coil, properties.get("close_coil_a", 0)),
            (self.prop_motor_inrush, properties.get("motor_inrush_a", 0)),
            (self.prop_motor_run, properties.get("motor_run_a", 0)),
        )
        self.prop_status.blockSignals(True)
        # Saved layouts also use "Normally open"; match regardless of capitals and spacing.
        wanted = " ".join(str(status).split()).casefold()
        index = next((i for i in range(self.prop_status.count())
                      if self.prop_status.itemText(i).casefold() == wanted), 0)
        self.prop_status.setCurrentIndex(index)
        self.prop_status.blockSignals(False)
        for field, value in fields:
            field.blockSignals(True)
            field.setText(f"{value:g}" if isinstance(value, (int, float)) else str(value))
            field.blockSignals(False)

    def _clear_custom_component_properties(self):
        """Reset the Trip Coil / Motor Current rows for non-component selections."""
        self.prop_status.blockSignals(True)
        self.prop_status.setCurrentIndex(0)
        self.prop_status.blockSignals(False)
        for field in (
            self.prop_trip_coil_1,
            self.prop_trip_coil_2,
            self.prop_close_coil,
            self.prop_motor_inrush,
            self.prop_motor_run,
        ):
            field.blockSignals(True)
            field.setReadOnly(True)
            field.setText("—")
            field.blockSignals(False)

    def _enable_component_property_fields(self):
        for field in (
            self.prop_trip_coil_1,
            self.prop_trip_coil_2,
            self.prop_close_coil,
            self.prop_motor_inrush,
            self.prop_motor_run,
        ):
            field.setReadOnly(False)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Open the substation design window."""
    app = QApplication(sys.argv)
    app.setFont(ui_font())
    app.setWindowIcon(QIcon(str(GFT_ICON_PATH)))

    window = SubstationGuiMockup()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
