# Checks the station's DC supply list: each named supply (battery) is totalled
# separately whatever its voltage, and the list is edited, saved and converted
# correctly.

"""Named DC supplies with voltages."""
import copy
import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QMessageBox

from gft_opto.gui import messages
from gft_opto.gui.dc_supplies_dialog import DcSuppliesDialog
from gft_opto.gui.pdf_export import PdfExportMixin
from gft_opto.logic.dc_supplies import (
    default_supply_name, supplies_for, supply_list_text, supply_users, validate_supplies,
)
from gft_opto.logic.momentary_calc2 import evaluate_netlist
from gft_opto.logic.protection_study import configuration_signature, topology_signature

APP = QApplication.instance() or QApplication([])
DEMO = Path(__file__).resolve().parent / "layouts" / "two_zone_demo.json"
SAVE_DIALOG = "gft_opto.gui.pdf_export.QFileDialog.getSaveFileName"


def demo():
    return json.loads(DEMO.read_text(encoding="utf-8"))


def breakers(data):
    return [c for c in data["components"] if c.get("symbol", c.get("type")) == "breaker"]


def peaks(report):
    return {name: peak["peak_current_A"] for name, peak in report["supply_peaks"].items()}


class SupplyListLogic(unittest.TestCase):
    def test_two_batteries_at_the_same_voltage_keep_separate_totals(self):
        data = demo()
        data["dc_supplies"] = [{"name": "DC 1", "voltage_V": 125}, {"name": "DC 2", "voltage_V": 125}]
        report = evaluate_netlist(data)
        self.assertTrue(report["complete"])
        self.assertEqual(peaks(report), {"DC 1": 25, "DC 2": 20})
        self.assertEqual(report["dc_supplies"], [{"name": "DC 1", "voltage_V": 125.0},
                                                 {"name": "DC 2", "voltage_V": 125.0}])

    def test_voltage_is_recorded_but_changes_no_total_and_needs_no_review(self):
        data = demo()
        data["dc_supplies"] = [{"name": "DC 1", "voltage_V": 125}, {"name": "DC 2", "voltage_V": 48}]
        report = evaluate_netlist(data)
        self.assertTrue(report["complete"])
        self.assertEqual(peaks(report), {"DC 1": 25, "DC 2": 20})
        self.assertEqual(report["dc_supplies"][1]["voltage_V"], 48.0)
        self.assertIn("DC 2 (48 V)", supply_list_text(report))

    def test_older_files_get_dc1_dc2_and_every_name_they_use(self):
        data = demo()
        self.assertEqual([s["name"] for s in supplies_for(data, data["zones"])], ["DC 1", "DC 2"])
        breakers(data)[0]["properties"]["motor_supply"] = "Battery X"
        data["voltage_V"] = 48
        supplies = supplies_for(data, data["zones"])
        self.assertEqual([s["name"] for s in supplies], ["Battery X", "DC 1", "DC 2"])
        self.assertEqual({s["voltage_V"] for s in supplies}, {48.0})

    def test_a_name_missing_from_the_list_is_flagged_and_not_totalled(self):
        data = demo()
        data["dc_supplies"] = [{"name": "DC 1", "voltage_V": 125}]
        report = evaluate_netlist(data)
        self.assertFalse(report["complete"])
        self.assertEqual(report["supply_peaks"], {})
        warnings = [w for zone in report["zones"] for w in zone["warnings"]]
        self.assertTrue(any(messages.DC_SUPPLIES_UNDEFINED.format("DC 2") in w for w in warnings), warnings)
        totals = [s["supplies"] for zone in report["zones"] for s in zone["scenarios"]]
        self.assertTrue(all("DC 2" not in stage for stage in totals))

    def test_coils_with_no_supply_use_dc1_or_else_the_first_supply(self):
        data = demo()
        for component in breakers(data):
            for key in ("trip_coil_1_supply", "trip_coil_2_supply", "close_coil_supply", "motor_supply"):
                component["properties"].pop(key)
        for supplies, expected in (([{"name": "DC 1", "voltage_V": 125}, {"name": "DC 2", "voltage_V": 125}], "DC 1"),
                                   ([{"name": "Battery A", "voltage_V": 125}, {"name": "Battery B", "voltage_V": 125}], "Battery A")):
            with self.subTest(expected=expected):
                data["dc_supplies"] = supplies
                report = evaluate_netlist(data)
                used = {name for zone in report["zones"] for s in zone["scenarios"] for name in s["supplies"]}
                self.assertEqual(used, {expected})

    def test_default_supply_name(self):
        for supplies, expected in ((None, "DC 1"), ([], "DC 1"), ("broken", "DC 1"),
                                   ([{"name": "Battery A"}, {"name": "DC 1"}], "DC 1"),
                                   ([{"name": " Battery A "}, {"name": "Battery B"}], "Battery A"),
                                   ([{"name": ""}, {"name": "Battery B"}], "Battery B")):
            with self.subTest(supplies=supplies):
                netlist = {} if supplies is None else {"dc_supplies": supplies}
                self.assertEqual(default_supply_name(netlist), expected)

    def test_bad_lists_are_rejected_with_a_reason(self):
        good = {"name": "DC 1", "voltage_V": 125}
        cases = {
            "not a list": ({"name": "DC 1"}, messages.DC_SUPPLIES_INVALID_LIST),
            "empty": ([], messages.DC_SUPPLIES_NONE),
            "blank name": ([{"name": "  ", "voltage_V": 125}], messages.DC_SUPPLIES_NAME_REQUIRED),
            "same name, other case and spacing": ([good, {"name": "dc  1", "voltage_V": 48}], "More than one"),
        }
        for voltage in (0, -1, True, "125", math.nan, math.inf, 1001):
            cases[f"voltage {voltage!r}"] = ([{"name": "DC 1", "voltage_V": voltage}], "voltage must be")
        for label, (supplies, reason) in cases.items():
            with self.subTest(label), self.assertRaises(ValueError) as caught:
                validate_supplies(supplies)
            self.assertIn(reason, str(caught.exception))
        self.assertEqual(validate_supplies([{"name": " Battery A ", "voltage_V": 48}]),
                         [{"name": "Battery A", "voltage_V": 48.0}])

    def test_report_rows_show_each_supply_its_voltage_and_peak(self):
        data = demo()
        data["dc_supplies"] = [{"name": "DC 1", "voltage_V": 125}, {"name": "DC 2", "voltage_V": 48},
                               {"name": "Spare", "voltage_V": 24}]
        report = evaluate_netlist(data)
        html = PdfExportMixin._supply_rows_html(report)
        self.assertIn("<td>DC 2</td><td>48 V</td><td>20 A</td>", html)
        self.assertIn("<td>Spare</td><td>24 V</td><td>No loads assigned</td>", html)
        report["complete"], report["supply_peaks"] = False, {}
        self.assertIn("Unavailable until", PdfExportMixin._supply_rows_html(report))


