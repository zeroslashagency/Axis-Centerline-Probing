"""
Run storage.

The previous implementation kept sessions in bare module-level dicts keyed by a
second-resolution timestamp, so two runs started in the same second overwrote
each other and every run was lost on server restart.  This store fixes both:
collision-proof ids, and optional JSON persistence to disk.

Thread safety matters because Flask's development server handles requests on
separate threads; two operators (or one operator and a test harness) hitting the
API concurrently would otherwise corrupt the trial list mid-append.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.calibration.models import CalibrationRun, ValidationError

__all__ = ["RunStore", "new_run_id"]

log = logging.getLogger(__name__)


def new_run_id() -> str:
    """Sortable, collision-proof run id: timestamp for humans, uuid for safety."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"run-{stamp}-{uuid.uuid4().hex[:6]}"


class RunStore:
    """In-memory run registry with optional write-through JSON persistence.

    `capacity` bounds memory: the oldest run is evicted once the limit is hit,
    so a long-lived server cannot grow without end.  Persisted runs stay on
    disk after eviction and are reloaded on demand.
    """

    def __init__(self, directory: Optional[str] = None, capacity: int = 200):
        self._runs: Dict[str, CalibrationRun] = {}
        self._lock = threading.RLock()
        self._directory = directory
        self._capacity = capacity
        if directory:
            # Serverless platforms mount the deployment read-only, so creating
            # the directory can fail.  Losing persistence is acceptable there --
            # refusing to start is not, because the estimator itself is stateless
            # and works perfectly without it.
            try:
                os.makedirs(directory, exist_ok=True)
            except OSError as exc:
                log.warning(
                    "run persistence disabled: cannot create %s (%s). "
                    "Runs will be kept in memory only.",
                    directory,
                    exc,
                )
                self._directory = None

    # -- lifecycle ---------------------------------------------------------- #

    def create(self, machine_label: str = "", rotary_axis: str = "A") -> CalibrationRun:
        run = CalibrationRun(
            run_id=new_run_id(),
            machine_label=machine_label,
            rotary_axis=rotary_axis,
        )
        with self._lock:
            self._runs[run.run_id] = run
            self._evict_if_needed()
        self._persist(run)
        return run

    def get(self, run_id: str) -> CalibrationRun:
        with self._lock:
            run = self._runs.get(run_id)
            if run is not None:
                return run

        restored = self._load(run_id)
        if restored is None:
            raise ValidationError(
                f"unknown run: {run_id}",
                {"run_id": "not found -- start a new run"},
                not_found=True,
            )
        with self._lock:
            self._runs[restored.run_id] = restored
        return restored

    def save(self, run: CalibrationRun) -> None:
        with self._lock:
            self._runs[run.run_id] = run
        self._persist(run)

    def delete(self, run_id: str) -> None:
        with self._lock:
            self._runs.pop(run_id, None)
        path = self._path_for(run_id)
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError as exc:
                log.warning("could not remove run file %s: %s", path, exc)

    def list_runs(self) -> List[Dict[str, object]]:
        """Summaries only -- a full trial dump per run would be wasteful."""
        with self._lock:
            runs = list(self._runs.values())
        runs.sort(key=lambda run: run.created_at, reverse=True)
        return [
            {
                "run_id": run.run_id,
                "machine_label": run.machine_label,
                "rotary_axis": run.rotary_axis,
                "trial_count": run.count,
                "created_at": run.created_at,
                "updated_at": run.updated_at,
            }
            for run in runs
        ]

    # -- persistence -------------------------------------------------------- #

    def _path_for(self, run_id: str) -> Optional[str]:
        if not self._directory:
            return None
        # Guard against traversal: a run id arrives from the URL path.
        safe = os.path.basename(run_id)
        if not safe or safe in (".", ".."):
            return None
        return os.path.join(self._directory, f"{safe}.json")

    def _persist(self, run: CalibrationRun) -> None:
        path = self._path_for(run.run_id)
        if not path:
            return
        payload = json.dumps(run.to_dict(), indent=2)
        # Write to a temp file then rename, so a crash mid-write cannot leave a
        # truncated run file behind.
        temp = f"{path}.tmp"
        try:
            with open(temp, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(temp, path)
        except OSError as exc:
            # A read-only filesystem must not turn a successful calculation into
            # an HTTP 500.  The run stays in memory and the request succeeds.
            log.warning("could not persist run %s: %s", run.run_id, exc)
            self._directory = None

    def _load(self, run_id: str) -> Optional[CalibrationRun]:
        path = self._path_for(run_id)
        if not path or not os.path.exists(path):
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return None
        return self._rehydrate(raw)

    @staticmethod
    def _rehydrate(raw: Dict[str, object]) -> Optional[CalibrationRun]:
        """Rebuild a run from persisted JSON.

        Imported here to keep the module import graph shallow; the service layer
        owns evaluation, so a reloaded run re-derives nothing and simply trusts
        the stored derived values.
        """
        from src.calibration.models import Trial, TrialRecord

        run_id = raw.get("run_id")
        if not isinstance(run_id, str):
            return None

        run = CalibrationRun(
            run_id=run_id,
            machine_label=str(raw.get("machine_label") or ""),
            rotary_axis=str(raw.get("rotary_axis") or "A"),
            created_at=str(raw.get("created_at") or ""),
            updated_at=str(raw.get("updated_at") or ""),
        )

        trials = raw.get("trials")
        if isinstance(trials, list):
            for entry in trials:
                if not isinstance(entry, dict):
                    continue
                try:
                    trial = Trial.from_payload(entry)
                except ValidationError:
                    continue
                index = entry.get("index")
                run.trials.append(
                    TrialRecord(
                        index=int(index) if isinstance(index, (int, float)) else run.next_index(),
                        trial=trial,
                        derived=entry.get("derived") or {},
                        quality=entry.get("quality") or {},
                        notes=entry.get("notes") or [],
                        recorded_at=str(entry.get("recorded_at") or ""),
                    )
                )
        return run

    def _evict_if_needed(self) -> None:
        if len(self._runs) <= self._capacity:
            return
        oldest = sorted(self._runs.values(), key=lambda run: run.created_at)
        for run in oldest[: len(self._runs) - self._capacity]:
            self._runs.pop(run.run_id, None)
