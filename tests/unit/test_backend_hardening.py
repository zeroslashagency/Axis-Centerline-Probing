"""Regression tests for the backend hardening fixes.

Every test here failed against the code as it stood before the fix, and each one
pins a defect that was reproduced rather than reasoned about:

  * A `tool_lock` nominal of NaN or an infinity was accepted, reached the
    estimator, and came back inside an HTTP 200 as a bare `NaN` literal.  Python's
    `json.loads` tolerates that; the browser's `JSON.parse` does not, so the
    operator lost the whole answer to a request the server called successful.
  * Two concurrent writes to one run collided on a shared `<path>.tmp` name, and
    the loser's ENOENT set `_directory = None` for the life of the process.  The
    run being written survived; every LATER run silently persisted nothing.
  * Two concurrent adds to one run read `next_index()` before appending and were
    handed the same number, so a later edit or delete hit the wrong round.
  * `/estimate` is unauthenticated and its cross-validation cost grows with the
    square of the batch size, so an oversized body was free CPU: 800 rounds took
    4.7 seconds before the fix and 1600 took 18.7.
  * Traversal through the static route and the run-id path helper was already
    closed.  It is asserted here so a future refactor cannot quietly open it.

Run from the repository root:
    PYTHONPATH=. python3 -m unittest tests.unit.test_backend_hardening -v
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

from flask import Flask

from src.calibration.routes import build_blueprint
from src.calibration.models import (
    _COORD_LIMIT,
    Trial,
    ValidationError,
    _coerce_float,
)
from src.calibration.service import MAX_TEST_CASES, CalibrationService
from src.calibration.store import RunStore


TRUTH = {"TZ": 607.681, "AY": 280.405, "AZ": 407.518}


def case_body(index: int = 0, vary: bool = True):
    """One test-case payload whose readings encode loaded-minus-truth exactly.

    Inverting the mode basis with zero drift, as tests/unit/test_locks.py does:
        A1 = c + s      A2 = c - d - s
        B1 = c + d - s  B2 = c + s
    `vary=True` moves the loaded master data between rounds, which is what makes a
    set observable; the fits here need to SUCCEED so that a strictly-valid
    response body is a meaningful assertion rather than a 400 in disguise.
    """
    offset = 0.01 * ((index % 4) - 1.5) if vary else 0.0
    loaded = {name: TRUTH[name] + offset for name in TRUTH}
    common = loaded["TZ"] - TRUTH["TZ"]
    symmetry = loaded["AY"] - TRUTH["AY"]
    differential = loaded["AZ"] - TRUTH["AZ"]
    return {
        "machine": {"x": 120.101, "y": 328.785, "z": -474.627},
        "master": dict(loaded),
        "readings": {
            "tool_output": 127.005,
            "A1": common + symmetry,
            "A2": common - differential - symmetry,
            "B1": common + differential - symmetry,
            "B2": common + symmetry,
        },
    }


def trial_body(**overrides):
    """A single recordable trial, matching tests/integration/test_calibration_api.py."""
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


def strict_json(raw_text: str):
    """Parse a response body the way the BROWSER parses it.

    `json.loads` silently accepts bare `NaN`, `Infinity` and `-Infinity`, which
    are not JSON and which `JSON.parse` rejects outright.  Passing
    `parse_constant` makes Python exactly as strict, so a non-finite float that
    reached the wire fails here instead of only in the operator's browser.
    """

    def reject(name: str):
        raise AssertionError(
            f"response body contains the non-finite literal {name!r}, "
            f"which JSON.parse rejects"
        )

    return json.loads(raw_text, parse_constant=reject)


class ServiceTestCase(unittest.TestCase):
    """A service and a Flask test client over a per-test temp directory."""

    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix="calib-hardening-")
        self.service = CalibrationService(store=RunStore(directory=self.directory))
        app = Flask(__name__)
        app.register_blueprint(build_blueprint(service=self.service))
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def post_raw(self, path: str, raw: str):
        """POST a hand-built body, so JSON that Python can emit but the browser
        cannot read (a bare `NaN`) can be sent the way a real client sends it."""
        return self.client.post(path, data=raw, content_type="application/json")


# -- 1. non-finite tool_lock ------------------------------------------------- #


class TestNonFiniteToolLockIsRejected(ServiceTestCase):
    """NaN and the infinities survive `float()` and defeat every comparison
    (`nan < 0` is False), so before the fix they passed validation, reached the
    estimator, and landed in a 200 response as literals JSON.parse rejects."""

    def test_nan_nominal_is_a_per_field_error(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_tool_lock({"nominal": float("nan")})
        self.assertEqual(
            caught.exception.fields["tool_lock.nominal"], "must be a finite number"
        )

    def test_positive_infinity_nominal_is_a_per_field_error(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_tool_lock({"nominal": float("inf")})
        self.assertEqual(
            caught.exception.fields["tool_lock.nominal"], "must be a finite number"
        )

    def test_negative_infinity_is_reported_as_non_finite_not_as_negative(self):
        """-Infinity was already refused, but for the wrong reason: it tripped the
        `< 0` branch and told the operator a tool reading cannot be negative.  The
        value is not a small negative number, it is not a number at all, and the
        message has to say so or the same input at +Infinity still gets through."""
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_tool_lock({"nominal": float("-inf")})
        self.assertEqual(
            caught.exception.fields["tool_lock.nominal"], "must be a finite number"
        )

    def test_non_finite_tolerance_is_a_per_field_error(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(tolerance=value):
                with self.assertRaises(ValidationError) as caught:
                    self.service._parse_tool_lock(
                        {"nominal": 127.005, "tolerance": value}
                    )
                self.assertEqual(
                    caught.exception.fields["tool_lock.tolerance"],
                    "must be a finite number",
                )

    def test_non_finite_text_is_rejected_too(self):
        """The browser posts input-box contents, so the non-finite value arrives as
        TEXT.  `float("NaN")` and `float("inf")` both succeed, so the string form
        reached the estimator by exactly the same route as the float form."""
        for text in ("NaN", "nan", "Infinity", "inf", "-Infinity", "-inf"):
            with self.subTest(nominal=text):
                with self.assertRaises(ValidationError) as caught:
                    self.service._parse_tool_lock({"nominal": text})
                self.assertEqual(
                    caught.exception.fields["tool_lock.nominal"],
                    "must be a finite number",
                )

    def test_a_finite_negative_nominal_still_reports_the_physical_reason(self):
        """The non-finite guard must not swallow the check it sits in front of."""
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_tool_lock({"nominal": -5.0})
        self.assertEqual(
            caught.exception.fields["tool_lock.nominal"],
            "a tool reading cannot be negative",
        )

    def test_a_valid_tool_lock_is_still_accepted(self):
        lock = self.service._parse_tool_lock({"nominal": 127.005, "tolerance": 0.004})
        self.assertAlmostEqual(lock.nominal, 127.005)
        self.assertAlmostEqual(lock.tolerance, 0.004)


class TestNonFiniteToolLockOverHTTP(ServiceTestCase):
    """The wire-level half of the same defect: a body carrying a bare `NaN` used
    to come back as HTTP 200 whose payload the browser could not parse."""

    def _estimate_body_with_nominal(self, literal: str) -> str:
        """A valid 8-round batch with `tool_lock.nominal` spliced in as a raw
        literal, because `json.dumps` would render float('nan') the same way a
        malicious or buggy client does and this keeps the intent explicit."""
        body = json.dumps({"test_cases": [case_body(i) for i in range(8)]})
        return body[:-1] + f', "tool_lock": {{"nominal": {literal}}}}}'

    def test_bare_non_finite_literals_are_400_with_the_field_named(self):
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                response = self.post_raw(
                    "/api/v2/estimate", self._estimate_body_with_nominal(literal)
                )
                self.assertEqual(response.status_code, 400)
                payload = response.get_json()
                self.assertEqual(
                    payload["fields"]["tool_lock.nominal"], "must be a finite number"
                )

    def test_a_rejected_request_answers_in_strictly_valid_json(self):
        """The error path is the path the browser now takes, so it must be
        readable there too."""
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                response = self.post_raw(
                    "/api/v2/estimate", self._estimate_body_with_nominal(literal)
                )
                payload = strict_json(response.get_data(as_text=True))
                self.assertIn("error", payload)

    def test_a_successful_estimate_body_is_strictly_valid_json(self):
        """The real regression guard: whatever else changes, a 200 from /estimate
        must be parseable by JSON.parse.  Before the fix a non-finite nominal
        produced exactly this status with a body the browser threw away, so
        checking the status alone would not have caught it."""
        scenarios = {
            "varied rounds with a tool lock": {
                "test_cases": [case_body(i) for i in range(8)],
                "tool_lock": {"nominal": 127.005},
            },
            "identical rounds": {
                "test_cases": [case_body(i, vary=False) for i in range(6)],
                "tool_lock": {"nominal": 127.005, "tolerance": 0.005},
            },
            "a locked axis": {
                "test_cases": [case_body(i) for i in range(8)],
                "locks": {"TZ": TRUTH["TZ"]},
                "tool_lock": {"nominal": 127.005},
            },
            "no tool lock at all": {
                "test_cases": [case_body(i) for i in range(8)],
            },
        }
        for name, body in scenarios.items():
            with self.subTest(scenario=name):
                response = self.client.post("/api/v2/estimate", json=body)
                self.assertEqual(response.status_code, 200)
                raw = response.get_data(as_text=True)
                # Belt and braces: the strict parse below is the assertion, but
                # naming the literals makes a failure readable at a glance.
                for literal in ("NaN", "Infinity", "-Infinity"):
                    self.assertNotIn(literal, raw)
                payload = strict_json(raw)
                self.assertIn("estimate", payload)


# -- 2 and 4. concurrency ---------------------------------------------------- #


class ConcurrencyTestCase(ServiceTestCase):
    """Base for the threaded tests.

    Both defects here are lost races, and at the default 5ms switch interval
    CPython rarely preempts inside the few bytecodes that matter -- the pre-fix
    index race reproduced 0 times in 20 attempts at the default and 20 times out
    of 20 at a microsecond.  Shortening the interval does not create the race, it
    just stops the test from passing by luck on a fast machine.
    """

    THREADS = 24

    def setUp(self):
        super().setUp()
        self._switch_interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        # The pre-fix failure path logs a warning per collision, which would bury
        # the test output in ENOENT noise while proving nothing.
        logging.disable(logging.WARNING)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        sys.setswitchinterval(self._switch_interval)
        super().tearDown()

    def add_trials_concurrently(self, run_id: str, count: int = None):
        """Fire `count` add_trial calls at one run, released together.

        A barrier rather than a stagger: the window being tested is a handful of
        bytecodes wide, so the threads have to arrive inside it.
        """
        count = self.THREADS if count is None else count
        gate = threading.Barrier(count)
        failures = []

        def worker(number: int) -> None:
            gate.wait()
            try:
                self.service.add_trial(run_id, trial_body(g_value=number * 0.01))
            except Exception as exc:  # noqa: BLE001 -- recorded, asserted on below
                failures.append(repr(exc))

        threads = [
            threading.Thread(target=worker, args=(number,)) for number in range(count)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return failures

    def run_file(self, run_id: str) -> str:
        return os.path.join(self.directory, f"{run_id}.json")


class TestConcurrentWritesKeepPersistenceAlive(ConcurrencyTestCase):
    def test_a_later_run_still_reaches_disk_after_a_concurrent_burst(self):
        """The damaging half of the collision was invisible in the run that caused
        it.  Its own file was written by whichever thread won, so the burst looked
        fine; the loser's ENOENT had already set `_directory = None`, and every
        run recorded afterwards was kept in memory and lost on restart."""
        busy = self.service.start_run({"machine_label": "concurrent burst"})["run_id"]
        failures = self.add_trials_concurrently(busy)
        self.assertEqual(failures, [], "a concurrent add raised")

        # (a) the run that took the burst is on disk
        self.assertTrue(
            os.path.exists(self.run_file(busy)),
            "the concurrently written run was not persisted",
        )

        # (b) and persistence is still live for everything after it
        later = self.service.start_run({"machine_label": "recorded afterwards"})["run_id"]
        self.service.add_trial(later, trial_body())
        self.assertTrue(
            os.path.exists(self.run_file(later)),
            "a temp-path collision disabled persistence for every later run",
        )

    def test_the_burst_survives_a_fresh_service_reading_the_same_directory(self):
        """On-disk bytes, not just an existing file: a truncated or half-written
        run file would satisfy `os.path.exists` and still lose the calibration."""
        run_id = self.service.start_run({"machine_label": "reload me"})["run_id"]
        self.add_trials_concurrently(run_id)
        expected = self.service.store.get(run_id).count

        reloaded = CalibrationService(store=RunStore(directory=self.directory))
        payload = reloaded.get_run(run_id)
        self.assertEqual(payload["machine_label"], "reload me")
        self.assertEqual(payload["trial_count"], expected)

    def test_no_temp_files_are_left_behind(self):
        """Every write goes through a unique mkstemp name now, so a lost rename
        race leaves a stray file unless the cleanup path runs."""
        run_id = self.service.start_run({})["run_id"]
        self.add_trials_concurrently(run_id)
        leftovers = [name for name in os.listdir(self.directory) if name.endswith(".tmp")]
        self.assertEqual(leftovers, [], f"orphaned temp files: {leftovers}")


class TestTrialIndexesAreUniqueUnderConcurrency(ConcurrencyTestCase):
    def test_concurrent_adds_never_share_a_trial_number(self):
        """`_position_of` returns the FIRST record with a matching index, so two
        rounds numbered 7 mean a later edit or delete silently hits the wrong one.
        The index is allocated inside the store's lock now, together with the
        append."""
        run_id = self.service.start_run({})["run_id"]
        failures = self.add_trials_concurrently(run_id)
        self.assertEqual(failures, [], "a concurrent add raised")

        indexes = [record.index for record in self.service.store.get(run_id).trials]
        self.assertEqual(len(indexes), self.THREADS, "a trial was lost")
        self.assertEqual(
            len(set(indexes)),
            len(indexes),
            f"duplicate trial indexes: {sorted(indexes)}",
        )

    def test_the_numbers_are_a_contiguous_run_starting_at_one(self):
        """`next_index()` is documented as monotonic and never reused; with no
        deletions in play that means exactly 1..N, which also rules out a gap
        left by two threads both taking the same number and one overwriting."""
        run_id = self.service.start_run({})["run_id"]
        self.add_trials_concurrently(run_id)
        indexes = sorted(
            record.index for record in self.service.store.get(run_id).trials
        )
        self.assertEqual(indexes, list(range(1, self.THREADS + 1)))

    def test_every_recorded_trial_is_individually_addressable(self):
        """The consequence an operator would actually hit: fetching each round by
        its number has to return that round, not a namesake."""
        run_id = self.service.start_run({})["run_id"]
        self.add_trials_concurrently(run_id)
        run = self.service.store.get(run_id)
        for record in run.trials:
            self.assertIs(run.get(record.index), record)


# -- 3. request size and batch ceiling --------------------------------------- #


class RealAppTestCase(unittest.TestCase):
    """Fixture over the REAL `create_app`, not a bare blueprint.

    Both the body cap and the static routes live on the app: the cap is app
    config plus an app-level 413 handler, and the static routes exist only here
    because Vercel serves web/ directly in production.  `CALIBRATION_RUN_DIR`
    points at a temp directory so building the app cannot write into the repo.

    Deliberately not named Test*, so unittest discovers it once through each
    subclass rather than running its cases twice.
    """

    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix="calib-hardening-app-")
        self._previous = os.environ.get("CALIBRATION_RUN_DIR")
        os.environ["CALIBRATION_RUN_DIR"] = self.directory

        from src.api.server import MAX_REQUEST_BYTES, create_app

        self.max_request_bytes = MAX_REQUEST_BYTES
        app = create_app()
        app.config.update(TESTING=True)
        self.app = app
        self.client = app.test_client()

    def tearDown(self):
        if self._previous is None:
            os.environ.pop("CALIBRATION_RUN_DIR", None)
        else:
            os.environ["CALIBRATION_RUN_DIR"] = self._previous
        shutil.rmtree(self.directory, ignore_errors=True)

    def get_static(self, path: str):
        """GET and close in one step.

        `send_from_directory` hands back a lazily-read file wrapper, and a test
        client response that is never consumed leaves the descriptor open --
        which surfaces as a ResourceWarning storm rather than a failure.  The
        status and body are captured before closing, which is all these tests
        assert on.
        """
        response = self.client.get(path)
        try:
            return response.status_code, response.get_data(as_text=True)
        finally:
            response.close()


class TestRequestBodyCap(RealAppTestCase):
    def test_the_cap_is_configured_on_the_app(self):
        self.assertEqual(
            self.app.config["MAX_CONTENT_LENGTH"], self.max_request_bytes
        )

    def test_an_oversized_body_is_413_before_the_route_runs(self):
        """A body that is otherwise a perfectly valid, fittable batch: without the
        cap this returned 200 and did the work, so the size alone has to be what
        stops it."""
        padded = json.dumps(
            {
                "test_cases": [case_body(i) for i in range(8)],
                "label": "x" * (self.max_request_bytes + 1),
            }
        )
        self.assertGreater(len(padded.encode("utf-8")), self.max_request_bytes)
        response = self.client.post(
            "/api/v2/estimate", data=padded, content_type="application/json"
        )
        self.assertEqual(response.status_code, 413)

    def test_the_413_answers_in_json_not_html(self):
        padded = json.dumps({"pad": "x" * (self.max_request_bytes + 1)})
        response = self.client.post(
            "/api/v2/estimate", data=padded, content_type="application/json"
        )
        payload = strict_json(response.get_data(as_text=True))
        self.assertEqual(payload["error"], "request body too large")
        self.assertIn("body", payload["fields"])

    def test_a_normal_batch_is_nowhere_near_the_cap(self):
        """The cap is only defensible if real shop use cannot trip it.  A 30-round
        set is the large end of a calibration."""
        normal = json.dumps({"test_cases": [case_body(i) for i in range(30)]})
        self.assertLess(len(normal.encode("utf-8")), self.max_request_bytes // 4)
        response = self.client.post(
            "/api/v2/estimate", data=normal, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)


class TestBatchCeiling(ServiceTestCase):
    def test_one_case_over_the_ceiling_is_400_with_the_count_reported(self):
        body = {"test_cases": [case_body(i) for i in range(MAX_TEST_CASES + 1)]}
        response = self.client.post("/api/v2/estimate", json=body)
        self.assertEqual(response.status_code, 400)
        message = response.get_json()["fields"]["test_cases"]
        self.assertIn(str(MAX_TEST_CASES), message)
        self.assertIn(str(MAX_TEST_CASES + 1), message)

    def test_adjust_enforces_the_same_ceiling(self):
        """`/adjust` walks the same list and was the other unauthenticated way in."""
        body = {
            "test_cases": [case_body(i) for i in range(MAX_TEST_CASES + 1)],
            "candidate": dict(TRUTH),
        }
        response = self.client.post("/api/v2/adjust", json=body)
        self.assertEqual(response.status_code, 400)
        self.assertIn("test_cases", response.get_json()["fields"])

    def test_an_oversized_batch_is_refused_without_being_fitted(self):
        """The ceiling only protects the 30s function limit if it is checked
        BEFORE the fit.  Four times the ceiling is 159 KiB -- under the body cap,
        so nothing else can be doing the rejecting -- and cost 4.7 seconds of
        cross-validation before the fix.  One second is a wide margin over the
        near-zero a length check takes and still far under what fitting costs."""
        count = MAX_TEST_CASES * 4
        body = json.dumps({"test_cases": [case_body(i) for i in range(count)]})
        self.assertLess(len(body.encode("utf-8")), 256 * 1024)

        started = time.monotonic()
        response = self.post_raw("/api/v2/estimate", body)
        elapsed = time.monotonic() - started

        self.assertEqual(response.status_code, 400)
        self.assertLess(
            elapsed, 1.0, f"the oversized batch was fitted before being refused ({elapsed:.2f}s)"
        )

    def test_the_ceiling_leaves_a_real_batch_alone(self):
        """A set at the limit must still fit, or the guard has become the bug."""
        body = {"test_cases": [case_body(i) for i in range(MAX_TEST_CASES)]}
        response = self.client.post("/api/v2/estimate", json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["estimate"]["test_cases_used"], MAX_TEST_CASES
        )


# -- 5. path traversal ------------------------------------------------------- #


#: Traversal attempts, in the encodings that actually reach a Python web app:
#: raw dot-dot, percent-encoded dot-dot, the doubled `....//` that defeats a
#: naive single-pass strip, an absolute path, and a nested escape.
TRAVERSAL_VECTORS = (
    "../src/api/server.py",
    "../../etc/passwd",
    "..%2f..%2fetc%2fpasswd",
    "%2e%2e%2fsrc%2fapi%2fserver.py",
    "....//src/api/server.py",
    "css/../../src/api/server.py",
    "/etc/passwd",
    "..\\..\\src\\api\\server.py",
)


class TestStaticRouteRefusesTraversal(RealAppTestCase):
    def test_the_web_directory_is_still_served(self):
        """A traversal guard that also blocks the real files would pass every
        assertion below and ship a broken UI."""
        status, _ = self.get_static("/")
        self.assertEqual(status, 200)
        for filename in ("index.html", "js/app.js", "css/calibrator.css"):
            with self.subTest(filename=filename):
                status, _ = self.get_static(f"/{filename}")
                self.assertEqual(status, 200)

    def test_no_vector_escapes_the_web_directory(self):
        for vector in TRAVERSAL_VECTORS:
            with self.subTest(vector=vector):
                status, _ = self.get_static(f"/{vector}")
                self.assertEqual(status, 404, f"{vector!r} was not refused")

    def test_no_vector_returns_source_content(self):
        """Status codes can be misread; the content check is unambiguous.  Every
        target above is a real file with a distinctive marker in it."""
        for vector in TRAVERSAL_VECTORS:
            with self.subTest(vector=vector):
                _, body = self.get_static(f"/{vector}")
                for marker in ("MAX_REQUEST_BYTES", "root:", "def create_app"):
                    self.assertNotIn(marker, body)


class TestRunPathHelperRefusesTraversal(unittest.TestCase):
    """`_path_for` takes a run id straight off the URL path, so it is the second
    place a traversal could land -- this time as a file write, not a read."""

    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix="calib-hardening-path-")
        self.store = RunStore(directory=self.directory)

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_every_run_id_resolves_inside_the_run_directory_or_not_at_all(self):
        vectors = (
            "../../etc/passwd",
            "../secret",
            "run-1/../../escape",
            "....//escape",
            "/etc/passwd",
            "..",
            ".",
            "",
            "%2e%2e%2fetc%2fpasswd",
            "..\\..\\escape",
        )
        root = os.path.realpath(self.directory) + os.sep
        for vector in vectors:
            with self.subTest(run_id=vector):
                path = self.store._path_for(vector)
                if path is None:
                    continue  # Refused outright, which is the other valid answer.
                self.assertTrue(
                    os.path.realpath(path).startswith(root),
                    f"{vector!r} resolved to {path!r}, outside {self.directory!r}",
                )

    def test_the_bare_dot_ids_are_refused_rather_than_named(self):
        """`os.path.basename` maps both to themselves, so they are the two ids that
        a basename alone does not make safe."""
        for vector in ("", ".", ".."):
            with self.subTest(run_id=vector):
                self.assertIsNone(self.store._path_for(vector))

    def test_a_traversing_run_id_cannot_write_outside_the_directory(self):
        """End to end, through the code path that actually writes: an escaping id
        must leave nothing above the run directory."""
        parent = os.path.dirname(os.path.realpath(self.directory))
        before = set(os.listdir(parent))

        run = self.store.create(machine_label="traversal")
        run.run_id = "../../escaped-run"
        self.store.save(run)

        self.assertEqual(set(os.listdir(parent)), before)
        self.assertTrue(os.path.exists(os.path.join(self.directory, "escaped-run.json")))

    def test_an_unknown_run_id_is_a_404_shaped_error_not_a_read(self):
        with self.assertRaises(ValidationError) as caught:
            self.store.get("../../etc/passwd")
        self.assertTrue(caught.exception.not_found)


# -- 6. OverflowError from a bare huge integer literal ----------------------- #


#: A bare JSON integer with 400 digits.  `json.loads` keeps it as a Python int:
#: there is no float conversion on the way in, so unlike the string "1e400" and
#: the JSON float literal 1e400 it never becomes `inf` and never meets a
#: finiteness check.  `float()` on it raises OverflowError, which is NOT a
#: subclass of ValueError, so guards written as `except (TypeError, ValueError)`
#: let it through and the request died as a generic 500.
HUGE_INT_LITERAL = "9" * 400
HUGE_INT = int(HUGE_INT_LITERAL)


class TestHugeIntegerLiteralIsAFieldErrorNotACrash(ServiceTestCase):
    """DEFECT 1: OverflowError became an HTTP 500.

    Before the fix every one of the five coercion sites below raised
    `OverflowError: int too large to convert to float` straight out of the
    service, and the API's ValidationError handler never saw it -- the operator
    got `{"error": "internal error"}` with no field named, for a payload that is
    simply out of range.
    """

    def test_the_models_coercion_helper_records_a_field_error(self):
        errors = {}
        self.assertIsNone(_coerce_float(HUGE_INT, "readings.A1", errors))
        self.assertEqual(errors["readings.A1"], "not a finite number")

    def test_a_trial_reading_is_a_field_error_not_an_overflow(self):
        with self.assertRaises(ValidationError) as caught:
            Trial.from_payload(trial_body(readings={"A1": HUGE_INT}))
        self.assertEqual(
            caught.exception.fields["readings.A1"], "not a finite number"
        )

    def test_the_candidate_parser_names_the_axis(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_candidate(
                {"TZ": HUGE_INT, "AY": TRUTH["AY"], "AZ": TRUTH["AZ"]}
            )
        self.assertEqual(caught.exception.fields["candidate.TZ"], "not a finite number")

    def test_the_locks_parser_names_the_axis(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_locks({"TZ": HUGE_INT})
        self.assertEqual(caught.exception.fields["locks.TZ"], "not a finite number")

    def test_the_tool_lock_nominal_names_the_field(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_tool_lock({"nominal": HUGE_INT})
        self.assertIn("tool_lock.nominal", caught.exception.fields)

    def test_the_tool_lock_tolerance_names_the_field(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_tool_lock({"nominal": 127.005, "tolerance": HUGE_INT})
        self.assertIn("tool_lock.tolerance", caught.exception.fields)

    def test_the_string_and_json_float_forms_were_already_handled(self):
        """The asymmetry that made the integer form easy to miss, confirmed rather
        than assumed: "1e400" and the float literal 1e400 both become `inf` and
        were already refused, so only the bare integer form was broken."""
        self.assertEqual(json.loads("1e400"), float("inf"))
        for form in ("1e400", 1e400):
            with self.subTest(form=repr(form)):
                errors = {}
                self.assertIsNone(_coerce_float(form, "candidate.TZ", errors))
                self.assertEqual(errors["candidate.TZ"], "not a finite number")


class TestHugeIntegerLiteralOverHTTP(ServiceTestCase):
    """DEFECT 1, on the wire: each site below answered 500 before the fix.

    The literal is spliced into a raw body, because `json.dumps` of a Python int
    produces exactly the same bare digits a real client sends and routing it
    through the JSON encoder would hide that this is what arrives.
    """

    def _estimate_with(self, fragment: str) -> str:
        body = json.dumps({"test_cases": [case_body(i) for i in range(8)]})
        return body[:-1] + ", " + fragment + "}"

    def test_a_huge_lock_is_400_with_the_axis_named(self):
        response = self.post_raw(
            "/api/v2/estimate",
            self._estimate_with('"locks": {"TZ": %s}' % HUGE_INT_LITERAL),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json()["fields"]["locks.TZ"], "not a finite number"
        )

    def test_a_huge_tool_lock_nominal_is_400(self):
        response = self.post_raw(
            "/api/v2/estimate",
            self._estimate_with('"tool_lock": {"nominal": %s}' % HUGE_INT_LITERAL),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("tool_lock.nominal", response.get_json()["fields"])

    def test_a_huge_tool_lock_tolerance_is_400(self):
        response = self.post_raw(
            "/api/v2/estimate",
            self._estimate_with(
                '"tool_lock": {"nominal": 127.005, "tolerance": %s}' % HUGE_INT_LITERAL
            ),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("tool_lock.tolerance", response.get_json()["fields"])

    def test_a_huge_candidate_axis_is_400_on_adjust(self):
        body = json.dumps(
            {"test_cases": [case_body(i) for i in range(8)], "candidate": dict(TRUTH)}
        )
        raw = body.replace(
            '"TZ": %s' % json.dumps(TRUTH["TZ"]), '"TZ": %s' % HUGE_INT_LITERAL
        )
        response = self.post_raw("/api/v2/adjust", raw)
        self.assertEqual(response.status_code, 400)
        self.assertIn("candidate.TZ", response.get_json()["fields"])

    def test_a_huge_trial_reading_is_400_on_add(self):
        run_id = self.service.start_run({})["run_id"]
        body = json.dumps(trial_body()).replace(
            '"A1": 0.0', '"A1": %s' % HUGE_INT_LITERAL
        )
        response = self.post_raw(f"/api/v2/runs/{run_id}/trials", body)
        self.assertEqual(response.status_code, 400)
        self.assertIn("readings.A1", response.get_json()["fields"])

    def test_no_rejection_answers_500(self):
        """The whole point: a request refused for being out of range must not be
        reported to the operator as a server fault."""
        fragments = (
            '"locks": {"TZ": %s}' % HUGE_INT_LITERAL,
            '"tool_lock": {"nominal": %s}' % HUGE_INT_LITERAL,
            '"tool_lock": {"nominal": 127.005, "tolerance": %s}' % HUGE_INT_LITERAL,
        )
        for fragment in fragments:
            with self.subTest(fragment=fragment[:40]):
                response = self.post_raw(
                    "/api/v2/estimate", self._estimate_with(fragment)
                )
                self.assertNotEqual(response.status_code, 500)
                strict_json(response.get_data(as_text=True))


# -- 7. candidate and locks bypassed every bound and type check -------------- #


class TestCandidateAndLocksInheritTheTrialGuards(ServiceTestCase):
    """DEFECT 2: `_parse_candidate` and `_parse_locks` rolled their own coercion.

    They checked only NaN and the infinities, so they missed the two things the
    Trial path had always caught: the coordinate bound and bools.  1e308 was
    accepted and fed to the forward model, whose squares and sums overflow to
    inf; Flask 3.0 serialises that as bare `Infinity`, which JSON.parse rejects,
    so the browser lost the entire response to an HTTP 200.  And `float(True)`
    is 1.0, so `{"locks": {"TZ": true}}` silently pinned TZ at 1 mm.
    """

    def _adjust_payload(self, candidate):
        return {
            "test_cases": [case_body(i) for i in range(8)],
            "candidate": candidate,
        }

    def test_a_candidate_beyond_the_coordinate_limit_is_refused(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_candidate({"TZ": 1e308, "AY": 1e308, "AZ": 1e308})
        for name in ("TZ", "AY", "AZ"):
            self.assertIn(
                "outside plausible range", caught.exception.fields[f"candidate.{name}"]
            )

    def test_a_lock_beyond_the_coordinate_limit_is_refused(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_locks({"TZ": 1e308})
        self.assertIn("outside plausible range", caught.exception.fields["locks.TZ"])

    def test_the_bound_is_the_same_one_the_trial_path_uses(self):
        """Reused, not re-stated: a value just inside `_COORD_LIMIT` is accepted
        and one just outside is not, on both parsers."""
        inside = _COORD_LIMIT - 1.0
        outside = _COORD_LIMIT + 1.0
        self.assertEqual(
            self.service._parse_locks({"TZ": inside}).TZ, inside
        )
        with self.assertRaises(ValidationError):
            self.service._parse_locks({"TZ": outside})
        self.assertEqual(
            self.service._parse_candidate(
                {"TZ": inside, "AY": inside, "AZ": inside}
            )["TZ"],
            inside,
        )
        with self.assertRaises(ValidationError):
            self.service._parse_candidate(
                {"TZ": outside, "AY": inside, "AZ": inside}
            )

    def test_a_boolean_lock_is_refused_instead_of_locking_at_one(self):
        with self.assertRaises(ValidationError) as caught:
            self.service._parse_locks({"TZ": True})
        self.assertIn("locks.TZ", caught.exception.fields)

    def test_a_boolean_candidate_axis_is_refused(self):
        for value in (True, False):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError) as caught:
                    self.service._parse_candidate(
                        {"TZ": value, "AY": TRUTH["AY"], "AZ": TRUTH["AZ"]}
                    )
                self.assertIn("candidate.TZ", caught.exception.fields)

    def test_an_out_of_range_candidate_is_400_and_the_response_stays_parseable(self):
        """The consequence in the browser: before the fix this was a 200 whose
        body contained bare `Infinity` and could not be parsed at all."""
        response = self.client.post("/api/v2/adjust", json=self._adjust_payload(
            {"TZ": 1e308, "AY": 1e308, "AZ": 1e308}
        ))
        self.assertEqual(response.status_code, 400)
        raw = response.get_data(as_text=True)
        self.assertNotIn("Infinity", raw)
        strict_json(raw)

    def test_a_boolean_lock_is_400_over_http_and_locks_nothing(self):
        response = self.client.post(
            "/api/v2/estimate",
            json={"test_cases": [case_body(i) for i in range(8)], "locks": {"TZ": True}},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("locks.TZ", response.get_json()["fields"])

    def test_the_valid_paths_are_untouched(self):
        """The guards are only defensible if real input still works: floats,
        browser-sent strings, an empty box and an explicit null all behave as
        they did before."""
        self.assertEqual(
            list(self.service._parse_locks({"TZ": None, "AY": ""}).locked_names), []
        )
        self.assertAlmostEqual(self.service._parse_locks({"TZ": "607.681"}).TZ, 607.681)
        parsed = self.service._parse_candidate(
            {name: str(value) for name, value in TRUTH.items()}
        )
        self.assertAlmostEqual(parsed["AZ"], TRUTH["AZ"])
        response = self.client.post("/api/v2/adjust", json=self._adjust_payload(dict(TRUTH)))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(strict_json(response.get_data(as_text=True))["adjust"]["available"])


# -- 8. the summary formatter trusted data loaded from disk ------------------- #


class TestSummaryToleratesUntrustedStoredValues(ServiceTestCase):
    """DEFECT 3: `store._rehydrate` copies `derived`, `quality` and `notes` out of
    a run file verbatim with no type checking, so an older or hand-edited file
    could put a string where the `:+.4f` in `summarise` expects a number.  That
    raised `TypeError: bad operand type for abs()` and the run became an HTTP
    500 -- unopenable, with no way back to the data.  store.py is not ours to
    change, so the formatting site absorbs it.
    """

    def _run_with_stored(self, derived=None, quality=None):
        run_id = self.service.start_run({"machine_label": "hand edited"})["run_id"]
        self.service.add_trial(run_id, trial_body())
        record = self.service.store.get(run_id).trials[0]
        record.derived.update(derived or {})
        record.quality.update(quality or {})
        return run_id

    def test_a_non_numeric_centerline_does_not_raise(self):
        for bad in ("n/a", None, {}, [], True, "1e400"):
            with self.subTest(centerline=repr(bad)):
                run_id = self._run_with_stored(derived={"centerline": bad})
                payload = self.service.get_run(run_id)
                self.assertIsInstance(payload["summary"], str)

    def test_a_non_numeric_centerline_is_still_a_200(self):
        run_id = self._run_with_stored(derived={"centerline": "n/a"})
        response = self.client.get(f"/api/v2/runs/{run_id}")
        self.assertEqual(response.status_code, 200)
        strict_json(response.get_data(as_text=True))

    def test_the_placeholder_replaces_the_number_rather_than_inventing_one(self):
        """A fabricated 0.0000 would read as a perfect result; the summary has to
        say the value is missing."""
        run_id = self._run_with_stored(derived={"centerline": "n/a"})
        summary = self.service.get_run(run_id)["summary"]
        self.assertIn("unavailable", summary)
        self.assertNotIn("+0.0000", summary)

    def test_the_converged_wording_survives_it_too(self):
        """The `converged` branch reads `latest.derived['centerline']` directly,
        which is a second formatting site with the same exposure."""
        run_id = self._run_with_stored(
            derived={"centerline": "n/a"}, quality={"acceptable": True}
        )
        payload = self.service.get_run(run_id)
        self.assertTrue(payload["converged"])
        self.assertIn("unavailable", payload["summary"])

    def test_ranking_still_prefers_a_real_number_over_an_unreadable_one(self):
        """An unreadable round must sort last, not win `best` by comparing as
        zero."""
        run_id = self.service.start_run({})["run_id"]
        self.service.add_trial(run_id, trial_body())
        self.service.add_trial(run_id, trial_body())
        run = self.service.store.get(run_id)
        run.trials[0].derived["centerline"] = "n/a"
        run.trials[1].derived["centerline"] = 0.004
        self.assertEqual(self.service.summarise(run)["best"]["index"], 2)

    def test_a_good_run_still_reports_its_number(self):
        run_id = self.service.start_run({})["run_id"]
        self.service.add_trial(run_id, trial_body())
        summary = self.service.get_run(run_id)["summary"]
        self.assertNotIn("unavailable", summary)
        self.assertRegex(summary, r"[+-]\d+\.\d{4} mm")


class TestStoredGradeIsSanitisedInTheExport(ServiceTestCase):
    """DEFECT 3, second half: `grade` comes off disk unchecked as well, and the
    CSV writer sanitised only `label`.  A grade of `=cmd|' /C calc'!A0` in a
    hand-edited run file was written to the export as a live formula."""

    FORMULA = "=cmd|' /C calc'!A0"

    def _export_with_grade(self, grade):
        run_id = self.service.start_run({})["run_id"]
        self.service.add_trial(run_id, trial_body())
        self.service.store.get(run_id).trials[0].quality["grade"] = grade
        return self.service.export_csv(run_id)

    def test_a_formula_grade_is_prefixed(self):
        row = self._export_with_grade(self.FORMULA).splitlines()[1]
        self.assertIn("'" + self.FORMULA, row)

    def test_every_injection_prefix_is_covered(self):
        for grade in ("=1+1", "+1", "-1+1", "@SUM(A1)"):
            with self.subTest(grade=grade):
                row = self._export_with_grade(grade).splitlines()[1]
                self.assertIn("'" + grade, row)

    def test_a_normal_grade_is_written_unchanged(self):
        row = self._export_with_grade("good").splitlines()[1]
        self.assertIn("good", row)
        self.assertNotIn("'good", row)

    def test_the_export_reuses_the_existing_sanitiser(self):
        """One implementation, so label and grade can never drift apart."""
        self.assertEqual(
            self.service._sanitize_csv_field(self.FORMULA), "'" + self.FORMULA
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
