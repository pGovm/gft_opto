# Checks the Results CSV and Netlist JSON exports, the "Generated ... by ..."
# line on every report, and the About box with the version.

"""Results CSV, Netlist JSON export, report origin lines and About."""
import csv
import json
import os
import re
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
from PySide6.QtWidgets import QApplication, QMessageBox

import gft_opto
from gft_opto.logic.momentary_calc2 import RESULTS_CSV_COLUMNS
from gft_opto.logic.netlist_manager import load_netlist_json

APP = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "tests" / "layouts" / "two_zone_demo.json"
SAVE_DIALOG = "gft_opto.gui.pdf_export.QFileDialog.getSaveFileName"
ORIGIN = re.compile(r"Generated \d{4}-\d{2}-\d{2} \d{2}:\d{2} by GFT_Analysis_Tool (\S+) from (.+)")


class WindowTest(unittest.TestCase):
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

    def open_demo(self, evaluate=True):
        self.assertTrue(self.window.open_layout(str(DEMO)))
        if evaluate:
            self.window._on_run_evaluation_clicked()

    def save_as(self, name, action):
        path = self.folder / name
        with patch(SAVE_DIALOG, return_value=(str(path), "")):
            action()
        return path


class VersionTests(unittest.TestCase):
    def test_version_matches_pyproject(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(gft_opto.__version__, project["project"]["version"])


class ResultsCsvTests(WindowTest):
    def test_rows_match_the_evaluation(self):
        self.open_demo()
        path = self.save_as("results", self.window._on_save_results_csv)
        path = path.with_suffix(".csv")  # the extension is added when missing
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "Excel needs the byte-order mark")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(tuple(rows[0]), RESULTS_CSV_COLUMNS)
        report = self.window.last_result["protection_analysis"]
        expected = [[zone["name"], scenario["stage"], supply, "125.0", str(amps),
                     str(zone["complete"]), str(report["complete"])]
                    for zone in report["zones"] for scenario in zone["scenarios"]
                    for supply, amps in scenario["supplies"].items()]
        self.assertEqual(rows[1:], expected)
        self.assertGreater(len(expected), 3)
        self.assertIn("Results CSV saved", self.window.footer_status_label.text())

    def test_available_only_with_current_results(self):
        w = self.window
        self.assertFalse(w.save_results_csv_action.isEnabled())
        self.open_demo()
        self.assertTrue(w.save_results_csv_action.isEnabled())
        breaker = next(i for i in w.workspace_scene.items() if getattr(i, "equip_type", "") == "breaker")
        w.workspace_scene.clearSelection()
        breaker.setSelected(True)
        w.prop_trip_coil_1.setText("33")
        w.prop_trip_coil_1.editingFinished.emit()
        self.assertFalse(w.save_results_csv_action.isEnabled())
        with patch(SAVE_DIALOG) as dialog:
            w._on_save_results_csv()
        dialog.assert_not_called()
        self.assertIn("Run an evaluation first", self.information.call_args.args[2])

    def test_in_the_export_menu(self):
        menu = self.window.save_results_btn.menu()
        self.assertIn(self.window.save_results_csv_action, menu.actions())

    def test_write_failure_is_reported(self):
        self.open_demo()
        with patch("gft_opto.gui.pdf_export.write_results_csv", side_effect=OSError("disk full")):
            self.save_as("results.csv", self.window._on_save_results_csv)
        self.assertIn("disk full", self.critical.call_args.args[2])


