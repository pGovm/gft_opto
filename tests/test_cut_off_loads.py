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

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from gft_opto.gui.zone_dialog import ZoneDialog
from gft_opto.logic.momentary_calc2 import evaluate_netlist
from gft_opto.logic.protection_study import (
    cut_off_devices, restore_loads, set_aside_loads, validate_zones,
)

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
        for status in ("Open", "Maintenance"):
            with self.subTest(status):
                row = zone_row(evaluate_netlist(line_layout(breaker_53=status)))
                self.assertTrue(any(f"1090 is assigned to this zone but is set to {status}" in w
                                    for w in row["warnings"]), row["warnings"])

    def test_loads_kept_on_purpose_are_not_flagged(self):
        data = line_layout(disconnect_56="Normally Open")
        zone = next(z for z in data["zones"] if z["name"] == ZONE)
        for action in zone["actions"]:
            action["outside_zone"] = True
        self.assertEqual(cut_off_devices(data, [zone]), {})
        zone["actions"][0]["outside_zone"] = False
        self.assertEqual(list(cut_off_devices(data, [zone])[zone["id"]]), ["breaker_53"])

    def test_set_aside_loads_come_back_in_place_and_only_once(self):
        data = line_layout(disconnect_56="Normally Open")
        zone = next(z for z in data["zones"] if z["name"] == ZONE)
        aside = set_aside_loads(zone, {"breaker_53"})
        self.assertEqual(aside["actions"], [])
        self.assertEqual(len(aside["cut_off_actions"]), 5)
        validate_zones([aside])
        self.assertEqual(restore_loads(data, aside), (aside, []))  # Still cut off.
        closed = line_layout()
        self.assertEqual(restore_loads(closed, aside), (zone, ["breaker_53"]))
        aside["actions"] = [copy.deepcopy(zone["actions"][0])]  # Added again by hand.
        restored, _devices = restore_loads(closed, aside)
        self.assertEqual(restored["actions"], zone["actions"])

    def test_set_aside_loads_must_be_well_formed(self):
        zone = copy.deepcopy(next(z for z in line_layout()["zones"] if z["name"] == ZONE))
        for bad in ("x", [{"index": -1, "action": zone["actions"][0]}], [{"index": 0}],
                    [{"index": True, "action": zone["actions"][0]}],
                    [{"index": 0, "action": dict(zone["actions"][0], load="nonsense")}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_zones([dict(zone, cut_off_actions=bad)])

    def test_outside_zone_must_be_true_or_false(self):
        zone = copy.deepcopy(next(z for z in line_layout()["zones"] if z["name"] == ZONE))
        zone["actions"][0]["outside_zone"] = "yes"
        with self.assertRaises(ValueError):
            validate_zones([zone])


class ManualSwitchScenarios(unittest.TestCase):
    """A manual scenario for a motor-operated switch runs its motor whether the
    switch is open or closed, so the switch's own status must not break it."""

    def scenarios(self):
        for name in ("1U-1L01_1.json", "1P-1L01-Model.json", "1U-1L01-Model_1.json"):
            data = json.loads((LAYOUTS / name).read_text(encoding="utf-8"))
            for zone in data["zones"]:
                if zone["kind"] == "Manual" and zone["name"].endswith("independent operation"):
                    yield name, data, zone

    def test_scenario_is_the_same_with_its_switch_open(self):
        found = 0
        for name, data, zone in self.scenarios():
            closed = next(r for r in evaluate_netlist(data)["zones"] if r["id"] == zone["id"])
            for status in ("Open", "Maintenance"):
                with self.subTest(layout=name, zone=zone["name"], status=status):
                    changed = copy.deepcopy(data)
                    next(c for c in changed["components"] if c["id"] == zone["seed"])["properties"]["status"] = status
                    row = next(r for r in evaluate_netlist(changed)["zones"] if r["id"] == zone["id"])
                    self.assertEqual(row["warnings"], closed["warnings"])
                    self.assertEqual(row["members"], closed["members"])
                    self.assertEqual(cut_off_devices(changed, [zone]), {})
            found += 1
        self.assertEqual(found, 7)

    def test_other_open_equipment_in_a_manual_scenario_is_still_flagged(self):
        data = json.loads((LAYOUTS / "1U-1L01_1.json").read_text(encoding="utf-8"))
        own = next(z for z in data["zones"] if z["name"] == "1073 independent operation")
        other = next(z for z in data["zones"] if z["name"] == "1077 independent operation")
        own["actions"] += copy.deepcopy(other["actions"])
        next(c for c in data["components"] if c["id"] == other["seed"])["properties"]["status"] = "Open"
        self.assertIn(other["seed"], cut_off_devices(data, [own])[own["id"]])


class DemoRoundTrip(unittest.TestCase):
    """Opening and closing a breaker returns the demo to its verified results."""

    def test_open_remove_close_returns_to_complete(self):
        from gft_opto.gui.substation_gui import SubstationGuiMockup
        from gft_opto.gui.symbols import OneLineSymbolItem

        with patch.object(QMessageBox, "warning"), patch.object(QMessageBox, "information"):
            w = SubstationGuiMockup()
            try:
                self.assertTrue(w.open_layout(str(LAYOUTS / "two_zone_demo.json")))
                breaker = next(i for i in w.workspace_scene.items()
                               if isinstance(i, OneLineSymbolItem) and i.visible_id() == "CB-F1")
                breaker.setSelected(True)
                with patch.object(w, "_ask_remove_cut_off_loads", return_value=True):
                    w.prop_status.setCurrentText("Open")
                w._on_run_evaluation_clicked()
                self.assertFalse(w.last_result["protection_analysis"]["complete"])
                w.prop_status.setCurrentText("Closed")
                w._on_run_evaluation_clicked()
                report = w.last_result["protection_analysis"]
                self.assertTrue(report["complete"])
                self.assertEqual({k: v["peak_current_A"] for k, v in report["supply_peaks"].items()},
                                 {"DC 1": 25, "DC 2": 20})
            finally:
                w._saved_snapshot = w._layout_data()
                w.close()
                w.deleteLater()
                APP.processEvents()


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

    def test_closing_the_switch_again_brings_the_loads_back(self):
        before = copy.deepcopy(self.zone())
        self.set_status("1089", "Normally Open", True)
        ask = self.set_status("1089", "Closed", True)
        ask.assert_not_called()
        self.assertEqual(self.zone(), before)
        self.assertEqual(self.window.footer_status_label.text(), f"Loads are back for 1090 in {ZONE}.")
        self.window.undo_stack.undo()
        self.assertFalse(any(a["component"] == "breaker_53" for a in self.zone()["actions"]))

    def test_set_aside_loads_survive_save_and_reopen(self):
        import tempfile
        self.set_status("1089", "Normally Open", True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "line.json"
            self.assertTrue(self.window.save_layout(path))
            self.assertTrue(self.window.open_layout(str(path)))
        self.assertEqual(len(self.zone()["cut_off_actions"]), 5)
        self.set_status("1089", "Closed", True)
        self.assertEqual(sum(a["component"] == "breaker_53" for a in self.zone()["actions"]), 5)

    def test_loads_removed_in_configure_zones_also_come_back(self):
        w = self.window
        self.set_status("1089", "Normally Open", False)
        dialog = ZoneDialog(w._protection_netlist(), w.protection_zones, w)
        self.dialogs.append(dialog)
        dialog.select_zone(next(i for i, z in enumerate(dialog.zones) if z["name"] == ZONE))
        dialog.remove_cut_off_button.click()
        with patch("gft_opto.gui.substation_gui.ZoneDialog", return_value=dialog), \
                patch.object(dialog, "exec", return_value=QDialog.DialogCode.Accepted):
            w._configure_protection_zones()
        self.assertFalse(any(a["component"] == "breaker_53" for a in self.zone()["actions"]))
        self.set_status("1089", "Closed", True)
        self.assertEqual(sum(a["component"] == "breaker_53" for a in self.zone()["actions"]), 5)

    def test_maintenance_counts_as_open_and_closed_brings_the_loads_back(self):
        before = copy.deepcopy(self.window.protection_zones)
        ask = self.set_status("1090", "Maintenance", True)
        cut_off = sorted(ask.call_args.args[2].values())
        # 1090 also has loads in a bus zone; out for maintenance, it leaves both.
        self.assertIn((ZONE, "1090"), cut_off)
        self.assertEqual(len(cut_off), 2)
        self.assertFalse(any(a["component"] == "breaker_53"
                             for zone in self.window.protection_zones for a in zone["actions"]))
        self.set_status("1090", "Closed", True)
        self.assertEqual(self.window.protection_zones, before)

    def test_only_switching_devices_show_a_status(self):
        from gft_opto.gui.commands import AddEquipmentCommand
        from gft_opto.gui.symbols import BUILTIN_SYMBOLS
        w = self.window
        w.show()
        for key in ("breaker", "disconnect", "mos", "ct", "line_trap", "pt", "surge_arrester",
                    "xfmr_2w", "xfmr_3w", "ground", "incoming_line"):
            with self.subTest(key):
                item = BUILTIN_SYMBOLS[key]["factory"]()
                w.undo_stack.push(AddEquipmentCommand(w.workspace_scene, item))
                w.workspace_scene.clearSelection()
                item.setSelected(True)
                APP.processEvents()
                self.assertEqual(w.prop_status.isVisibleTo(w), key in ("breaker", "disconnect", "mos"))

    def test_opening_a_switch_in_its_own_manual_scenario_asks_nothing(self):
        w = self.window
        self.assertTrue(w.open_layout(str(LAYOUTS / "1U-1L01_1.json")))
        ask = self.set_status("1073", "Open", True)
        ask.assert_not_called()
        zone = next(z for z in w.protection_zones if z["name"] == "1073 independent operation")
        self.assertEqual(len(zone["actions"]), 2)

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
