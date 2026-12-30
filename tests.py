"""Test scenarios for the ARES-01 mission pipeline.

Run with either:
    python tests.py
    python -m unittest -v tests
"""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

import main
import normalization
import report
from resources import Resource
from strategy import EnergyPlan, Strategy, read_strategies, select_strategies

HEADER = list(normalization.EXPECTED_COLUMNS)


def write_rows(path, rows, header=HEADER):
    """Write a small synthetic CSV file for a test."""
    with Path(path).open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return Path(path)


def make_energy(available=1200.0, consumption=180.0, capacity=5000.0):
    return Resource("R002", "energy", "PWR-03", capacity, available, consumption, "kWh")


def action(action_id, add=0.0, saving=0.0):
    return Strategy(action_id, f"Test {action_id}", add, saving, "test", "PWR-03")


class DataCleaningTests(unittest.TestCase):
    def test_empty_file_and_header_only_file(self):
        """An empty file is rejected; a header-only file has zero data rows."""
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.csv"
            empty.write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                normalization.read_sensor_rows(empty)

            header_only = Path(tmp) / "header_only.csv"
            header_only.write_text(",".join(HEADER) + "\n", encoding="utf-8")
            rows = normalization.read_sensor_rows(header_only)
            result = normalization.normalize_records(rows)
            self.assertEqual(result["total_rows"], 0)
            self.assertEqual(result["valid_count"], 0)
            self.assertEqual(result["removed"], 0)

    def test_boundary_values_are_kept_and_outside_values_rejected(self):
        """0 and 100 are valid for %, -50 and 60 are valid for C."""
        rows = [
            ["R1", "2042-12-19 00:00", "S1", "OXY-02", "oxygen", "0", "%"],
            ["R2", "2042-12-19 00:01", "S2", "OXY-02", "oxygen", "100", "%"],
            ["R3", "2042-12-19 00:02", "S3", "OXY-02", "oxygen", "100,01", "%"],
            ["R4", "2042-12-19 00:03", "S4", "OXY-02", "oxygen", "-0.01", "%"],
            ["R5", "2042-12-19 00:04", "S5", "HAB-01", "temperature", "-50", "C"],
            ["R6", "2042-12-19 00:05", "S6", "HAB-01", "temperature", "60", "C"],
            ["R7", "2042-12-19 00:06", "S7", "HAB-01", "temperature", "-50.1", "C"],
            ["R8", "2042-12-19 00:07", "S8", "HAB-01", "temperature", "60.1", "C"],
        ]
        result = normalization.normalize_records(rows)
        self.assertEqual(result["valid_count"], 4)
        self.assertEqual(result["removed_by_reason"], {"out_of_range": 4})
        self.assertEqual([r["record_id"] for r in result["valid"]], ["R1", "R2", "R5", "R6"])
        self.assertEqual(result["valid"][0]["value"], 0.0)
        self.assertEqual(result["valid"][1]["value"], 100.0)

    def test_duplicate_rows_keep_only_first(self):
        """Exact duplicate rows are removed and counted once each."""
        row = ["R1", "19.12.2042 00:00", "S1", "H2O-04", "water", "50,5%", "%"]
        result = normalization.normalize_records([row, list(row), list(row)])
        self.assertEqual(result["valid_count"], 1)
        self.assertEqual(result["removed"], 2)
        self.assertEqual(result["removed_by_reason"], {"duplicate_row": 2})
        self.assertEqual(result["valid"][0]["timestamp"], "2042-12-19 00:00")
        self.assertEqual(result["valid"][0]["value"], 50.5)

    def test_each_invalid_row_gets_exactly_one_reason(self):
        """Malformed, empty, unknown sector, metric mismatch, bad date/value."""
        rows = [
            [],
            ["", "", "", "", "", "", ""],
            ["R1", "2042-12-19 00:00", "S1"],
            ["", "2042-12-19 00:00", "S1", "OXY-02", "oxygen", "10", "%"],
            ["R2", "19-12-2042 00:00", "S2", "OXY-02", "oxygen", "10", "%"],
            ["R3", "2042-12-19 00:00", "S3", "MOON-99", "oxygen", "10", "%"],
            ["R4", "2042-12-19 00:00", "S4", "OXY-02", "water", "10", "%"],
            ["R5", "2042-12-19 00:00", "S5", "OXY-02", "oxygen", "NaN", "%"],
            ["R6", "2042-12-19 00:00", "S6", "OXY-02", "oxygen", "inf", "%"],
            ["R7", "2042-12-19 00:00", "S7", "OXY-02", "oxygen", "abc", "%"],
        ]
        result = normalization.normalize_records(rows)
        self.assertEqual(result["valid_count"], 0)
        self.assertEqual(
            result["removed_by_reason"],
            {
                "empty_row": 2,
                "malformed_row": 1,
                "blank_record_id": 1,
                "invalid_timestamp": 1,
                "unknown_sector": 1,
                "metric_unit_mismatch": 1,
                "invalid_value": 3,
            },
        )
        self.assertEqual(result["removed"], sum(result["removed_by_reason"].values()))

    def test_parse_value_handles_commas_percent_and_cycles(self):
        self.assertEqual(normalization.parse_value("26,5%"), 26.5)
        self.assertEqual(normalization.parse_value(" 0 "), 0.0)
        for bad in ("", "  ", "%", "NaN", "inf", "-inf", "abc"):
            self.assertIsNone(normalization.parse_value(bad))

    def test_all_three_date_formats_normalize_to_one_format(self):
        for text in ("2042-12-19 00:00", "19.12.2042 00:00", "19/12/2042 00:00"):
            self.assertEqual(normalization.parse_timestamp(text), "2042-12-19 00:00")
        self.assertIsNone(normalization.parse_timestamp("2042-13-40 99:99"))


