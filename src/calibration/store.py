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

import errno
import json
import logging
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.calibration.models import CalibrationRun, TrialRecord, ValidationError

__all__ = ["RunStore", "new_run_id"]

log = logging.getLogger(__name__)


def new_run_id() -> str:
    """Sortable, collision-proof run id: timestamp for humans, uuid for safety."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"run-{stamp}-{uuid.uuid4().hex[:6]}"


class RunStore:
    """In-memory run registry with optional write-through JSON persistence.

    `capacity` bounds MEMORY only: the oldest run is evicted from the cache once
    the limit is hit, and a run reloaded from disk is subject to the same bound,
    so a long-lived server's resident set cannot grow without end.

    It deliberately does NOT bound DISK.  Eviction leaves the JSON file in place
    and `get` reloads it on demand, so an operator can still open a calibration
    recorded weeks ago; deleting a finished calibration record to satisfy a cache
    limit would be a worse failure than the disk cost of keeping it.  The
    consequence is that the run directory grows without limit and is the
    deployment's responsibility to age out -- on Vercel it is /tmp and vanishes
    with the instance, and `delete` removes a run's file when an operator asks.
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
            # Caching a reloaded run must respect the same bound as creating one,
            # or repeatedly opening old runs walks the cache past `capacity`.
            self._evict_if_needed()
        return restored

    def save(self, run: CalibrationRun) -> None:
        with self._lock:
            self._runs[run.run_id] = run
        self._persist(run)

    def append_trial(self, run: CalibrationRun, record: TrialRecord) -> TrialRecord:
        """Number a trial and append it under one lock.

        The caller must NOT set `record.index`; this method assigns it.  Reading
        `next_index()` in the service and appending afterwards left a window in
        which two concurrent adds to the same run were handed the same number,
        and `_position_of` returns the first match -- so a later edit or delete
        would have silently hit the wrong round.  Allocating and appending here
        closes the window, because this store already owns the lock that every
        other mutation goes through.
        """
        with self._lock:
            self._runs[run.run_id] = run
            record.index = run.next_index()
            run.add(record)
            # Hold the store lock through _persist so a concurrent append cannot
            # interleave between add() and the write: otherwise the file could
            # be persisted from a snapshot missing that trial, and a later
            # reload would lose it.  _persist does not acquire self._lock (it
            # uses only file-system atomic rename via mkstemp+replace), so this
            # does not deadlock; it only blocks other threads briefly on I/O.
            self._persist(run)
        return record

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
        # truncated run file behind.  The temp name must be unique per WRITE, not
        # per run: two threads saving the same run once shared one `<path>.tmp`,
        # and whichever lost the race found its file already renamed away and
        # failed with ENOENT.  mkstemp in the destination directory keeps the
        # rename on one filesystem, which is what makes os.replace atomic.
        directory = os.path.dirname(path)
        temp = None
        try:
            handle_fd, temp = tempfile.mkstemp(
                dir=directory, prefix=f"{os.path.basename(path)}.", suffix=".tmp"
            )
            with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(temp, path)
            temp = None
        except OSError as exc:
            # A read-only filesystem must not turn a successful calculation into
            # an HTTP 500.  The run stays in memory and the request succeeds.
            log.warning("could not persist run %s: %s", run.run_id, exc)
            # Only give up on the directory for errors that mean it is genuinely
            # unusable -- read-only mount, no permission, or the directory itself
            # gone.  A transient failure (a lost rename race, a full disk, too
            # many open files) used to disable persistence for the life of the
            # process, so one collision silently stopped recording every later
            # run.  Those get retried on the next save instead.
            if exc.errno in (errno.EROFS, errno.EACCES, errno.EPERM) or (
                exc.errno == errno.ENOENT and not os.path.isdir(directory)
            ):
                log.warning(
                    "run persistence disabled: %s is unusable (%s). "
                    "Runs will be kept in memory only.",
                    directory,
                    exc,
                )
                self._directory = None
        finally:
            if temp is not None and os.path.exists(temp):
                try:
                    os.remove(temp)
                except OSError:
                    pass  # Nothing useful to do; the run is safe in memory.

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
        """Drop the oldest cached runs.  Their files are left on disk on purpose;
        see the class docstring.  Callers must already hold the lock."""
        if len(self._runs) <= self._capacity:
            return
        oldest = sorted(self._runs.values(), key=lambda run: run.created_at)
        for run in oldest[: len(self._runs) - self._capacity]:
            self._runs.pop(run.run_id, None)
