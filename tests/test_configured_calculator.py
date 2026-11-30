"""Public and command-line calculations must use explicit protection studies."""
import copy
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gft_opto.logic import momentary_calc2 as calc
from gft_opto.logic.protection_study import evaluate_zones, configuration_signature, topology_signature
from test_protection_study import example, confirmed


class ConfiguredCalculator(unittest.TestCase):
    def test_voltage_groups_combine_equal_voltages_and_separate_different_voltages(self):
        net = self.configured()
        net["dc_grouping"] = "voltage"
        breakers = {c["id"]: c for c in net["components"] if c["type"] == "breaker"}
        breakers["cb1"]["properties"].update(dc_supply_voltage_v=48, trip_coil_1_supply="Old A")
        breakers["cb2"]["properties"].update(dc_supply_voltage_v=125, trip_coil_1_supply="Old B")
        net["zones"][0]["topology_signature"] = topology_signature(net)
        report = calc.evaluate_netlist(net)
        self.assertTrue(report["complete"], report["zones"])
        self.assertEqual({key: row["peak_current_A"] for key, row in report["supply_peaks"].items()},
                         {"48 V DC": 15, "125 V DC": 20})
        breakers["cb2"]["properties"]["dc_supply_voltage_v"] = 48
        net["zones"][0]["topology_signature"] = topology_signature(net)
        report = calc.evaluate_netlist(net)
        self.assertTrue(report["complete"])
        self.assertEqual(set(report["supply_peaks"]), {"48 V DC"})
        self.assertEqual(report["supply_peaks"]["48 V DC"]["peak_current_A"], 30)

    def test_other_load_uses_its_voltage_in_every_stage_and_survives_json(self):
        net = self.configured()
        net["dc_grouping"] = "voltage"
        zone = net["zones"][0]
        zone["actions"].append(dict(component="other:aux", load="trip_coil_1_a",
            stage="Background load", operation="device", dc_voltage_v=24,
            custom_load={"name": "Auxiliary controls", "amps": 5}))
        zone["topology_signature"] = topology_signature(net)
        zone["configuration_signature"] = configuration_signature(zone)
        report = calc.evaluate_netlist(json.loads(json.dumps(net)))
        self.assertTrue(report["complete"], report["zones"])
        self.assertEqual(report["supply_peaks"]["24 V DC"]["peak_current_A"], 5)
        for scenario in report["zones"][0]["scenarios"]:
            self.assertEqual(scenario["supplies"]["24 V DC"], 5)

    def test_invalid_action_voltage_is_rejected(self):
        for value in (0, -1, True, "48", float("nan"), float("inf")):
            with self.subTest(value=value):
                net = self.configured()
                net["dc_grouping"] = "voltage"
                net["zones"][0]["actions"][0]["dc_voltage_v"] = value
                with self.assertRaisesRegex(ValueError, "voltage"):
                    calc.evaluate_netlist(net)

    def configured(self):
        net = example()
        zone = confirmed(net)
        zone["actions"] += [
            dict(component="cb1", load=key, stage=stage, supply="DC 1", units=1)
            for key, stage in (("close_coil_a", "Reclose"), ("motor_inrush_a", "Motor inrush"),
                               ("motor_run_a", "Motor run"))]
        zone["configuration_signature"] = configuration_signature(zone)
        net["zones"] = [zone]
        return net

    def test_public_api_matches_gui_engine_and_does_not_modify_input(self):
        net = self.configured()
        net["components"].append(dict(id="pt", type="pt", properties=dict(motor_inrush_a=100)))
        net["zones"][0]["topology_signature"] = topology_signature(net)
        original = copy.deepcopy(net)
        report = calc.evaluate_netlist(net)
        self.assertEqual(report, evaluate_zones(net, net["zones"]))
        self.assertEqual(net, original)
        self.assertTrue(report["complete"])
        self.assertEqual(report["supply_peaks"]["DC 1"]["peak_current_A"], 30)
        self.assertEqual({s["stage"]: s["peak_current_A"] for s in report["zones"][0]["scenarios"]},
                         {"Primary trip": 30, "Reclose": 12, "Motor inrush": 15, "Motor run": 3})

    def test_breaker_voltage_is_metadata_and_explicit_default_preserves_approval(self):
        net = self.configured()
        breaker = next(c for c in net["components"] if c["id"] == "cb1")
        breaker["properties"]["dc_supply_voltage_v"] = 125.0
        report = calc.evaluate_netlist(net)
        self.assertTrue(report["complete"])
        breaker["properties"]["dc_supply_voltage_v"] = 48.0
        self.assertFalse(calc.evaluate_netlist(net)["complete"])
        next(c for c in net["components"] if c["id"] == "cb2")["properties"]["dc_supply_voltage_v"] = 48.0
        net["zones"][0]["topology_signature"] = topology_signature(net)
        report = calc.evaluate_netlist(net)
        self.assertTrue(report["complete"])
        self.assertEqual(report["supply_peaks"]["DC 1"]["peak_current_A"], 30)
        self.assertEqual({r["component"]: r["voltage_V"] for r in report["breaker_dc_voltages"]},
                         {"cb1": 48.0, "cb2": 48.0})

    def test_invalid_breaker_voltage_withholds_final_peaks(self):
        for voltage in (0, -48, True, "48"):
            with self.subTest(voltage=voltage):
                net = self.configured()
                next(c for c in net["components"] if c["id"] == "cb1")["properties"]["dc_supply_voltage_v"] = voltage
                report = calc.evaluate_netlist(net)
                self.assertFalse(report["complete"])
                self.assertEqual(report["supply_peaks"], {})
                self.assertTrue(any("voltage" in warning for warning in report["warnings"]))

    def test_same_supply_with_conflicting_voltage_settings_requires_review(self):
        net = self.configured()
        next(c for c in net["components"] if c["id"] == "cb1")["properties"]["dc_supply_voltage_v"] = 48.0
        net["zones"][0]["topology_signature"] = topology_signature(net)
        report = calc.evaluate_netlist(net)
        self.assertFalse(report["complete"])
        self.assertEqual(report["supply_peaks"], {})
        self.assertTrue(any("conflicting breaker voltage" in warning for warning in report["warnings"]))
        next(c for c in net["components"] if c["id"] == "cb2")["properties"]["trip_coil_1_supply"] = "DC 2"
        net["zones"][0]["topology_signature"] = topology_signature(net)
        report = calc.evaluate_netlist(net)
        self.assertTrue(report["complete"])
        self.assertEqual(report["supply_peaks"]["DC 1"]["peak_current_A"], 15)
        self.assertEqual(report["supply_peaks"]["DC 2"]["peak_current_A"], 20)

    def test_missing_assignments_and_retired_all_load_helpers_fail_clearly(self):
        with self.assertRaisesRegex(ValueError, "zone assignments"):
            calc.evaluate_netlist(example())
        for helper in (calc.loads_from_component, calc.scenario_from_netlist,
                       calc.calculator_from_netlist, calc.calculator_from_netlist_file):
            with self.subTest(helper=helper.__name__), self.assertRaisesRegex(ValueError, "Automatic all-load"):
                helper({})

    def test_empty_configured_study_does_not_invent_actions(self):
        report = calc.evaluate_netlist(example(), zones=[])
        self.assertFalse(report["complete"])
        self.assertEqual(report["supply_peaks"], {})
        self.assertEqual(report["zones"], [])

    def test_saved_layout_and_exported_connections_use_same_study(self):
        net = self.configured()
        expected = calc.evaluate_netlist(net)
        layout = copy.deepcopy(net)
        for component in layout["components"]:
            component["symbol"] = component.pop("type")
        layout["connections"] = [[c["from_id"], c["from_port"], c["to_id"], c["to_port"]]
                                 for c in net["connections"]]
        self.assertEqual(calc.evaluate_netlist(layout), expected)
        exported = copy.deepcopy(net)
        exported["connections"] = [dict(**{"from": dict(component=c["from_id"], port=c["from_port"]),
                                           "to": dict(component=c["to_id"], port=c["to_port"])})
                                   for c in net["connections"]]
        self.assertEqual(calc.evaluate_netlist(exported), expected)

    def test_command_line_exports_stages_and_withholds_draft_supply_peaks(self):
        net = self.configured()
        net["zones"][0]["confirmed"] = False
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "study.json"
            path.write_text(json.dumps(net), encoding="utf-8")
            run = subprocess.run([sys.executable, "-m", "gft_opto.logic.momentary_calc2", str(path)],
                                 cwd=folder, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("INCOMPLETE", run.stdout)
            report = json.loads((Path(folder) / "study_results.json").read_text())
            self.assertFalse(report["complete"])
            self.assertEqual(report["supply_peaks"], {})
            with (Path(folder) / "study_results.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual({r["stage"] for r in rows}, {"Primary trip", "Reclose", "Motor inrush", "Motor run"})
            self.assertTrue(all(r["study_complete"] == "False" for r in rows))