class ResourceAndRiskTests(unittest.TestCase):
    def test_zero_consumption_means_no_depletion(self):
        """consumption 0 with positive stock -> hours None, risk STABLE."""
        resource = Resource("R9", "water", "H2O-04", 1000.0, 500.0, 0.0, "L")
        self.assertIsNone(resource.hours_remaining)
        self.assertEqual(resource.risk_level, "STABLE")
        self.assertEqual(resource.percent_remaining, 50.0)

        plan = EnergyPlan(
            Resource("R002", "energy", "PWR-03", 5000.0, 1200.0, 10.0, "kWh"),
            [action("A1", saving=10.0)],
        )
        self.assertEqual(plan.consumption, 0.0)
        self.assertIsNone(plan.hours_remaining)
        self.assertEqual(plan.status([plan.energy]), "STABILIZED")

    def test_empty_stock_is_zero_hours_and_critical(self):
        resource = Resource("R9", "food", "AGR-05", 2000.0, 0.0, 25.0, "kg")
        self.assertEqual(resource.hours_remaining, 0.0)
        self.assertEqual(resource.risk_level, "CRITICAL")

    def test_risk_level_boundaries(self):
        """6 is WARNING, 12 is MONITOR, 24 is STABLE (lower bounds inclusive)."""
        cases = [
            (1200.0, 200.0, "WARNING"),   # 6.0 h exactly
            (120.0, 20.0, "WARNING"),
            (239.9, 20.0, "WARNING"),     # 11.995 h
            (240.0, 20.0, "MONITOR"),     # 12.0 h exactly
            (1200.0, 50.0, "STABLE"),     # 24.0 h exactly
            (1200.0, 100.0, "MONITOR"),   # 12.0 h
        ]
        for available, consumption, expected in cases:
            resource = make_energy(available, consumption)
            self.assertEqual(resource.risk_level, expected, (available, consumption))

        critical = make_energy(1199.0, 200.0)  # 5.995 h
        self.assertEqual(critical.risk_level, "CRITICAL")


class StrategyTests(unittest.TestCase):
    def test_invalid_action_codes_are_rejected(self):
        available = {code: action(code) for code in ("A1", "A2", "A3", "A4", "A5", "A6")}
        with self.assertRaises(ValueError):
            select_strategies(available, ["A5", "A9"])
        with self.assertRaises(ValueError):
            select_strategies(available, ["A1", "A1"])
        with self.assertRaises(ValueError):
            select_strategies(available, ["A1", "A2", "A3", "A4", "A5"])
        with self.assertRaises(ValueError):
            select_strategies(available, [""])
        self.assertEqual(len(select_strategies(available, ["a5", "A6", "A2", "A4"])), 4)

    def test_energy_plan_before_and_after(self):
        energy = make_energy()
        chosen = [action("A5", add=300.0), action("A6", saving=25.0), action("A2", saving=15.0), action("A4", saving=10.0)]
        baseline = EnergyPlan(energy)
        plan = EnergyPlan(energy, chosen)
        self.assertEqual(baseline.energy_remaining, 1200.0)
        self.assertAlmostEqual(baseline.hours_remaining, 1200.0 / 180.0)
        self.assertEqual(plan.energy_remaining, 1500.0)
        self.assertEqual(plan.consumption, 130.0)
        self.assertAlmostEqual(plan.hours_remaining, 1500.0 / 130.0)
        self.assertAlmostEqual(plan.energy_percent, 30.0)

    def test_target_threshold_is_inclusive(self):
        """Exactly 10 hours is STABILIZED; just below is INSUFFICIENT."""
        energy = make_energy(available=1200.0, consumption=120.0)
        self.assertAlmostEqual(EnergyPlan(energy).hours_remaining, 10.0)
        self.assertEqual(EnergyPlan(energy).status([energy]), "STABILIZED")

        below = make_energy(available=1199.0, consumption=120.0)
        self.assertEqual(EnergyPlan(below).status([below]), "INSUFFICIENT")

    def test_colony_hours_uses_shortest_resource(self):
        energy = make_energy(available=1200.0, consumption=60.0)  # 20 h
        water = Resource("R003", "water", "H2O-04", 20000.0, 3000.0, 300.0, "L")  # 10 h
        plan = EnergyPlan(energy)
        self.assertAlmostEqual(plan.colony_hours([energy, water]), 10.0)


