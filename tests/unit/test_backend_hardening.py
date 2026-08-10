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
from src.calibration.models import ValidationError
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