class NetlistJsonTests(WindowTest):
    def test_export_needs_no_evaluation_and_matches_the_drawing(self):
        self.open_demo(evaluate=False)
        w = self.window
        self.assertTrue(w.export_netlist_action.isEnabled())
        path = self.save_as("netlist", w._on_save_netlist_json).with_suffix(".json")
        saved = load_netlist_json(path)
        self.assertEqual(saved, json.loads(json.dumps(w._build_current_netlist())))
        self.assertIn("Netlist JSON saved", w.footer_status_label.text())

    def test_exported_netlist_imports_back_to_the_same_drawing(self):
        self.open_demo(evaluate=False)
        w = self.window
        before = {(i.instance_id, i.equip_type) for i in w.workspace_scene.items() if hasattr(i, "instance_id")}
        wires_before = len(w._build_current_netlist()["connections"])
        path = self.save_as("netlist.json", w._on_save_netlist_json)
        with patch.object(w, "_confirm_discard", return_value=True), \
                patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.assertTrue(w.import_netlist_json(str(path)))
        after = {(i.instance_id, i.equip_type) for i in w.workspace_scene.items() if hasattr(i, "instance_id")}
        self.assertEqual(after, before)
        self.assertEqual(len(w._build_current_netlist()["connections"]), wires_before)

    def test_on_the_file_tab_next_to_import(self):
        self.assertIs(self.window.export_netlist_btn.defaultAction(), self.window.export_netlist_action)

    def test_write_failure_is_reported(self):
        with patch("gft_opto.gui.pdf_export.export_netlist_json", side_effect=OSError("read-only")):
            self.save_as("netlist.json", self.window._on_save_netlist_json)
        self.assertIn("read-only", self.critical.call_args.args[2])


class ReportOriginTests(WindowTest):
    def pdf_text(self, path):
        with pymupdf.open(path) as document:
            return " ".join(" ".join(page.get_text().split()) for page in document)

    def test_origin_names_version_and_layout(self):
        self.open_demo()
        match = ORIGIN.fullmatch(self.window._report_origin())
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), gft_opto.__version__)
        self.assertEqual(match.group(2), "two_zone_demo.json")

    def test_origin_notes_unsaved_changes_and_unsaved_layouts(self):
        self.assertTrue(self.window._report_origin().endswith("from an unsaved layout"))
        self.open_demo(evaluate=False)
        self.window.project_box.setText("Renamed")
        self.window.project_box.editingFinished.emit()
        self.assertTrue(self.window._report_origin().endswith("two_zone_demo.json (with unsaved changes)"))

    def test_calculation_and_netlist_pdfs_carry_the_origin(self):
        self.open_demo()
        calc = self.save_as("calc.pdf", self.window._on_save_results_clicked)
        netlist = self.save_as("netlist.pdf", self.window._on_save_netlist_pdf)
        for path in (calc, netlist):
            with self.subTest(pdf=path.name):
                match = ORIGIN.search(self.pdf_text(path))
                self.assertIsNotNone(match, self.pdf_text(path)[:300])
                self.assertEqual(match.group(1), gft_opto.__version__)
                self.assertTrue(match.group(2).startswith("two_zone_demo.json"))

    def test_annotated_pdf_has_a_footer_below_the_drawing_and_no_fonts(self):
        self.open_demo()
        path = self.save_as("annotated.pdf", self.window._on_save_annotated_one_line_pdf)
        with pymupdf.open(path) as document:
            page = document[0]
            self.assertFalse(page.get_fonts())
            height = page.rect.height
            drawings = [d["rect"] for d in page.get_drawings()]
        footer = [r for r in drawings if r.y0 > height - 45 and r.y1 < height - 10]
        above = [r for r in drawings if r not in footer]
        self.assertGreater(len(footer), 0, "no footer text near the bottom of the page")
        self.assertLess(max(r.y1 for r in above), min(r.y0 for r in footer),
                        "the drawing overlaps the footer")


class AboutTests(WindowTest):
    def test_about_shows_name_version_and_purpose(self):
        with patch.object(QMessageBox, "about") as about:
            self.window.about_action.trigger()
        title, text = about.call_args.args[1:3]
        self.assertEqual(title, "About GFT_Analysis_Tool")
        self.assertIn(f"Version {gft_opto.__version__}", text)
        self.assertIn("momentary DC load", text)
        self.assertIs(self.window.about_btn.defaultAction(), self.window.about_action)


if __name__ == "__main__":
    unittest.main()
