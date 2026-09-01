"""
Integration tests for the /api/v2 calibration blueprint.

Uses Flask's test client, so no server needs to be running and no port is
touched.  Storage is a per-test temp directory, so tests never see each other's
runs and nothing is written into the repository.

Run from the repository root:
    PYTHONPATH=. python3 -m unittest tests.integration.test_calibration_api -v
"""

import json
import shutil
import tempfile
import unittest

from flask import Flask

from src.calibration.routes import build_blueprint
from src.calibration.service import CalibrationService
from src.calibration.store import RunStore


def trial_body(**overrides):
    body = {
        "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
        "master": {"TZ": 607.681, "AY": 280.405, "AZ": 407.518},
        "readings": {
            "tool_output": 127.005,
            "A1": 0.0,
            "A2": 0.15,
            "B1": 0.13,
            "B2": 0.0,
        },
        "g_value": 0.0,
    }
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(body.get(key), dict):
            body[key] = {**body[key], **value}
        else:
            body[key] = value
    return body


def estimate_case(tz, ay, az, a1, a2, b1, b2, tool=127.005):
    """One /api/v2/estimate test case (a different shape from a trial body)."""
    return {
        "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
        "master": {"TZ": tz, "AY": ay, "AZ": az},
        "readings": {"tool_output": tool, "A1": a1, "A2": a2, "B1": b1, "B2": b2},
    }


def five_estimate_cases():
    """The minimum accepted batch: five near-identical shop readings."""
    return [
        estimate_case(607.681, 280.405, 407.518, 0.00, 0.150, 0.130, 0.000),
        estimate_case(607.681, 280.405, 407.668, 0.00, 0.152, 0.130, 0.002),
        estimate_case(607.681, 280.390, 407.668, 0.00, 0.148, 0.131, 0.001),
        estimate_case(607.681, 280.390, 407.688, 0.00, 0.151, 0.129, 0.002),
        estimate_case(607.681, 280.400, 407.668, 0.00, 0.149, 0.130, 0.001),
    ]