class SupplyListWindow(unittest.TestCase):
    def setUp(self):
        from gft_opto.gui.substation_gui import SubstationGuiMockup

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        for name in ("warning", "critical", "information"):
            patcher = patch.object(QMessageBox, name)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.window = SubstationGuiMockup()

    def tearDown(self):
        self.window._saved_snapshot = self.window._layout_data()
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()

    def open(self, data=None):
        path = DEMO
        if data is not None:
            path = self.folder / "layout.json"
            path.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(self.window.open_layout(str(path)))

    def symbol(self, label):
        from gft_opto.gui.symbols import OneLineSymbolItem
        return next(item for item in self.window.workspace_scene.items()
                    if isinstance(item, OneLineSymbolItem) and item.visible_id() == label)

    def approve(self):
        w = self.window
        for zone in w.protection_zones:
            zone["confirmed"] = True
            zone["topology_signature"] = topology_signature(w._protection_netlist())
            zone["configuration_signature"] = configuration_signature(zone)

    def report(self):
        self.window._on_run_evaluation_clicked()
        return self.window.last_result["protection_analysis"]

    def test_new_layout_starts_with_dc1_and_dc2_at_125_v(self):
        self.window.new_layout()
        self.assertEqual(self.window.dc_supplies, [{"name": "DC 1", "voltage_V": 125.0},
                                                   {"name": "DC 2", "voltage_V": 125.0}])
        self.assertEqual(self.window._layout_data()["dc_supplies"], self.window.dc_supplies)

    def test_breaker_panel_offers_the_supplies_and_has_no_voltage_field(self):
        self.open()
        w = self.window
        self.assertNotIn("dc_supply_voltage_v", w.breaker_fields)
        self.symbol("CB-LV").setSelected(True)
        field = w.breaker_fields["trip_coil_2_supply"]
        self.assertIsInstance(field, QComboBox)
        self.assertEqual([field.itemText(i) for i in range(field.count())], ["DC 1 (125 V)", "DC 2 (125 V)"])
        self.assertEqual(field.currentData(), "DC 2")
        field.setCurrentIndex(field.findData("DC 1"))
        self.assertEqual(self.symbol("CB-LV").properties["trip_coil_2_supply"], "DC 1")
        w.undo_stack.undo()
        self.assertEqual(self.symbol("CB-LV").properties["trip_coil_2_supply"], "DC 2")

    def test_older_layout_gets_the_names_it_uses_without_showing_a_change(self):
        data = demo()
        breakers(data)[0]["properties"]["motor_supply"] = "Battery X"
        self.open(data)
        self.assertEqual([s["name"] for s in self.window.dc_supplies], ["Battery X", "DC 1", "DC 2"])
        self.assertNotIn("*", self.window.windowTitle())

    def test_the_demo_still_totals_each_battery_separately(self):
        self.open()
        report = self.report()
        self.assertTrue(report["complete"])
        self.assertEqual(peaks(report), {"DC 1": 25, "DC 2": 20})
        text = self.window.output_box.toPlainText()
        self.assertIn("DC 1 (125 V): 25 A", text)
        self.assertIn("DC 2 (125 V): 20 A", text)

    def test_list_is_saved_and_a_voltage_change_needs_no_review(self):
        self.open()
        w = self.window
        self.report()
        supplies = [{"name": "DC 1", "voltage_V": 125.0}, {"name": "DC 2", "voltage_V": 48.0},
                    {"name": "Charger bus", "voltage_V": 24.0}]
        w._apply_dc_supplies(supplies, {})
        self.assertIsNone(w.last_result, "results shown with the old voltages are out of date")
        self.assertIn("*", w.windowTitle())
        path = self.folder / "saved.json"
        self.assertTrue(w.save_layout(path))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["dc_supplies"], supplies)
        self.assertTrue(w.open_layout(str(path)))
        self.assertEqual(w.dc_supplies, supplies)
        report = self.report()
        self.assertTrue(report["complete"])
        self.assertEqual(peaks(report), {"DC 1": 25, "DC 2": 20})
        self.assertIn("DC 2 (48 V): 20 A", w.output_box.toPlainText())

    def test_rename_follows_coils_and_load_rows_and_undoes_in_one_step(self):
        self.open()
        w = self.window
        w.protection_zones[0]["actions"].append(
            {"component": "other:panel", "load": "trip_coil_1_a", "stage": "Background load",
             "operation": "device", "supply": "DC 2", "custom_load": {"name": "Panel", "amps": 1}})
        zones, supplies = copy.deepcopy(w.protection_zones), copy.deepcopy(w.dc_supplies)
        w._apply_dc_supplies([{"name": "DC 1", "voltage_V": 125.0}, {"name": "Battery B", "voltage_V": 125.0}],
                             {"DC 2": "Battery B"})
        for label in ("CB-HV", "CB-LV", "CB-F1", "CB-F2"):
            self.assertEqual(self.symbol(label).properties["trip_coil_2_supply"], "Battery B")
            self.assertEqual(self.symbol(label).properties["trip_coil_1_supply"], "DC 1")
        self.assertEqual(w.protection_zones[0]["actions"][-1]["supply"], "Battery B")
        w.undo_stack.undo()
        self.assertEqual(w.protection_zones, zones)
        self.assertEqual(w.dc_supplies, supplies)
        self.assertEqual(self.symbol("CB-LV").properties["trip_coil_2_supply"], "DC 2")
        w.undo_stack.redo()
        w.protection_zones[0]["actions"].pop()
        # A renamed supply changes the approved assignments, so zones are reviewed again.
        self.assertFalse(self.report()["complete"])
        self.approve()
        self.assertEqual(peaks(self.report()), {"DC 1": 25, "Battery B": 20})

    def test_after_dc1_is_renamed_new_breakers_use_the_renamed_supply(self):
        from gft_opto.gui.commands import AddEquipmentCommand
        from gft_opto.gui.symbols import CircuitBreakerItem

        w = self.window
        first = CircuitBreakerItem()
        w.undo_stack.push(AddEquipmentCommand(w.workspace_scene, first))
        w._apply_dc_supplies([{"name": "Battery A", "voltage_V": 125.0}, {"name": "DC 2", "voltage_V": 125.0}],
                             {"DC 1": "Battery A"})
        self.assertEqual(first.properties["trip_coil_1_supply"], "Battery A")
        second = CircuitBreakerItem()
        w.undo_stack.push(AddEquipmentCommand(w.workspace_scene, second))
        second.setSelected(True)
        self.assertEqual(w.breaker_fields["trip_coil_1_supply"].currentData(), "Battery A")

    def test_dialog_keeps_supplies_in_use_and_the_last_supply(self):
        self.open()
        w = self.window
        dialog = DcSuppliesDialog(w.dc_supplies, supply_users(w._protection_netlist(), w.protection_zones))
        dialog.table.selectRow(1)
        dialog.remove_supply()
        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertIn("DC 2 is still used by CB-F1 (Trip Coil 2), CB-F2 (Trip Coil 2)", dialog.error.text())
        dialog.add_supply()
        self.assertEqual(dialog.table.item(2, 0).text(), "DC 3")
        dialog.table.selectRow(2)
        dialog.remove_supply()
        self.assertEqual(dialog.table.rowCount(), 2)
        single = DcSuppliesDialog([{"name": "DC 1", "voltage_V": 125.0}], {})
        single.table.selectRow(0)
        single.remove_supply()
        self.assertEqual(single.table.rowCount(), 1)
        self.assertEqual(single.error.text(), messages.DC_SUPPLIES_LAST)

    def test_dialog_explains_bad_entries_and_reports_renames(self):
        dialog = DcSuppliesDialog([{"name": "DC 1", "voltage_V": 125.0}, {"name": "DC 2", "voltage_V": 125.0}], {})
        dialog.table.item(1, 0).setText("dc 1 ")
        dialog.accept_changes()
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertIn("More than one DC supply is named dc 1", dialog.error.text())
        dialog.table.item(1, 0).setText("Battery B")
        dialog.table.item(1, 1).setText("lots")
        dialog.accept_changes()
        self.assertIn("Battery B: the voltage must be", dialog.error.text())
        dialog.table.item(1, 1).setText("48 V")
        dialog.accept_changes()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.supplies, [{"name": "DC 1", "voltage_V": 125.0},
                                           {"name": "Battery B", "voltage_V": 48.0}])
        self.assertEqual(dialog.renames, {"DC 2": "Battery B"})

    def test_files_from_the_voltage_grouping_version_are_converted(self):
        data = demo()
        data["dc_grouping"] = "voltage"
        for component in breakers(data):
            component["properties"]["dc_supply_voltage_v"] = 48
        for zone in data["zones"]:
            for action in zone["actions"]:
                action["dc_voltage_v"] = 24
        self.open(data)
        w = self.window
        saved = w._layout_data()
        self.assertNotIn("dc_grouping", saved)
        self.assertFalse(any("dc_supply_voltage_v" in c["properties"] for c in saved["components"]))
        self.assertFalse(any("dc_voltage_v" in a for z in saved["zones"] for a in z["actions"]))
        self.assertEqual(peaks(self.report()), {"DC 1": 25, "DC 2": 20})

    def test_netlist_json_keeps_the_list_through_export_and_import(self):
        self.open()
        w = self.window
        supplies = [{"name": "DC 1", "voltage_V": 125.0}, {"name": "DC 2", "voltage_V": 48.0}]
        w._apply_dc_supplies(supplies, {})
        path = self.folder / "netlist.json"
        with patch(SAVE_DIALOG, return_value=(str(path), "")):
            w._on_save_netlist_json()
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["dc_supplies"], supplies)
        w._saved_snapshot = w._layout_data()
        w.new_layout()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(w.import_netlist_json(str(path)))
        self.assertEqual(w.dc_supplies, supplies)


if __name__ == "__main__":
    unittest.main()
