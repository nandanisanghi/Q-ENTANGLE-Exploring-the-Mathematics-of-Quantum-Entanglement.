"""In-process background job manager (thread pool) with cancellation and timeouts.

Kept deliberately simple (modular monolith): one process, a bounded thread pool,
cooperative cancellation via ``threading.Event``. Job state is persisted in the
database by the caller, so a restart marks orphaned jobs as ``interrupted``.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

log = logging.getLogger("qentangle.jobs")


class JobManager:
    def __init__(self, workers: int = 2) -> None:
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="qe-job")
        self._cancel: dict[str, threading.Event] = {}
        self._futures: dict[str, Future] = {}
        self._deadline: dict[str, float] = {}
        self._lock = threading.Lock()

    def submit(self, job_id: str, fn: Callable[[Callable[[], bool]], None], timeout_seconds: float) -> None:
        ev = threading.Event()
        with self._lock:
            self._cancel[job_id] = ev
            self._deadline[job_id] = time.time() + timeout_seconds

        def should_stop() -> bool:
            return ev.is_set() or time.time() > self._deadline.get(job_id, float("inf"))

        def run() -> None:
            try:
                fn(should_stop)
            except Exception:  # pragma: no cover - fn handles its own errors
                log.exception("job %s crashed", job_id)
            finally:
                with self._lock:
                    self._cancel.pop(job_id, None)
                    self._deadline.pop(job_id, None)

        self._futures[job_id] = self._pool.submit(run)

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            ev = self._cancel.get(job_id)
        if ev is None:
            return False
        ev.set()
        return True

    def timed_out(self, job_id: str) -> bool:
        return time.time() > self._deadline.get(job_id, float("inf"))

    def is_active(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._cancel

    def wait(self, job_id: str, timeout: float | None = None) -> None:
        f = self._futures.get(job_id)
        if f is not None:
            f.result(timeout=timeout)


_manager: JobManager | None = None


def manager() -> JobManager:
    global _manager
    if _manager is None:
        from app.services.settings_service import effective_settings

        _manager = JobManager(int(effective_settings()["worker_threads"]))
    return _manager