class PipelineTests(unittest.TestCase):
    def test_full_pipeline_on_real_dataset(self):
        """Run on the provided dataset into a temporary output folder."""
        with tempfile.TemporaryDirectory() as tmp:
            manager = main.MissionManager(
                data_dir=main.DEFAULT_DATA_DIR,
                out_dir=tmp,
                team="Test Komandası",
                action_ids=main.DEFAULT_ACTIONS,
            )
            context = manager.run()

            self.assertEqual(context["quality"]["total_rows"], 1500)
            self.assertEqual(context["quality"]["valid"], 1400)
            self.assertEqual(context["quality"]["removed"], 100)
            self.assertEqual(context["population"], 240)

            after = context["plan"]["after"]
            self.assertEqual(after["energy_remaining"], 1500.0)
            self.assertEqual(after["consumption"], 130.0)
            self.assertAlmostEqual(after["energy_percent"], 30.0)
            self.assertAlmostEqual(after["hours_remaining"], 1500.0 / 130.0)
            self.assertAlmostEqual(after["colony_hours"], 1500.0 / 130.0)
            self.assertEqual(after["status"], "STABILIZED")
            self.assertGreaterEqual(after["colony_hours"], 10.0)

            json_path = Path(tmp) / "mission_result.json"
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            template = json.loads(
                (main.DEFAULT_DATA_DIR / "mission_result_template.json").read_text(encoding="utf-8")
            )
            self.assertEqual(list(payload.keys()), list(template.keys()))
            self.assertEqual(payload["team"], "Test Komandası")
            self.assertEqual(payload["valid"], 1400)
            self.assertEqual(payload["removed"], 100)
            self.assertEqual(payload["action_ids"], ["A5", "A6", "A2", "A4"])
            self.assertEqual(payload["energy_remaining"], 1500.0)
            self.assertEqual(payload["energy_percent"], 30.0)
            self.assertEqual(payload["consumption"], 130.0)
            self.assertEqual(payload["hours_remaining"], 11.54)
            self.assertEqual(payload["colony_hours"], 11.54)
            self.assertEqual(payload["mission_status"], "STABILIZED")

            html_text = (Path(tmp) / "report.html").read_text(encoding="utf-8")
            for expected in ("1400", "1500.00", "130.00", "11.54", "STABILIZED", "A5", "OXY-02"):
                self.assertIn(expected, html_text)

            clean_rows = normalization.read_sensor_rows(Path(tmp) / "sensors_clean.csv")
            self.assertEqual(len(clean_rows), 1400)

    def test_cli_reports_invalid_action_with_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = main.main(["--out-dir", tmp, "--actions", "A5,A99"])
            self.assertEqual(code, 1)

    def test_ranking_contains_a_plan_reaching_target(self):
        strategies = read_strategies(main.DEFAULT_DATA_DIR / "strategies.csv")
        resources_list = main.read_resources(main.DEFAULT_DATA_DIR / "resources.csv")
        energy = main.find_resource(resources_list, "energy")
        ranked = main.compare_plans(strategies, energy, resources_list, limit=56)
        best = ranked[0]
        self.assertEqual(best["status"], "STABILIZED")
        self.assertIsNotNone(best["colony_hours"])
        self.assertAlmostEqual(best["colony_hours"], 12.5)  # A5 + A6 + A1 + A2
        self.assertEqual(best["action_ids"], ["A1", "A2", "A5", "A6"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
