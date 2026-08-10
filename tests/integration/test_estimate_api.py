"""Integration tests for POST /api/v2/estimate."""

from __future__ import annotations

import shutil
import tempfile
import unittest

from flask import Flask

from src.calibration.routes import build_blueprint


def case(tz, ay, az, a1, a2, b1, b2, tool=127.005):
    return {
        "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
        "master": {"TZ": tz, "AY": ay, "AZ": az},
        "readings": {
            "tool_output": tool,
            "A1": a1, "A2": a2, "B1": b1, "B2": b2,
        },
    }


class TestEstimateEndpoint(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        app = Flask(__name__)
        app.register_blueprint(build_blueprint(storage_dir=self.directory))
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def post(self, cases):
        return self.client.post("/api/v2/estimate", json={"test_cases": cases})

    def test_five_cases_return_an_estimate(self):
        response = self.post([
            case(607.681, 280.405, 407.518, 0.00, 0.150, 0.130, 0.000),
            case(607.681, 280.405, 407.668, 0.00, 0.152, 0.130, 0.002),
            case(607.681, 280.390, 407.668, 0.00, 0.148, 0.131, 0.001),
            case(607.681, 280.390, 407.688, 0.00, 0.151, 0.129, 0.002),
            case(607.681, 280.400, 407.668, 0.00, 0.149, 0.130, 0.001),
        ])
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        estimate = body["estimate"]
        for name in ("TZ", "AY", "AZ"):
            self.assertIn(name, estimate["master"])
            self.assertIn(name, estimate["standard_error"])
            self.assertIn(name, estimate["interval95"])
        self.assertEqual(estimate["test_cases_used"], 5)
        self.assertEqual(estimate["observations"], 15)

    def test_the_declared_minimum_is_five(self):
        response = self.post([
            case(607.681, 280.405, 407.518, 0.00, 0.150, 0.130, 0.000),
            case(607.681, 280.405, 407.668, 0.00, 0.152, 0.130, 0.002),
            case(607.681, 280.390, 407.668, 0.00, 0.148, 0.131, 0.001),
            case(607.681, 280.390, 407.688, 0.00, 0.151, 0.129, 0.002),
            case(607.681, 280.400, 407.668, 0.00, 0.149, 0.130, 0.001),
        ])
        self.assertEqual(response.get_json()["min_test_cases"], 5)

    def test_four_cases_are_rejected_with_a_named_field(self):
        response = self.post([
            case(607.681, 280.405, 407.518, 0.0, 0.150, 0.130, 0.000),
            case(607.681, 280.405, 407.668, 0.0, 0.152, 0.130, 0.002),
            case(607.681, 280.390, 407.668, 0.0, 0.148, 0.131, 0.001),
            case(607.681, 280.390, 407.688, 0.0, 0.151, 0.129, 0.002),
        ])
        self.assertEqual(response.status_code, 400)
        self.assertIn("test_cases", response.get_json()["fields"])

    def test_missing_reading_names_the_exact_cell(self):
        broken = case(607.681, 280.405, 407.518, 0.0, 0.15, 0.13, 0.0)
        del broken["readings"]["B1"]
        response = self.post([
            broken,
            case(607.681, 280.405, 407.668, 0.0, 0.152, 0.130, 0.002),
            case(607.681, 280.390, 407.668, 0.0, 0.148, 0.131, 0.001),
            case(607.681, 280.390, 407.688, 0.0, 0.151, 0.129, 0.002),
            case(607.681, 280.400, 407.668, 0.0, 0.149, 0.130, 0.001),
        ])
        self.assertEqual(response.status_code, 400)
        self.assertIn("test_cases.1.readings.B1", response.get_json()["fields"])

    def test_not_a_list_is_a_400(self):
        response = self.client.post("/api/v2/estimate", json={"test_cases": "three"})
        self.assertEqual(response.status_code, 400)

    def test_malformed_json_is_400_not_500(self):
        response = self.client.post(
            "/api/v2/estimate", data="{not json", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)

    def test_per_case_quality_is_returned_for_every_row(self):
        response = self.post([
            case(607.681, 280.405, 407.518, 0.00, 0.150, 0.130, 0.000),
            case(607.681, 280.405, 407.668, 0.00, 0.152, 0.130, 0.002),
            case(607.681, 280.390, 407.668, 0.00, 0.148, 0.131, 0.001),
            case(607.681, 280.390, 407.688, 0.00, 0.151, 0.129, 0.002),
            case(607.681, 280.400, 407.668, 0.00, 0.149, 0.130, 0.001),
        ])
        quality = response.get_json()["quality"]
        self.assertEqual(len(quality), 5)
        for entry in quality:
            self.assertIn("centerline", entry)
            self.assertIn("grade", entry)

    def test_no_cap_on_batch_size(self):
        cases = [
            case(607.681, 280.405, 407.518, 0.0, 0.15, 0.13, 0.001 * (i % 4))
            for i in range(120)
        ]
        response = self.post(cases)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["estimate"]["test_cases_used"], 120)

    def test_estimate_needs_no_run(self):
        # Stateless: nothing was created, no run id supplied.
        response = self.post([
            case(607.681, 280.405, 407.518, 0.0, 0.0, 0.0, 0.0)
            for _ in range(5)
        ])
        self.assertEqual(response.status_code, 200)
        master = response.get_json()["estimate"]["master"]
        self.assertAlmostEqual(master["AZ"], 407.518, places=6)

    def test_outlier_row_is_reported(self):
        cases = [
            case(607.681, 280.405, 407.518, 0.0, 0.15, 0.13, 0.002)
            for _ in range(6)
        ]
        cases.append(case(607.681, 280.405, 407.518, 0.0, 1.5, 0.13, 0.002))
        body = self.post(cases).get_json()
        self.assertIn(7, body["estimate"]["outliers"])

    def test_method_is_named_in_the_response(self):
        body = self.post([
            case(607.681, 280.405, 407.518, 0.0, 0.0, 0.0, 0.0)
            for _ in range(5)
        ]).get_json()
        self.assertIn("least squares", body["estimate"]["method"])


if __name__ == "__main__":
    unittest.main()
