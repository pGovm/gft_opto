# Checks what happens to a zone's loads when a switch or breaker status cuts
# the equipment off from that zone: the zone is flagged until the user removes
# the loads or keeps them, and changing the status offers to remove them.

"""Loads on equipment that a status change cuts off from its zone."""
import copy
import glob
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

from gft_opto.gui.zone_dialog import ZoneDialog
from gft_opto.logic.momentary_calc2 import evaluate_netlist
from gft_opto.logic.protection_study import cut_off_devices, validate_zones

APP = QApplication.instance() or QApplication([])
LAYOUTS = Path(__file__).resolve().parent / "layouts"
LINE = LAYOUTS / "1M-1L01.json"   # S MINNESOTA RD line: breaker 1090, disconnect 1089
ZONE = "S MINNESOTA RD Line Zone"
CUT_BY_1089 = "1090 is assigned to this zone but is cut off from it by open switch 1089"


def line_layout(**statuses):
    data = json.loads(LINE.read_text(encoding="utf-8"))
    for component in data["components"]:
        if component["id"] in statuses:
            component["properties"]["status"] = statuses[component["id"]]
    return data


def zone_row(report):
    return next(row for row in report["zones"] if row["name"] == ZONE)


class CutOffRule(unittest.TestCase):
    def test_nothing_is_cut_off_in_the_provided_layouts(self):
        # Includes breakers just past a boundary CT, as in the demo, where the
        # CTs are on the zone side of the breakers.
        for path in sorted(glob.glob(str(LAYOUTS / "*.json"))):
            with self.subTest(Path(path).name):
                data = json.loads(Path(path).read_text(encoding="utf-8"))
                self.assertEqual(cut_off_devices(data, data.get("zones", [])), {})
        self.assertTrue(evaluate_netlist(json.loads((LAYOUTS / "two_zone_demo.json").read_text()))["complete"])

    def test_opening_the_disconnect_flags_the_breaker_it_cuts_off(self):
        row = zone_row(evaluate_netlist(line_layout(disconnect_56="Normally Open")))
        self.assertFalse(row["complete"])
        self.assertTrue(any(CUT_BY_1089 in w for w in row["warnings"]), row["warnings"])
        row = zone_row(evaluate_netlist(line_layout(disconnect_56="Closed")))
        self.assertFalse(any("cut off" in w for w in row["warnings"]), row["warnings"])

    def test_an_open_breaker_with_loads_is_flagged(self):
        row = zone_row(evaluate_netlist(line_layout(breaker_53="Open")))
        self.assertTrue(any("1090 is assigned to this zone but is set to Open" in w for w in row["warnings"]))

    def test_loads_kept_on_purpose_are_not_flagged(self):
        data = line_layout(disconnect_56="Normally Open")
        zone = next(z for z in data["zones"] if z["name"] == ZONE)
        for action in zone["actions"]:
            action["outside_zone"] = True
        self.assertEqual(cut_off_devices(data, [zone]), {})
        zone["actions"][0]["outside_zone"] = False
        self.assertEqual(list(cut_off_devices(data, [zone])[zone["id"]]), ["breaker_53"])

    def test_outside_zone_must_be_true_or_false(self):
        zone = copy.deepcopy(next(z for z in line_layout()["zones"] if z["name"] == ZONE))
        zone["actions"][0]["outside_zone"] = "yes"
        with self.assertRaises(ValueError):
            validate_zones([zone])


