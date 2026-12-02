# Checks editing, layout persistence, breaker properties, copy/paste, library loading, and report export in a headless GUI.

"""Headless regression tests for layout and calculation workflows.

Run with QT_QPA_PLATFORM=offscreen and python -m unittest discover -s tests.
"""

import functools
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtCore import Qt, QMimeData
from PySide6.QtTest import QTest
from PySide6.QtGui import QEnterEvent, QFontDatabase, QWheelEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from gft_opto.gui.commands import AddEquipmentCommand, SplitWireCommand
from gft_opto.gui.layout_io import build_scene, scene_data, library_from_layout
from gft_opto.gui.substation_gui import SubstationGuiMockup
from gft_opto.gui.symbols import (
    BusItem, CircuitBreakerItem, ConnectionItem, EQUIPMENT_DEFS, OneLineSymbolItem,
    make_user_equipment, CurrentTransformerItem, GroundItem, JunctionItem,
)
from gft_opto.logic.protection_study import topology_signature, configuration_signature
from gft_opto.gui.zone_dialog import ZoneDialog
from gft_opto.gui.workspace import COMPONENT_CLIPBOARD_MIME
from gft_opto.logic.netlist_manager import build_netlist, export_netlist_json


class GuiWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        # The Windows offscreen plugin has no system fonts unless registered.
        if not QFontDatabase.families():
            font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
            if font.exists():
                QFontDatabase.addApplicationFont(str(font))

    def setUp(self):
        EQUIPMENT_DEFS.clear()
        self.window = SubstationGuiMockup()
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.app.clipboard().clear()
        self.window._saved_snapshot = self.window._layout_data()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def add_breaker(self):
        item = CircuitBreakerItem()
        self.window.undo_stack.push(AddEquipmentCommand(self.window.workspace_scene, item))
        item.setSelected(True)
        return item

    def test_wheel_over_properties_scrolls_panel_without_editing_equipment(self):
        w = self.window
        breaker = self.add_breaker()
        w.resize(1000, 700)
        w.show()
        self.app.processEvents()
        scrollbar = w.properties_scroll.verticalScrollBar()
        self.assertGreater(scrollbar.maximum(), 0)
        editors = [w.prop_status, w.prop_trip_coil_1, *w.breaker_fields.values(),
                   w.breaker_fields["pole_count"].lineEdit()]
        for focused in (False, True):
            for editor in editors:
                with self.subTest(editor=editor, focused=focused):
                    scrollbar.setValue(0)
                    editor.setFocus() if focused else w.workspace_view.setFocus()
                    before = dict(breaker.properties)
                    undo_count = w.undo_stack.count()
                    point = editor.rect().center()
                    event = QWheelEvent(QPointF(point), QPointF(editor.mapToGlobal(point)),
                        QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
                    QApplication.sendEvent(editor, event)
                    self.assertGreater(scrollbar.value(), 0)
                    self.assertEqual(breaker.properties, before)
                    self.assertEqual(w.undo_stack.count(), undo_count)

    def test_all_panel_corners_resize_and_only_paint_on_hover(self):
        from PySide6.QtCore import QEvent
        w = self.window
        w.resize(1000, 900)
        w.show()
        self.assertTrue(QTest.qWaitForWindowExposed(w))
        self.app.processEvents()
        for panel in (w.equipment_panel, w.sandbox_panel, w.properties_panel, w.analysis_panel):
            self.assertEqual(set(panel.grips), {"top_left", "top_right", "bottom_left", "bottom_right"})
            for corner, grip in panel.grips.items():
                with self.subTest(panel=panel.minimized_bar.text(), corner=corner):
                    # Keep every column above its minimum even on a 1000 px
                    # Windows runner. A panel already at its minimum cannot shrink.
                    w.main_splitter.setSizes([200, 350, 400])
                    w.right_splitter.setSizes([295, 394])
                    panel.left_inset = panel.right_inset = panel.top_inset = 0
                    panel.content_height = None
                    self.app.processEvents()
                    panel._position_content()
                    QApplication.sendEvent(grip, QEvent(QEvent.Type.Leave))
                    unhovered = grip.grab().toImage()
                    QApplication.sendEvent(grip, QEnterEvent(QPointF(), QPointF(), QPointF()))
                    self.assertNotEqual(grip.grab().toImage(), unhovered)
                    QApplication.sendEvent(grip, QEvent(QEvent.Type.Leave))
                    self.assertEqual(grip.grab().toImage(), unhovered)
                    size = panel.content.size()
                    delta = QPoint(20 if corner.endswith("left") else -20,
                                   20 if corner.startswith("top") else -20)
                    point = grip.rect().center()
                    target = grip.mapToGlobal(point) + delta
                    QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=point)
                    QTest.mouseMove(grip, grip.mapFromGlobal(target), delay=20)
                    QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=grip.mapFromGlobal(target))
                    self.app.processEvents()
                    self.assertLess(panel.content.width(), size.width())
                    self.assertLess(panel.content.height(), size.height())
                    self.assertTrue(panel.rect().contains(panel.content.geometry()))

    def test_right_panel_corner_drag_respects_minimum_width(self):
        w = self.window
        w.resize(1000, 900)
        w.show()
        self.assertTrue(QTest.qWaitForWindowExposed(w))
        self.app.processEvents()
        w.main_splitter.setSizes([300, 600, 0])
        right = w.main_splitter.widget(2)
        minimum_width = right.width()
        self.assertEqual(minimum_width, right.minimumWidth())
        for panel in (w.properties_panel, w.analysis_panel):
            grip = panel.grips["top_left"]
            point = grip.rect().center()
            target = grip.mapToGlobal(point) + QPoint(40, 0)
            QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=point)
            QTest.mouseMove(grip, grip.mapFromGlobal(target), delay=20)
            QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=grip.mapFromGlobal(target))
            self.app.processEvents()
            self.assertEqual(right.width(), minimum_width)
            self.assertTrue(panel.rect().contains(panel.content.geometry()))

    def test_panel_handle_click_minimizes_and_restores_without_editing_the_study(self):
        w = self.window
        breaker = self.add_breaker()
        self.commit_current("10")
        self.assign_test_zone(breaker)
        w._on_run_evaluation_clicked()
        w.resize(1500, 900)
        w.show()
        self.assertTrue(QTest.qWaitForWindowExposed(w))
        self.app.processEvents()
        before, result, undo_count = w._layout_data(), w.last_result, w.undo_stack.count()
        for panel in (w.equipment_panel, w.sandbox_panel, w.properties_panel, w.analysis_panel):
            with self.subTest(panel=panel.minimized_bar.text()):
                size = panel.content.size()
                QTest.mouseClick(panel.grip, Qt.MouseButton.LeftButton)
                self.app.processEvents()
                self.assertTrue(panel.is_minimized)
                self.assertFalse(panel.content.isVisible())
                self.assertTrue(panel.minimized_bar.isVisible())
                if panel.title_source is not None:
                    original, minimized = panel.title_source.font(), panel.minimized_bar.font()
                    self.assertEqual(minimized.family(), original.family())
                    self.assertEqual(minimized.pointSizeF(), original.pointSizeF())
                    self.assertEqual(minimized.bold(), original.bold())
                    self.assertEqual(minimized.italic(), original.italic())
                self.assertTrue(panel.grip.isVisible())
                self.assertLessEqual(panel.minimized_bar.height(), 32)
                QTest.mouseClick(panel.grips["top_right"], Qt.MouseButton.LeftButton)
                self.app.processEvents()
                self.assertFalse(panel.is_minimized)
                self.assertTrue(panel.content.isVisible())
                self.assertFalse(panel.minimized_bar.isVisible())
                self.assertEqual(panel.content.size(), size)
        panels = (w.equipment_panel, w.sandbox_panel, w.properties_panel, w.analysis_panel)
        for panel in panels:
            QTest.mouseClick(panel.grip, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        self.assertTrue(all(panel.is_minimized and panel.grip.isVisible() for panel in panels))
        for panel in reversed(panels):
            QTest.mouseClick(panel.grip, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        for panel in panels:
            self.assertFalse(panel.is_minimized)
            self.assertTrue(panel.content.isVisible())
            self.assertTrue(panel.rect().contains(panel.content.geometry()))
        self.assertEqual(w._layout_data(), before)
        self.assertIs(w.last_result, result)
        self.assertEqual(w.undo_stack.count(), undo_count)

    def test_panel_corners_resize_both_dimensions_without_changing_the_study(self):
        w = self.window
        breaker = self.add_breaker()
        self.commit_current("10")
        self.assign_test_zone(breaker)
        w._on_run_evaluation_clicked()
        w.resize(1500, 900)
        w.show()
        w.activateWindow()
        self.assertTrue(QTest.qWaitForWindowExposed(w))
        self.app.processEvents()
        before = w._layout_data()
        result = w.last_result
        undo_count = w.undo_stack.count()
        for name, panel, delta in (
                ("equipment", w.equipment_panel, QPoint(40, -40)),
                ("sandbox", w.sandbox_panel, QPoint(-40, -40)),
                ("properties", w.properties_panel, QPoint(-30, -40)),
                ("analysis", w.analysis_panel, QPoint(-30, 40))):
            with self.subTest(panel=name):
                size = panel.content.size()
                handle = panel.grip
                self.assertIn(handle.cursor().shape(),
                              (Qt.CursorShape.SizeFDiagCursor, Qt.CursorShape.SizeBDiagCursor))
                point = handle.rect().center()
                target = handle.mapToGlobal(point) + delta
                QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=point)
                QTest.mouseMove(handle, handle.mapFromGlobal(target), delay=20)
                QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=handle.mapFromGlobal(target))
                self.app.processEvents()
                self.assertNotEqual(panel.content.width(), size.width())
                self.assertNotEqual(panel.content.height(), size.height())
                self.assertFalse(panel.is_minimized)
                self.assertTrue(panel.rect().contains(panel.content.geometry()))
                self.assertTrue(panel.grip.isVisible())
        self.assertEqual(w._layout_data(), before)
        self.assertIs(w.last_result, result)
        self.assertEqual(w.undo_stack.count(), undo_count)
        for splitter in (w.main_splitter, w.right_splitter):
            splitter.setSizes([0] * splitter.count())
            self.assertTrue(all(size > 0 for size in splitter.sizes()))
        self.app.processEvents()
        for panel in (w.equipment_panel, w.sandbox_panel, w.properties_panel, w.analysis_panel):
            self.assertTrue(panel.rect().contains(panel.content.geometry()))

    def test_passive_component_creation_excludes_operating_loads(self):
        from gft_opto.gui.custom_widget_tool import ComponentDialog
        dialog = ComponentDialog(self.window)
        dialog.symbol_combo.setCurrentIndex(dialog.symbol_combo.findData("surge_arrester"))
        self.assertEqual(dialog.form.labelForField(dialog.rating_spin).text(), "MCOV (kV):")
        dialog.rating_spin.setValue(88)
        self.assertEqual(dialog.component_data()["Rating"], 88)
        self.assertNotIn("TripCoil1", dialog.component_data())
        self.assertNotIn("MotorInrushCurrent", dialog.component_data())
        dialog.symbol_combo.setCurrentIndex(dialog.symbol_combo.findData("bus"))
        self.assertEqual(dialog.form.labelForField(dialog.rating_spin).text(), "Rating (kV):")
        dialog.symbol_combo.setCurrentIndex(dialog.symbol_combo.findData("ground"))
        self.assertNotIn("TripCoil1", dialog.component_data())
        self.assertTrue(dialog.trip_coil_1_spin.isHidden())
        dialog.deleteLater()

    def test_creation_uses_required_id_for_name_and_label_through_save_and_rename(self):
        from gft_opto.gui.custom_widget_tool import ComponentDialog
        w = self.window
        dialog = ComponentDialog(w)
        self.assertEqual(dialog.form.labelForField(dialog.id_edit).text(), "Component ID:")
        self.assertFalse(dialog.ok_button.isEnabled())
        dialog.id_edit.setText("   ")
        self.assertFalse(dialog.ok_button.isEnabled())
        dialog.id_edit.setText(" CB-101 ")
        self.assertTrue(dialog.ok_button.isEnabled())
        dialog.symbol_combo.setCurrentIndex(dialog.symbol_combo.findData("ct"))
        self.assertEqual(dialog.component_name(), "CB-101")
        dialog.symbol_combo.setCurrentIndex(dialog.symbol_combo.findData("breaker"))
        with patch("gft_opto.gui.substation_gui.ComponentDialog", return_value=dialog), \
             patch.object(dialog, "exec", return_value=dialog.DialogCode.Accepted):
            w._on_create_component_clicked()
        meta = next(entry for entry in EQUIPMENT_DEFS.values() if entry["label"] == "CB-101")
        item = meta["factory"]()
        w.undo_stack.push(AddEquipmentCommand(w.workspace_scene, item))
        self.assertEqual(item.visible_id(), "CB-101")
        self.assertEqual(item.display_name, "CB-101")
        item.setSelected(True)
        w.prop_name.setText("CB-102")
        w.prop_name.editingFinished.emit()
        self.assertEqual(item.visible_id(), item.display_name)
        self.assertEqual(item.display_name, "CB-102")
        w.undo_stack.undo()
        self.assertEqual((item.visible_id(), item.display_name), ("CB-101", "CB-101"))
        w.undo_stack.redo()
        path = Path(self.temp.name) / "component-id.json"
        self.assertTrue(w.save_layout(path))
        self.assertTrue(w.open_layout(str(path)))
        loaded = next(symbol for symbol in w.workspace_scene.items() if isinstance(symbol, OneLineSymbolItem))
        self.assertEqual((loaded.visible_id(), loaded.display_name), ("CB-102", "CB-102"))
        dialog.deleteLater()

    def test_user_component_copies_and_additional_placements_have_matching_unique_ids(self):
        w = self.window
        first = make_user_equipment("breaker", "CB-101")
        w.undo_stack.push(AddEquipmentCommand(w.workspace_scene, first))
        second = make_user_equipment("breaker", "CB-101")
        w.workspace_view._assign_placement_id(second)
        w.undo_stack.push(AddEquipmentCommand(w.workspace_scene, second))
        self.assertEqual((second.visible_id(), second.display_name), ("CB-101 (2)", "CB-101 (2)"))
        first.setSelected(True)
        self.assertTrue(w.workspace_view.copy_selected())
        self.assertTrue(w.workspace_view.paste_components())
        copied = w.workspace_scene.selectedItems()[0]
        self.assertEqual((copied.visible_id(), copied.display_name), ("CB-101 (3)", "CB-101 (3)"))
        custom = make_user_equipment("custom", "AUX-1")
        self.assertEqual((custom.visible_id(), custom.display_name), ("AUX-1", "AUX-1"))

    def test_reference_incoming_lines_open_with_single_connected_terminal(self):
        from gft_opto.gui.custom_widget_tool import ComponentDialog
        dialog = ComponentDialog(self.window)
        dialog.symbol_combo.setCurrentIndex(dialog.symbol_combo.findData("incoming_line"))
        self.assertNotIn("TripCoil1", dialog.component_data())
        self.assertNotIn("Rating", dialog.component_data())
        path = Path(__file__).parent / "layouts" / "mvec_reference_one_line_draft.json"
        self.assertTrue(self.window.open_layout(str(path)))
        incoming = [i for i in self.window.workspace_scene.items()
                    if isinstance(i, OneLineSymbolItem) and i.equip_type == "incoming_line"]
        self.assertEqual(len(incoming), 2)
        for item in incoming:
            self.assertEqual(set(item.ports()), {"line"})
            self.assertEqual(len(item.connections()), 1)
        restored = build_scene(self.window._layout_data())
        self.assertEqual(sum(isinstance(i, OneLineSymbolItem) and i.equip_type == "incoming_line"
                             for i in restored.items()), 2)
        dialog.deleteLater()

    def commit_current(self, text):
        field = self.window.prop_trip_coil_1
        field.setText(text)
        field.editingFinished.emit()

    def assign_test_zone(self, breaker):
        w = self.window
        bus, ct, ground = BusItem(), CurrentTransformerItem(), GroundItem()
        for item in (bus, ct, ground):
            w.workspace_scene.addItem(item)
        for a, ap, b, bp in ((bus, "right", ct, "left"), (ct, "right", breaker, "left"), (breaker, "right", ground, "node")):
            w.workspace_scene.addItem(ConnectionItem(a, ap, b, bp))
        w.protection_zones = [{"id": "bus_zone", "name": "Test Bus Zone", "kind": "Bus",
            "seed": bus.instance_id, "boundary_cts": [ct.instance_id], "confirmed": True,
            "topology_signature": topology_signature(w._protection_netlist()),
            "actions": [{"component": breaker.instance_id, "load": "trip_coil_1_a", "stage": "Primary trip", "supply": "DC 1", "units": 1}]}]
        self.approve_current_zones()

    def approve_current_zones(self):
        """Simulate deliberate user review after fixture assignment/hardware edits."""
        for zone in self.window.protection_zones:
            zone["confirmed"] = True
            zone["topology_signature"] = topology_signature(self.window._protection_netlist())
            zone["configuration_signature"] = configuration_signature(zone)

    def test_live_evaluation_and_stale_results(self):
        w = self.window
        w._on_run_evaluation_clicked()
        self.assertIsNone(w.last_result)
        self.assertIn("No components", w.output_box.toPlainText())
        item = self.add_breaker()
        self.commit_current("12")
        self.assign_test_zone(item)
        w._on_run_evaluation_clicked()
        self.assertEqual(w.last_result["peak_current_A"], 12)
        self.assertIn(item.instance_id, [c["id"] for c in w.last_netlist["components"]])
        self.assertTrue(w.save_results_btn.isEnabled())
        self.commit_current("15")
        self.assertIsNone(w.last_result)
        self.assertFalse(w.save_results_btn.isEnabled())

    def test_property_validation_and_undo(self):
        w = self.window
        item = self.add_breaker()
        self.commit_current("12")
        self.commit_current("")
        self.assertEqual(item.properties["trip_coil_1_a"], 0)
        w.undo_stack.undo()
        self.assertEqual(item.properties["trip_coil_1_a"], 12)
        self.assertEqual(w.prop_trip_coil_1.text(), "12")
        w.undo_stack.redo()
        self.assertEqual(w.prop_trip_coil_1.text(), "0")
        for value in ("nan", "inf", "-1", "oops"):
            self.commit_current(value)
            self.assertEqual(item.properties["trip_coil_1_a"], 0)
            self.assertEqual(w.prop_trip_coil_1.text(), "0")
        w.prop_name.setText("CB-1")
        w.prop_name.editingFinished.emit()
        self.assertEqual(item.visible_id(), "CB-1")
        w.undo_stack.undo()
        self.assertEqual(item.visible_id(), item.instance_id)
        w.prop_status.setCurrentText("Open")
        self.assertEqual(item.properties["status"], "Open")
        w.undo_stack.undo()
        self.assertNotIn("status", item.properties)

    def test_round_trip_bus_branches_library_and_ids(self):
        w = self.window
        definition = {"symbol": "breaker", "name": "Custom Breaker",
                      "properties": {"symbol_type": "breaker", "trip_coil_1_a": 9}}
        EQUIPMENT_DEFS["custom_breaker"] = {"label": definition["name"], "definition": definition,
            "factory": functools.partial(make_user_equipment, "breaker", definition["name"], definition["properties"])}
        breaker = self.add_breaker()
        self.commit_current("12")
        breaker.set_rotation_deg(90)
        breaker.set_scale_factor(1.5)
        bus = BusItem()
        bus.set_end_base_x("left", -200)
        tap, _ = bus.add_tap(20)
        bus.properties["rating_kv"] = 36
        w.workspace_scene.addItem(bus)
        bus.setPos(500, 500)
        wire = ConnectionItem(breaker, "right", bus, tap)
        w.workspace_scene.addItem(wire)
        w.undo_stack.push(SplitWireCommand(w.workspace_scene, wire, QPointF(300, 300)))
        w.grid_opacity_slider.setValue(60)
        w.project_box.setText("Regression Project")
        path = Path(self.temp.name) / "layout.json"
        before = w._layout_data()
        before["library"] = library_from_layout(before)
        self.assertTrue(w.save_layout(path))
        w.undo_stack.clear()
        self.assertTrue(w.open_layout(str(path)))
        self.assertEqual(w._layout_data(), before)
        self.assertEqual(w.grid_opacity_slider.value(), 60)
        self.assertEqual(w.workspace_view._grid_item.opacity(), 0.6)
        self.assertEqual(w.equipment_list.count(), len(before["library"]))
        ids = {i.instance_id for i in w.workspace_scene.items() if isinstance(i, OneLineSymbolItem)}
        self.assertNotIn(CircuitBreakerItem().instance_id, ids)
        restored_bus = next(i for i in w.workspace_scene.items() if isinstance(i, BusItem))
        restored_bus.setSelected(True)
        w.prop_voltage.setText("69")
        w.prop_voltage.editingFinished.emit()
        self.assertEqual(restored_bus.properties["rating_kv"], 69)
        w.undo_stack.undo()
        self.assertEqual(restored_bus.properties["rating_kv"], 36)

    def test_invalid_open_preserves_current_scene(self):
        w = self.window
        self.add_breaker()
        original = w.workspace_scene
        data = w._layout_data()
        data["connections"] = [["missing", "left", "missing", "right"]]
        path = Path(self.temp.name) / "invalid.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        with patch.object(QMessageBox, "critical") as error:
            self.assertFalse(w.open_layout(str(path)))
            error.assert_called_once()
        self.assertIs(w.workspace_scene, original)

    def test_pdf_export_and_failure_feedback(self):
        w = self.window
        breaker = self.add_breaker()
        self.commit_current("18")
        self.assign_test_zone(breaker)
        w._on_run_evaluation_clicked()
        path = Path(self.temp.name) / "results.pdf"
        with patch("gft_opto.gui.substation_gui.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            w._on_save_results_clicked()
        self.assertGreater(path.stat().st_size, 0)
        with pymupdf.open(path) as document:
            pages = [page.get_text() for page in document]
        text = "".join(pages)
        ct_ids = [item.instance_id for item in w.workspace_scene.items()
                  if isinstance(item, CurrentTransformerItem)]
        self.assertIn("18", text)
        self.assertIn("DC Supplies", text)
        self.assertIn("Zone Summary", text)
        self.assertIn("Review", text)
        self.assertIn("Test Bus Zone", text)
        self.assertNotIn("bus_zone", text)
        self.assertIn("Primary trip", text)
        self.assertIn("DC 1", text)
        # Evaluation Output: each zone once, its stages and loads beneath it,
        # and a total for every stage. Zone membership is in the netlist PDF.
        self.assertIn("Evaluation Output", text)
        self.assertIn("Each configured zone is a separate fault event", text)
        for ct_id in ct_ids:
            self.assertNotIn(ct_id, text)
        self.assertNotIn("CT boundaries:", text)
        self.assertNotIn("Equipment:", text)
        self.assertNotIn("Load Breakdown", text)
        self.assertIn("Primary trip: 18 A across assigned supplies", text)
        self.assertIn("18 A × 1 = 18 A (DC 1)", text)
        self.assertIn("Stage total: 18 A", text)
        self.assertIn("Peak per supply among confirmed, complete configured zones:", text)
        self.assertNotIn("Appendix: Detected Topology Regions", text)
        self.assertNotIn("Annotated One-Line", text)
        self.assertIn("Results saved:", w.footer_status_label.text())
        annotated_path = Path(self.temp.name) / "annotated-one-line.pdf"
        drawn_text = []
        draw_text = OneLineSymbolItem._draw_centered_text

        def record_text(item, painter, rect, text):
            drawn_text.append((item, text))
            return draw_text(item, painter, rect, text)

        with patch("gft_opto.gui.substation_gui.QFileDialog.getSaveFileName", return_value=(str(annotated_path), "")), \
                patch.object(OneLineSymbolItem, "_draw_centered_text", record_text):
            w._on_save_annotated_one_line_pdf()
        # Equipment IDs are drawn on the diagram (as outlines, so no fonts are embedded).
        self.assertIn((breaker, breaker.visible_id()), drawn_text)
        self.assertGreater(annotated_path.stat().st_size, 0)
        with pymupdf.open(annotated_path) as document:
            self.assertEqual(document.page_count, 1)
            page_rect = document[0].rect
            # The page fits the drawing: the drawing spans most of the page in one
            # direction, and the orientation follows the drawing's shape.
            boxes = [path["rect"] for path in document[0].get_drawings()]
            drawn_width = max(b.x1 for b in boxes) - min(b.x0 for b in boxes)
            drawn_height = max(b.y1 for b in boxes) - min(b.y0 for b in boxes)
            self.assertGreater(max(drawn_width / page_rect.width, drawn_height / page_rect.height), 0.8)
            drawing = w._annotated_drawing_rect()
            self.assertEqual(page_rect.width > page_rect.height, drawing.width() >= drawing.height())
            self.assertFalse(document[0].get_fonts())
            self.assertEqual(document[0].get_text().strip(), "")
        self.assertEqual(breaker.display_id, "")
        self.assertTrue(breaker.show_name_label)
        self.assertFalse(breaker._labels_as_paths)
        bad_path = Path(self.temp.name) / "missing" / "results.pdf"
        with patch("gft_opto.gui.substation_gui.QFileDialog.getSaveFileName", return_value=(str(bad_path), "")), patch.object(QMessageBox, "critical") as error:
            w._on_save_results_clicked()
            error.assert_called_once()

    def test_incomplete_zone_pdf_calls_out_provisional_values_and_missing_currents(self):
        w = self.window
        breaker = self.add_breaker()
        self.assign_test_zone(breaker)
        w._on_run_evaluation_clicked()
        path = Path(self.temp.name) / "incomplete-results.pdf"
        with patch("gft_opto.gui.substation_gui.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            w._on_save_results_clicked()
        with pymupdf.open(path) as document:
            pages = [page.get_text() for page in document]
        self.assertIn("REVIEW REQUIRED", pages[0])
        self.assertIn("Review", pages[0])
        self.assertIn("current is missing", pages[0])
        self.assertIn("Test Bus Zone", pages[0])
        self.assertNotIn("bus_zone", "".join(pages))
        self.assertIn("Not calculated", pages[0])

    def test_netlist_pdf_export(self):
        w = self.window
        breaker = self.add_breaker()
        breaker.properties.update(trip_coil_1_a=12.0, coil_current_basis="per_mechanism",
                                  trip_coil_1_supply="DC 1", symbol_type="breaker")
        junction = JunctionItem()
        w.workspace_scene.addItem(junction)
        w.workspace_scene.addItem(ConnectionItem(breaker, "right", junction, "node"))
        path = Path(self.temp.name) / "netlist.pdf"
        with patch("gft_opto.gui.substation_gui.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            w._on_save_netlist_pdf()
        self.assertGreater(path.stat().st_size, 0)
        with pymupdf.open(path) as document:
            text = "".join(page.get_text() for page in document)
        self.assertIn("Netlist:", text)
        self.assertIn("Components: 1", text)
        self.assertNotIn("•", text)
        # Equipment only: no junction dots and no wiring list.
        self.assertNotIn(junction.instance_id, text)
        self.assertNotIn("Connections", text)
        # Readable property names with units in parentheses, readable values.
        for readable in ("Trip Coil 1 (A): 12", "Coil current basis: Per mechanism",
                         "Trip Coil 1 supply: DC 1", "Circuit Breaker"):
            self.assertIn(readable, text)
        for raw in ("trip_coil_1_a", "per_mechanism", "symbol_type", "Symbol:", "breaker\n"):
            self.assertNotIn(raw, text)
        # The Type column spells out abbreviated equipment types.
        from gft_opto.gui.pdf_export import type_label
        self.assertEqual(type_label("mos"), "Motor Operated Switch (MOS)")
        self.assertEqual(type_label("ct"), "Current Transformer (CT/BCT)")
        self.assertEqual(type_label("xfmr_2w"), "Transformer (2-winding)")
        self.assertEqual(type_label("custom_relay"), "Custom")
        self.assertIn("Netlist PDF saved:", w.footer_status_label.text())

    def test_netlist_json_import_rebuilds_diagram(self):
        w = self.window
        breaker = self.add_breaker()
        breaker.setPos(320, 460)
        breaker.set_rotation_deg(90)
        breaker.properties["trip_coil_1_a"] = 12
        expected_position = breaker.pos()
        bus = BusItem()
        tap, _ = bus.add_tap(0)
        bus.setPos(700, 500)
        w.workspace_scene.addItem(bus)
        w.workspace_scene.addItem(
            ConnectionItem(breaker, "left", bus, tap)
        )
        w.project_box.setText("Imported Project")
        path = Path(self.temp.name) / "netlist.json"
        export_netlist_json(build_netlist(w.workspace_scene, "Imported Project"), path)

        with patch.object(w, "_confirm_discard", return_value=True), patch.object(
            QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
        ):
            self.assertTrue(w.import_netlist_json(str(path)))

        imported = next(
            item for item in w.workspace_scene.items()
            if isinstance(item, CircuitBreakerItem)
        )
        self.assertEqual(w.project_box.text(), "Imported Project")
        self.assertIn("*", w.windowTitle())
        self.assertEqual(imported.pos(), expected_position)
        self.assertEqual(imported.rotation_deg, 90)
        self.assertEqual(imported.properties["trip_coil_1_a"], 12)
        imported_bus = next(
            item for item in w.workspace_scene.items() if isinstance(item, BusItem)
        )
        self.assertIn(tap, imported_bus.ports())
        self.assertEqual(
            sum(isinstance(item, ConnectionItem) for item in w.workspace_scene.items()),
            1,
        )

    def test_invalid_netlist_json_keeps_current_diagram(self):
        w = self.window
        breaker = self.add_breaker()
        original_scene = w.workspace_scene
        netlist = build_netlist(original_scene, "Invalid Project")
        netlist["connections"] = [{
            "id": "connection_1",
            "from": {"component": netlist["components"][0]["id"], "port": "left"},
            "to": {"component": netlist["components"][0]["id"], "port": "unknown"},
        }]
        path = Path(self.temp.name) / "invalid_netlist.json"
        export_netlist_json(netlist, path)

        with patch.object(QMessageBox, "critical") as error:
            self.assertFalse(w.import_netlist_json(str(path)))
        error.assert_called_once()
        self.assertIs(w.workspace_scene, original_scene)
        self.assertIn(breaker, w.workspace_scene.items())

    def test_unknown_netlist_component_type_is_rejected(self):
        w = self.window
        breaker = self.add_breaker()
        original_scene = w.workspace_scene
        netlist = build_netlist(original_scene, "Unsupported Project")
        netlist["components"][0]["type"] = "unknown_equipment"
        path = Path(self.temp.name) / "unsupported_netlist.json"
        export_netlist_json(netlist, path)

        with patch.object(QMessageBox, "critical") as error:
            self.assertFalse(w.import_netlist_json(str(path)))
        self.assertIn("unsupported type", error.call_args.args[2])
        self.assertIs(w.workspace_scene, original_scene)
        self.assertIn(breaker, w.workspace_scene.items())

    def test_multi_selection_and_initial_grid(self):
        w = self.window
        self.assertEqual(w.grid_opacity_slider.value(), 25)
        self.assertEqual(w.workspace_view._grid_item.opacity(), 0.25)
        a = self.add_breaker()
        b = self.add_breaker()
        a.setSelected(True)
        b.setSelected(True)
        self.assertTrue(w.prop_name.isReadOnly())
        self.assertTrue(w.prop_trip_coil_1.isReadOnly())

    def test_ribbon_tabs_and_open_layout_button_work(self):
        w = self.window
        w.show()
        self.assertEqual([w.ribbon.tabText(i).replace("&", "") for i in range(w.ribbon.count())],
                         ["File", "Edit", "View", "Analysis"])
        # Each command is on the tab the README describes. Whether the controls
        # can be reached at narrow window widths is checked in test_ribbon_overflow.py.
        pages = ((w.new_layout_btn, w.open_layout_btn, w.save_layout_btn, w.save_as_btn,
                  w.load_btn, w.import_netlist_btn, w.save_results_btn),
                 (w.undo_btn, w.redo_btn, w.copy_btn, w.paste_btn, w.delete_btn, w.rotate_btn,
                  w.create_component_btn),
                 (w.grid_show_cb, w.pdf_show_cb, w.circuit_show_cb, w.zones_show_cb,
                  w.grid_snap_cb, w.grid_opacity_slider),
                 (w.check_btn, w.zone_setup_btn, w.run_btn, w.expand_analysis_btn))
        for index, controls in enumerate(pages):
            w.ribbon.setCurrentIndex(index)
            self.app.processEvents()
            for control in controls:
                self.assertTrue(control.isVisible())
        self.assertTrue(any(action.shortcut().toString() == "Ctrl+O" for action in w.actions()))
        w.ribbon.setCurrentIndex(0)
        with patch("gft_opto.gui.substation_gui.QFileDialog.getOpenFileName", return_value=("", "")) as dialog:
            w.open_layout_btn.click()
            dialog.assert_called_once()

    def test_ribbon_undo_redo_follow_the_actual_edit_history(self):
        w = self.window
        w.ribbon.setCurrentIndex(1)
        self.assertFalse(w.undo_btn.isEnabled())
        self.assertFalse(w.redo_btn.isEnabled())
        breaker = self.add_breaker()
        self.assertTrue(w.undo_btn.isEnabled())
        w.undo_btn.click()
        self.assertIsNone(breaker.scene())
        self.assertFalse(w.undo_btn.isEnabled())
        self.assertTrue(w.redo_btn.isEnabled())
        w.redo_btn.click()
        self.assertIs(breaker.scene(), w.workspace_scene)
        self.assertEqual(w.undo_btn.text(), "Undo")

    def test_ribbon_view_controls_keep_working_after_changing_tabs(self):
        w = self.window
        breaker = self.add_breaker()
        w.ribbon.setCurrentIndex(2)
        w.grid_show_cb.click()
        self.assertFalse(w.workspace_view._grid_item.isVisible())
        w.circuit_show_cb.click()
        self.assertFalse(breaker.isVisible())
        w.zones_show_cb.click()
        self.assertFalse(w._zones_visible)
        w.grid_opacity_slider.setValue(60)
        w.grid_snap_cb.click()
        self.assertFalse(w.workspace_view._snap_to_grid)
        w.ribbon.setCurrentIndex(0)
        w.ribbon.setCurrentIndex(2)
        self.assertFalse(w.grid_show_cb.isChecked())
        self.assertEqual(w.workspace_view._grid_item.opacity(), 0.6)
        w.grid_snap_cb.setChecked(True)

    def test_ribbon_evaluation_commits_pending_property_edits(self):
        w = self.window
        w.show()
        w.activateWindow()
        breaker = self.add_breaker()
        w.ribbon.setCurrentIndex(3)
        w.prop_trip_coil_1.setFocus()
        w.prop_trip_coil_1.setText("17")
        self.app.processEvents()
        QTest.mouseClick(w.run_btn, Qt.MouseButton.LeftButton)
        self.assertEqual(breaker.properties["trip_coil_1_a"], 17)
        self.assertIsNotNone(w.last_result)

    def test_pdf_background_round_trip(self):
        w = self.window
        pdf_path = Path(self.temp.name) / "background.pdf"
        with pymupdf.open() as document:
            document.new_page(width=720, height=360)
            document.save(pdf_path)
        with patch("gft_opto.gui.substation_gui.QFileDialog.getOpenFileName", return_value=(str(pdf_path), "")):
            w.on_import_pdf_clicked()
        w.pdf_show_cb.setChecked(False)
        w.grid_snap_cb.setChecked(False)
        path = Path(self.temp.name) / "layout.json"
        self.assertTrue(w.save_layout(path))
        self.assertTrue(w.open_layout(str(path)))
        self.assertEqual(w.workspace_scene.sceneRect().width(), 500)
        self.assertTrue(w.workspace_view.has_pdf_background())
        self.assertFalse(w.workspace_view._background_item.isVisible())
        self.assertFalse(w.workspace_view._snap_to_grid)
        self.assertEqual(w.pdf_path, str(pdf_path.resolve()))

    def test_view_preferences_save_explicitly_without_masking_document_edits(self):
        w = self.window
        self.add_breaker()
        path = Path(self.temp.name) / "view-preferences.json"
        self.assertTrue(w.save_layout(path))
        w.grid_show_cb.setChecked(False)
        w.pdf_show_cb.setChecked(False)
        w.grid_snap_cb.setChecked(False)
        w.grid_opacity_slider.setValue(60)
        self.assertNotIn(" *", w.windowTitle())
        with patch.object(QMessageBox, "question") as prompt:
            self.assertTrue(w._confirm_discard())
        prompt.assert_not_called()
        self.assertTrue(w.save_layout(path))
        data = json.loads(path.read_text())
        self.assertEqual(data["settings"], dict(grid_visible=False, pdf_visible=False,
                                               snap=False, grid_opacity=60))
        self.add_breaker()
        self.assertIn(" *", w.windowTitle())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel) as prompt:
            self.assertFalse(w._confirm_discard())
        prompt.assert_called_once()

    def test_pdf_placement_survives_sheet_expansion_and_reopening(self):
        from PySide6.QtCore import QRectF
        from gft_opto.gui.commands import PasteComponentsCommand
        w = self.window
        pdf = Path(self.temp.name) / "background.pdf"
        with pymupdf.open() as doc:
            doc.new_page(width=100, height=100)
            doc.save(pdf)
        w.pdf_path = str(pdf)
        w.workspace_scene.setSceneRect(QRectF(-50, -70, 100, 100))
        w.workspace_view.set_background_pixmap(w._read_pdf_pixmap(pdf), fit_existing_sheet=True)
        before = w.workspace_view._background_item.sceneBoundingRect()
        item = CircuitBreakerItem()
        item.setPos(300, 300)
        w.undo_stack.push(PasteComponentsCommand(w.workspace_scene, [item], [],
                                               w.workspace_view._sync_grid_to_scene))
        self.assertGreater(w.workspace_scene.sceneRect().width(), before.width())
        path = Path(self.temp.name) / "background-layout.json"
        self.assertTrue(w.save_layout(path))
        self.assertEqual(json.loads(path.read_text())["pdf_bounds"], [-50, -70, 100, 100])
        self.assertTrue(w.open_layout(path))
        self.assertEqual(w.workspace_view._background_item.sceneBoundingRect(), before)
        self.assertEqual(next(c for c in scene_data(w.workspace_scene)["components"]
                              if c["id"] == item.instance_id)["position"], [300, 300])

    def test_bad_pdf_bounds_do_not_replace_the_current_drawing(self):
        w = self.window
        self.add_breaker()
        before = w._layout_data()
        path = Path(self.temp.name) / "bad-background.json"
        for bounds in ([0, 0, -1, 10], [0, 0, 10, 0], [0, 0], "bad"):
            data = dict(before, pdf_bounds=bounds)
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(QMessageBox, "critical") as error:
                self.assertFalse(w.open_layout(path))
            error.assert_called_once()
            self.assertEqual(w._layout_data(), before)

    def test_unsaved_cancel_save_and_new(self):
        w = self.window
        self.add_breaker()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(w._confirm_discard())
        path = Path(self.temp.name) / "save.json"
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Save), patch("gft_opto.gui.substation_gui.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            self.assertTrue(w._confirm_discard())
        w.new_layout()
        self.assertEqual(scene_data(w.workspace_scene)["components"], [])

    def test_zone_dialog_edits_highlights_and_persistence(self):
        w = self.window
        breaker = self.add_breaker()
        self.commit_current("12")
        self.assign_test_zone(breaker)
        w.breaker_fields["coil_current_basis"].setCurrentIndex(1)
        w.breaker_fields["mechanism_arrangement"].setCurrentIndex(1)
        self.approve_current_zones()
        dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
        self.assertTrue(dialog.confirmed.isChecked())
        dialog.load_rows[0].operation.setCurrentIndex(1)
        self.assertFalse(dialog.confirmed.isChecked())
        dialog.load_rows[0].operation.setCurrentIndex(0)
        dialog.confirmed.setChecked(True)
        dialog.accept()
        self.assertEqual(dialog.result(), dialog.DialogCode.Accepted)
        w.protection_zones = dialog.zones
        w._on_run_evaluation_clicked()
        self.assertEqual(w.last_result["peak_current_A"], 36)
        self.assertGreater(len(w._zone_overlays), 0)
        # Configured events and the new display-only topology catalog coexist.
        self.assertEqual(w.zone_view.count(), 2 + len(w._zone_report["zones"])
                         + len(w._zone_report["topology_regions"]))
        self.assertEqual(w.zone_view.itemData(1), w.protection_zones[0]["id"])
        # View-only highlights must not become saved electrical components.
        self.assertEqual(len(scene_data(w.workspace_scene)["components"]), 4)
        path = Path(self.temp.name) / "zones.json"
        self.assertTrue(w.save_layout(path))
        self.assertTrue(w.open_layout(str(path)))
        self.assertEqual(w.protection_zones[0]["actions"][0]["operation"], "all_poles")
        w._on_run_evaluation_clicked()
        self.assertEqual(w.last_result["peak_current_A"], 36)
        restored = next(i for i in w.workspace_scene.items() if isinstance(i, CircuitBreakerItem))
        restored.setSelected(True)
        with patch.object(w, "_ask_remove_cut_off_loads", return_value=False) as ask:
            w.prop_status.setCurrentText("Open")
        ask.assert_called_once()  # The open breaker has loads in the zone.
        self.assertFalse(w._zone_overlays)
        self.assertIsNone(w.last_result)
        dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
        self.assertFalse(dialog.confirmed.isChecked())
        dialog.reject()

    def test_detected_zones_require_confirmation(self):
        w = self.window
        breaker = self.add_breaker()
        self.commit_current("10")
        self.assign_test_zone(breaker)
        w.protection_zones = []
        w._on_run_evaluation_clicked()
        self.assertEqual(len(w.protection_zones), 1)
        self.assertFalse(w.protection_zones[0]["confirmed"])
        self.assertIn("INCOMPLETE", w.output_box.toPlainText())
        self.assertEqual(w.last_result["protection_analysis"]["supply_peaks"], {})
        self.assertGreater(len(w._zone_overlays), 0)

    def test_dialog_cancel_and_stage_assignment(self):
        w = self.window
        breaker = self.add_breaker()
        self.assign_test_zone(breaker)
        before = w._layout_data()
        dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
        dialog.add_action({"component": breaker.instance_id, "load": "close_coil_a",
                           "stage": "Reclose", "supply": "DC 2", "units": 1})
        dialog.capture()
        self.assertEqual(dialog.zones[0]["actions"][1]["stage"], "Reclose")
        dialog.reject()
        self.assertEqual(before, w._layout_data())

    def test_selected_breaker_equipment_settings_undo_save_and_evaluate(self):
        w = self.window
        breaker = self.add_breaker()
        self.commit_current("10")
        self.assign_test_zone(breaker)
        w.breaker_fields["coil_current_basis"].setCurrentIndex(1)
        w.breaker_fields["mechanism_arrangement"].setCurrentIndex(1)
        w._apply_dc_supplies(w.dc_supplies + [{"name": "Battery A", "voltage_V": 48.0}], {})
        field = w.breaker_fields["trip_coil_1_supply"]
        field.setCurrentIndex(field.findData("Battery A"))
        w._on_run_evaluation_clicked()
        self.assertFalse(w.last_result["protection_analysis"]["complete"])
        self.approve_current_zones()
        w._on_run_evaluation_clicked()
        self.assertEqual(w.last_result["protection_analysis"]["supply_peaks"]["Battery A"]["peak_current_A"], 30)
        self.assertIn("Battery A (48 V): 30 A", w.output_box.toPlainText())
        w.undo_stack.undo()
        self.assertEqual(breaker.properties["trip_coil_1_supply"], "DC 1")
        w.undo_stack.redo()
        self.assertEqual(breaker.properties["trip_coil_1_supply"], "Battery A")
        dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
        self.assertFalse(dialog.load_rows[0].supply.isEnabled())
        self.assertEqual(dialog.load_rows[0].supply.currentData(), "Battery A")
        self.assertEqual(dialog.load_rows[0].multiplier.text(), "×3")
        dialog.reject()
        path = Path(self.temp.name) / "hardware.json"
        self.assertTrue(w.save_layout(path))
        self.assertTrue(w.open_layout(str(path)))
        w._on_run_evaluation_clicked()
        self.assertEqual(w.last_result["peak_current_A"], 30)

    def test_legacy_zone_migration_and_hardware_initialization_undo_together(self):
        w = self.window
        breaker = self.add_breaker()
        self.commit_current("10")
        self.assign_test_zone(breaker)
        w.protection_zones[0]["actions"][0]["supply"] = "Legacy DC 2"
        # Opening a layout adds the names it uses to the supply list.
        w.dc_supplies.append({"name": "Legacy DC 2", "voltage_V": 125.0})
        before = w._layout_data()
        dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
        self.assertEqual(dialog.load_rows[0].supply.currentData(), "Legacy DC 2")
        dialog.confirmed.setChecked(True)
        dialog.accept()
        with patch("gft_opto.gui.substation_gui.ZoneDialog", return_value=dialog), patch.object(dialog, "exec", return_value=dialog.DialogCode.Accepted):
            w._configure_protection_zones()
        self.assertEqual(breaker.properties["trip_coil_1_supply"], "Legacy DC 2")
        self.assertEqual(w.last_result["protection_analysis"]["supply_peaks"]["Legacy DC 2"]["peak_current_A"], 10)
        w.undo_stack.undo()
        self.assertEqual(w._layout_data(), before)
        w.undo_stack.redo()
        w._on_run_evaluation_clicked()
        self.assertEqual(w.last_result["protection_analysis"]["supply_peaks"]["Legacy DC 2"]["peak_current_A"], 10)

    def test_loaded_components_populate_library_with_properties_without_duplicates(self):
        w = self.window
        sample = Path(__file__).parent / "layouts" / "two_zone_demo.json"
        self.assertTrue(w.open_layout(str(sample)))
        names = [w.equipment_list.item(i).text() for i in range(w.equipment_list.count())]
        self.assertIn("CB-HV", names)
        self.assertIn("CB-LV", names)
        self.assertIn("BUS-1", names)
        self.assertIn("T1", names)
        definition = next(meta for meta in EQUIPMENT_DEFS.values() if meta["definition"]["name"] == "CB-HV")
        item = definition["factory"]()
        self.assertEqual(item.properties["trip_coil_1_a"], 10)
        self.assertEqual(item.properties["trip_coil_2_supply"], "DC 2")
        count = w.equipment_list.count()
        path = Path(self.temp.name) / "library.json"
        self.assertTrue(w.save_layout(path))
        self.assertTrue(w.open_layout(str(path)))
        self.assertEqual(w.equipment_list.count(), count)
        self.assertEqual(len(w._layout_data()["library"]), count)

    def test_component_copy_preserves_equipment_with_new_ids_and_undo(self):
        w = self.window
        original = self.add_breaker()
        self.commit_current("12")
        original.set_rotation_deg(90)
        original.set_scale_factor(1.5)
        original.display_id = "CB-A"
        original.properties.update(coil_current_basis="per_mechanism", mechanism_arrangement="independent",
                                   pole_count=3, trip_coil_1_supply="Battery A")
        view = w.workspace_view
        self.assertTrue(view.copy_selected())
        before_count = w.undo_stack.count()
        self.assertTrue(view.paste_components())
        pasted = w.workspace_scene.selectedItems()[0]
        self.assertIsNot(pasted, original)
        self.assertNotEqual(pasted.instance_id, original.instance_id)
        self.assertNotEqual(pasted.visible_id(), original.visible_id())
        self.assertEqual(pasted.properties, original.properties)
        self.assertEqual(pasted.rotation_deg, 90)
        self.assertEqual(pasted.scale_factor, 1.5)
        self.assertNotEqual(pasted.pos(), original.pos())
        self.assertEqual(w.undo_stack.count(), before_count + 1)
        w.undo_stack.undo()
        self.assertIsNone(pasted.scene())
        w.undo_stack.redo()
        self.assertIs(pasted.scene(), w.workspace_scene)
        self.assertTrue(view.paste_components())
        ids = [i.instance_id for i in w.workspace_scene.items() if isinstance(i, OneLineSymbolItem)]
        labels = [i.visible_id() for i in w.workspace_scene.items() if isinstance(i, OneLineSymbolItem)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(labels), len(set(labels)))
        pasted.properties["trip_coil_1_a"] = 99
        self.assertEqual(original.properties["trip_coil_1_a"], 12)

    def test_copy_group_includes_internal_wires_and_bus_taps_only(self):
        w = self.window
        breaker = self.add_breaker()
        bus, external = BusItem(), CircuitBreakerItem()
        for item in (bus, external):
            w.workspace_scene.addItem(item)
        tap, _ = bus.add_tap(20, "test_tap")
        w.workspace_scene.addItem(ConnectionItem(breaker, "right", bus, tap))
        w.workspace_scene.addItem(ConnectionItem(external, "left", bus, "left"))
        bus.setSelected(True)
        self.assertTrue(w.workspace_view.copy_selected())
        self.assertTrue(w.workspace_view.paste_components())
        group = w.workspace_scene.selectedItems()
        self.assertEqual(len(group), 2)
        cloned_bus = next(i for i in group if isinstance(i, BusItem))
        self.assertIn(tap, cloned_bus.ports())
        self.assertEqual(len(cloned_bus.connections()), 1)
        wire = cloned_bus.connections()[0]
        self.assertIn(wire.from_item, group)
        self.assertIn(wire.to_item, group)
        self.assertNotIn(external, group)
        w.undo_stack.undo()
        self.assertEqual(len(bus.connections()), 2)
        w.undo_stack.redo()
        self.assertEqual(len(cloned_bus.connections()), 1)

    def test_copy_paste_shortcuts_keep_normal_text_editing(self):
        w = self.window
        original = self.add_breaker()
        w.show()
        w.workspace_view.setFocus()
        self.app.processEvents()
        QTest.keyClick(w.workspace_view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(self.app.clipboard().mimeData().hasFormat(COMPONENT_CLIPBOARD_MIME))
        QTest.keyClick(w.workspace_view, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(len([i for i in w.workspace_scene.items() if isinstance(i, CircuitBreakerItem)]), 2)
        original.setSelected(True)
        w.workspace_scene.clearSelection()
        original.setSelected(True)
        w.prop_name.setFocus()
        w.prop_name.selectAll()
        QTest.keyClick(w.prop_name, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), original.visible_id())
        mime = QMimeData()
        mime.setData(COMPONENT_CLIPBOARD_MIME, b"invalid json")
        self.app.clipboard().setMimeData(mime)
        count = len(w.workspace_scene.items())
        self.assertFalse(w.workspace_view.paste_components())
        self.assertEqual(len(w.workspace_scene.items()), count)


if __name__ == "__main__":
    unittest.main()