class CalibrationAPITest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix="calib-test-")
        service = CalibrationService(store=RunStore(directory=self.directory))
        app = Flask(__name__)
        app.register_blueprint(build_blueprint(service=service))
        app.config.update(TESTING=True)
        self.client = app.test_client()
        self.service = service

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    # -- helpers ------------------------------------------------------------ #

    def start_run(self, **kwargs):
        response = self.client.post("/api/v2/runs", json=kwargs)
        self.assertEqual(response.status_code, 201)
        return response.get_json()["run_id"]

    def add(self, run_id, **overrides):
        return self.client.post(
            f"/api/v2/runs/{run_id}/trials", json=trial_body(**overrides)
        )

    # -- meta --------------------------------------------------------------- #

    def test_health_declares_no_trial_limit(self):
        payload = self.client.get("/api/v2/health").get_json()
        self.assertIsNone(payload["trial_limit"])
        self.assertEqual(payload["readings_per_trial"], 5)

    def test_schema_documents_all_five_readings_and_the_base(self):
        payload = self.client.get("/api/v2/schema").get_json()
        readings = set(payload["trial"]["readings"])
        # The five required readings, plus the optional per-station angles.
        self.assertTrue({"tool_output", "A1", "A2", "B1", "B2"} <= readings)
        self.assertIn("angles", readings)
        self.assertEqual(set(payload["trial"]["machine"]), {"x", "y", "z"})
        self.assertEqual(set(payload["trial"]["master"]), {"TZ", "AY", "AZ"})

    def test_schema_documents_every_posted_route(self):
        """A route the schema does not mention is a route the UI cannot discover.

        The front-end reads this contract instead of hardcoding keys, so adding an
        endpoint without documenting it here is how the two drift apart.
        """
        payload = self.client.get("/api/v2/schema").get_json()
        self.assertIn("estimate_request", payload)
        self.assertIn("adjust_request", payload)
        self.assertEqual(
            set(payload["adjust_request"]), {"test_cases", "candidate"}
        )

    # -- runs --------------------------------------------------------------- #

    def test_create_and_fetch_a_run(self):
        run_id = self.start_run(machine_label="VMX SR #2", rotary_axis="A")
        payload = self.client.get(f"/api/v2/runs/{run_id}").get_json()
        self.assertEqual(payload["machine_label"], "VMX SR #2")
        self.assertEqual(payload["trial_count"], 0)
        self.assertEqual(payload["summary"], "No trials recorded yet.")

    def test_unknown_run_is_404_not_500(self):
        response = self.client.get("/api/v2/runs/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.get_json())

    def test_run_ids_are_unique_within_the_same_second(self):
        ids = {self.start_run() for _ in range(20)}
        self.assertEqual(len(ids), 20)

    # -- trials ------------------------------------------------------------- #

    def test_add_a_trial_returns_derived_quality_and_guidance(self):
        run_id = self.start_run()
        payload = self.add(run_id).get_json()
        self.assertTrue(payload["stored"])
        self.assertAlmostEqual(payload["derived"]["centerline"], -0.01)
        self.assertIn("grade", payload["quality"])
        self.assertIn("action", payload["guidance"])
        self.assertIn("delta", payload["correction"])

    def test_no_cap_on_trials(self):
        """The point of the exercise: an operator may probe as often as needed."""
        run_id = self.start_run()
        for step in range(40):
            response = self.add(run_id, g_value=step * 0.05)
            self.assertEqual(response.status_code, 201, f"failed at trial {step + 1}")
        payload = self.client.get(f"/api/v2/runs/{run_id}").get_json()
        self.assertEqual(payload["trial_count"], 40)
        self.assertEqual(len(payload["trend"]), 40)

    def test_every_trial_carries_its_own_base_and_tool_output(self):
        run_id = self.start_run()
        self.add(run_id, machine={"z": -474.627}, readings={"tool_output": 127.005})
        self.add(run_id, machine={"z": -474.500}, readings={"tool_output": 127.100})
        trend = self.client.get(f"/api/v2/runs/{run_id}").get_json()["trend"]
        self.assertAlmostEqual(trend[0]["machine"]["z"], -474.627)
        self.assertAlmostEqual(trend[1]["machine"]["z"], -474.500)
        self.assertAlmostEqual(trend[0]["tool_output"], 127.005)
        self.assertAlmostEqual(trend[1]["tool_output"], 127.100)

    def test_base_shift_between_trials_is_surfaced(self):
        run_id = self.start_run()
        self.add(run_id)
        payload = self.add(run_id, machine={"z": -474.427}).get_json()
        self.assertAlmostEqual(payload["derived"]["base_shift"], 0.2, places=6)
        self.assertTrue(any("base moved" in note for note in payload["notes"]))

    def test_run_reports_base_stability_across_all_trials(self):
        run_id = self.start_run()
        self.add(run_id, machine={"z": -474.627})
        self.add(run_id, machine={"z": -474.427})
        self.add(run_id, machine={"z": -474.527})
        stability = self.client.get(f"/api/v2/runs/{run_id}").get_json()["base_stability"]
        self.assertAlmostEqual(stability["z_spread"], 0.2, places=6)

    def test_angles_are_optional_and_default_to_nominal(self):
        run_id = self.start_run()
        payload = self.add(run_id).get_json()
        self.assertEqual(payload["derived"]["angles"]["A2"], -90.0)

    def test_off_nominal_angle_warns_the_operator(self):
        run_id = self.start_run()
        payload = self.add(run_id, readings={"angles": {"B1": 87.0}}).get_json()
        self.assertTrue(
            any("Rotary angle not at nominal" in note for note in payload["notes"]),
            payload["notes"],
        )

    def test_csv_includes_the_angle_columns(self):
        run_id = self.start_run()
        self.add(run_id, readings={"angles": {"A2": -89.0}})
        header = self.client.get(
            f"/api/v2/runs/{run_id}/export.csv"
        ).get_data(as_text=True).splitlines()[0]
        for column in ("angle_A1", "angle_A2", "angle_B1", "angle_B2"):
            self.assertIn(column, header)

    def test_preview_does_not_store(self):
        run_id = self.start_run()
        payload = self.client.post(
            f"/api/v2/runs/{run_id}/preview", json=trial_body()
        ).get_json()
        self.assertFalse(payload["stored"])
        self.assertEqual(
            self.client.get(f"/api/v2/runs/{run_id}").get_json()["trial_count"], 0
        )

    def test_preview_and_record_agree_exactly(self):
        """A preview that disagreed with the record would be worse than useless."""
        run_id = self.start_run()
        body = trial_body(readings={"A2": 0.31, "B1": 0.12})
        preview = self.client.post(f"/api/v2/runs/{run_id}/preview", json=body).get_json()
        stored = self.client.post(f"/api/v2/runs/{run_id}/trials", json=body).get_json()
        self.assertEqual(preview["derived"]["centerline"], stored["derived"]["centerline"])
        self.assertEqual(preview["quality"]["grade"], stored["quality"]["grade"])
        self.assertEqual(preview["correction"]["delta"], stored["correction"]["delta"])

    def test_a_mis_keyed_trial_can_be_corrected(self):
        run_id = self.start_run()
        self.add(run_id, readings={"A2": 1.5})
        fixed = self.client.put(
            f"/api/v2/runs/{run_id}/trials/1",
            json=trial_body(readings={"A2": 0.15}, label="re-read"),
        )
        self.assertEqual(fixed.status_code, 200)
        payload = self.client.get(f"/api/v2/runs/{run_id}").get_json()
        self.assertEqual(payload["trial_count"], 1)
        self.assertAlmostEqual(payload["trend"][0]["centerline"], -0.01)
        self.assertEqual(payload["trend"][0]["label"], "re-read")

    def test_a_trial_can_be_deleted(self):
        run_id = self.start_run()
        self.add(run_id)
        self.add(run_id)
        payload = self.client.delete(f"/api/v2/runs/{run_id}/trials/1").get_json()
        self.assertEqual(payload["trial_count"], 1)
        self.assertEqual(payload["trials"][0]["index"], 2)

    def test_updating_an_unknown_trial_is_404(self):
        run_id = self.start_run()
        response = self.client.put(
            f"/api/v2/runs/{run_id}/trials/99", json=trial_body()
        )
        self.assertEqual(response.status_code, 404)

    # -- validation --------------------------------------------------------- #

    def test_missing_reading_is_400_with_the_field_named(self):
        run_id = self.start_run()
        body = trial_body()
        del body["readings"]["tool_output"]
        response = self.client.post(f"/api/v2/runs/{run_id}/trials", json=body)
        self.assertEqual(response.status_code, 400)
        self.assertIn("readings.tool_output", response.get_json()["fields"])

    def test_missing_machine_base_is_400(self):
        run_id = self.start_run()
        body = trial_body()
        del body["machine"]
        response = self.client.post(f"/api/v2/runs/{run_id}/trials", json=body)
        self.assertEqual(response.status_code, 400)

    def test_all_bad_fields_reported_in_one_response(self):
        run_id = self.start_run()
        body = trial_body(machine={"x": "abc"}, readings={"A1": "", "B2": None})
        fields = self.client.post(
            f"/api/v2/runs/{run_id}/trials", json=body
        ).get_json()["fields"]
        self.assertIn("machine.x", fields)
        self.assertIn("readings.A1", fields)
        self.assertIn("readings.B2", fields)

    def test_malformed_json_is_400_not_500(self):
        run_id = self.start_run()
        response = self.client.post(
            f"/api/v2/runs/{run_id}/trials",
            data="{not json",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_internal_errors_never_leak_details(self):
        run_id = self.start_run()
        response = self.client.post(
            f"/api/v2/runs/{run_id}/trials", data="[]", content_type="application/json"
        )
        self.assertIn(response.status_code, (400, 500))
        self.assertNotIn("Traceback", json.dumps(response.get_json()))

    # -- persistence and export --------------------------------------------- #

    def test_a_run_survives_a_fresh_service_instance(self):
        """Server restart used to wipe every session; now runs reload from disk."""
        run_id = self.start_run(machine_label="persist me")
        self.add(run_id)
        self.add(run_id)

        reloaded = CalibrationService(store=RunStore(directory=self.directory))
        payload = reloaded.get_run(run_id)
        self.assertEqual(payload["trial_count"], 2)
        self.assertEqual(payload["machine_label"], "persist me")

    def test_csv_export_contains_every_input_column(self):
        run_id = self.start_run()
        self.add(run_id)
        response = self.client.get(f"/api/v2/runs/{run_id}/export.csv")
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        header = text.splitlines()[0]
        for column in ("machine_x", "machine_y", "machine_z", "tool_output",
                       "A1", "A2", "B1", "B2", "TZ", "AY", "AZ", "centerline"):
            self.assertIn(column, header)
        self.assertEqual(len(text.strip().splitlines()), 2)

    # -- guidance ----------------------------------------------------------- #

    def test_converged_trial_is_told_to_accept(self):
        run_id = self.start_run()
        payload = self.add(
            run_id, readings={"A1": 0.98, "A2": 1.0, "B1": 1.0, "B2": 0.99}
        ).get_json()
        self.assertEqual(payload["guidance"]["action"], "accept")
        self.assertTrue(payload["guidance"]["converged"])

    def test_out_of_tolerance_trial_gets_an_adjustment_instruction(self):
        run_id = self.start_run()
        payload = self.add(
            run_id, readings={"A1": 0.0, "A2": 0.30, "B1": 0.10, "B2": 0.0}
        ).get_json()
        self.assertEqual(payload["guidance"]["action"], "adjust")
        self.assertGreater(payload["correction"]["delta"]["AZ"], 0)
        self.assertTrue(payload["correction"]["rationale"])

    def test_noisy_but_centred_trial_is_told_to_re_probe(self):
        """Adjusting parameters to chase measurement noise is the classic error."""
        run_id = self.start_run()
        payload = self.add(
            run_id, readings={"A1": 0.0, "A2": 0.20, "B1": 0.20, "B2": 0.30}
        ).get_json()
        self.assertTrue(payload["quality"]["centerline_within_target"])
        self.assertEqual(payload["guidance"]["action"], "re-probe")

    def test_best_trial_is_chosen_among_passing_rounds(self):
        run_id = self.start_run()
        # Tiny centerline but wild readings: must not win.
        self.add(run_id, readings={"A1": 0.0, "A2": 0.40, "B1": 0.40, "B2": 0.60})
        # Clean, repeatable, on target.
        self.add(run_id, readings={"A1": 0.98, "A2": 1.0, "B1": 1.0, "B2": 0.99})
        best = self.client.get(f"/api/v2/runs/{run_id}").get_json()["best"]
        self.assertEqual(best["index"], 2)
        self.assertEqual(best["selected_from"], "passing trials")


    def test_csv_export_sanitizes_formula_label(self):
        """OWASP CSV injection: a label starting with = + - @ must not execute."""
        run_id = self.start_run()
        for payload in ("=cmd|' /C calc'!A0", "+2+3", "-2+3", "@sum(A1:A10)"):
            self.add(run_id, label=payload)
        text = self.client.get(f"/api/v2/runs/{run_id}/export.csv").get_data(as_text=True)
        # csv.writer quotes fields; the injected char must be prefixed with '
        for raw in ("=cmd", "+2+3", "-2+3", "@sum"):
            self.assertNotIn(f'"{raw}', text)
        self.assertIn("'=cmd", text)
        self.assertIn("'+2+3", text)
        self.assertIn("'-2+3", text)
        self.assertIn("'@sum", text)

    # -- estimate endpoint -------------------------------------------------- #
    # Merged from the former tests/integration/test_estimate_api.py: only the
    # cases that assert something no other test covers were kept.

    def estimate(self, cases):
        return self.client.post("/api/v2/estimate", json={"test_cases": cases})

    def test_the_declared_minimum_is_five(self):
        response = self.estimate(five_estimate_cases())
        self.assertEqual(response.get_json()["min_test_cases"], 5)

    def test_missing_reading_names_the_exact_cell(self):
        cases = five_estimate_cases()
        # The field path is 1-based, so breaking the first case names ".1".
        del cases[0]["readings"]["B1"]
        response = self.estimate(cases)
        self.assertEqual(response.status_code, 400)
        self.assertIn("test_cases.1.readings.B1", response.get_json()["fields"])

    def test_method_is_named_in_the_response(self):
        body = self.estimate(five_estimate_cases()).get_json()
        self.assertIn("least squares", body["estimate"]["method"])

    def test_evil_origin_gets_no_cors_header(self):
        """Only explicit origins are allowed; evil.com must not get ACAO."""
        # Use real app factory which configures CORS; blueprint-only app has no CORS.
        import os as _os
        from unittest.mock import patch as _patch
        from src.api.server import create_app as _create_app
        from src.calibration.store import RunStore as _RunStore
        from src.calibration.service import CalibrationService as _Svc
        with _patch.dict(_os.environ, {"CALIBRATION_RUN_DIR": self.directory}, clear=False):
            _app = _create_app()
            # Replace service store with our temp-dir service so run_id is found
            # create_app used env dir which is our temp dir, so service already shares it
            _client = _app.test_client()
            _client.post("/api/v2/runs", json={"machine_label": "cors-evil"})
            # Need a real run to GET; use start_run via new client
            _run_id = _client.post("/api/v2/runs", json={}).get_json()["run_id"]
            response = _client.get(
                f"/api/v2/runs/{_run_id}",
                headers={"Origin": "https://evil.com"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))

    def test_allowed_origin_gets_cors_header(self):
        """Sanity: the configured localhost origins still work."""
        import os as _os
        from unittest.mock import patch as _patch
        from src.api.server import create_app as _create_app
        with _patch.dict(_os.environ, {"CALIBRATION_RUN_DIR": self.directory}, clear=False):
            _app = _create_app()
            _client = _app.test_client()
            _run_id = _client.post("/api/v2/runs", json={}).get_json()["run_id"]
            response = _client.get(
                f"/api/v2/runs/{_run_id}",
                headers={"Origin": "http://localhost:8080"},
            )
            self.assertEqual(
                response.headers.get("Access-Control-Allow-Origin"), "http://localhost:8080"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