class CutOffInTheApp(unittest.TestCase):
    def setUp(self):
        from gft_opto.gui.substation_gui import SubstationGuiMockup

        for name in ("warning", "critical", "information"):
            patcher = patch.object(QMessageBox, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.window = SubstationGuiMockup()
        self.assertTrue(self.window.open_layout(str(LINE)))
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.deleteLater()
        self.window._saved_snapshot = self.window._layout_data()
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()

    def zone(self):
        return next(z for z in self.window.protection_zones if z["name"] == ZONE)

    def set_status(self, label, status, answer):
        from gft_opto.gui.symbols import OneLineSymbolItem
        w = self.window
        item = next(i for i in w.workspace_scene.items()
                    if isinstance(i, OneLineSymbolItem) and i.visible_id() == label)
        w.workspace_scene.clearSelection()
        item.setSelected(True)
        with patch.object(w, "_ask_remove_cut_off_loads", return_value=answer) as ask:
            w.prop_status.setCurrentText(status)
        self.assertEqual(item.properties["status"], status)
        return ask

    def test_remove_takes_the_loads_out_and_one_undo_restores_both(self):
        before = copy.deepcopy(self.zone())
        ask = self.set_status("1089", "Normally Open", True)
        switch, status, cut_off = ask.call_args.args
        self.assertEqual((switch, status), ("1089", "Normally Open"))
        self.assertEqual(list(cut_off.values()), [(ZONE, "1090")])
        self.assertFalse(any(a["component"] == "breaker_53" for a in self.zone()["actions"]))
        self.window.undo_stack.undo()
        self.assertEqual(self.zone(), before)
        props = next(c for c in self.window._protection_netlist()["components"] if c["id"] == "disconnect_56")["properties"]
        self.assertNotEqual(props.get("status"), "Normally Open")

    def test_keep_leaves_the_loads_and_the_results_say_why(self):
        self.set_status("1089", "Normally Open", False)
        self.assertTrue(any(a["component"] == "breaker_53" for a in self.zone()["actions"]))
        self.window._on_run_evaluation_clicked()
        self.assertIn(CUT_BY_1089, self.window.output_box.toPlainText())

    def test_no_question_when_nothing_is_cut_off(self):
        ask = self.set_status("1092", "Closed", True)
        ask.assert_not_called()

    def test_saved_normally_open_status_shows_as_normally_open(self):
        from gft_opto.gui.symbols import OneLineSymbolItem
        w = self.window
        item = next(i for i in w.workspace_scene.items()
                    if isinstance(i, OneLineSymbolItem) and i.visible_id() == "1092")
        self.assertEqual(item.properties["status"], "Normally open")
        item.setSelected(True)
        self.assertEqual(w.prop_status.currentText(), "Normally Open")

    def test_configure_zones_offers_remove_and_keep(self):
        self.set_status("1089", "Normally Open", False)
        for button, check in (
                ("keep_cut_off_button",
                 lambda actions: self.assertTrue(all(a.get("outside_zone") for a in actions
                                                     if a["component"] == "breaker_53"))),
                ("remove_cut_off_button",
                 lambda actions: self.assertFalse(any(a["component"] == "breaker_53" for a in actions)))):
            with self.subTest(button):
                w = self.window
                dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
                self.dialogs.append(dialog)
                index = next(i for i, z in enumerate(dialog.zones) if z["name"] == ZONE)
                dialog.select_zone(index)
                self.assertTrue(dialog.cut_off_box.isVisibleTo(dialog))
                self.assertIn(CUT_BY_1089, dialog.cut_off_note.text())
                getattr(dialog, button).click()
                self.assertFalse(dialog.cut_off_box.isVisibleTo(dialog))
                dialog.capture()
                check(dialog.zones[index]["actions"])
                self.assertFalse(dialog.zones[index]["confirmed"])

    def test_kept_flag_does_not_follow_a_row_to_other_equipment(self):
        self.set_status("1089", "Normally Open", False)
        w = self.window
        dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
        self.dialogs.append(dialog)
        index = next(i for i, z in enumerate(dialog.zones) if z["name"] == ZONE)
        dialog.select_zone(index)
        dialog.keep_cut_off_button.click()
        row = dialog.load_rows[0]
        row.equipment.setCurrentIndex(row.equipment.findData(""))
        dialog.capture()
        self.assertNotIn("outside_zone", dialog.zones[index]["actions"][0])
        self.assertTrue(dialog.zones[index]["actions"][1]["outside_zone"])


if __name__ == "__main__":
    unittest.main()
