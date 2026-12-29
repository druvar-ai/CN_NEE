"""Bounded single-process background job executor for NEE.

Provides thread-safe bounded concurrency, a bounded pending queue, cooperative
cancellation for queued and running jobs, graceful shutdown, and startup
recovery for interrupted jobs. Designed for reuse by optimization jobs,
multi-method benchmark comparisons, and the future Phase 3 AgentOrchestrator.

Single-process limitation:
    Queue state lives in-memory for the active Uvicorn/FastAPI process. On
    process restart, interrupted ``pending``/``running`` rows in SQLite are
    explicitly marked ``failed`` by ``recover_interrupted_jobs`` so they are
    never falsely reported as completed.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import threading
from typing import Callable, Deque, Dict, Optional

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class JobQueueFullError(RuntimeError):
    """Raised when both worker slots and the pending queue are at capacity."""


class JobExecutorShutdownError(RuntimeError):
    """Raised when attempting to submit a job while the executor is shutting down."""


JobTaskFn = Callable[[Callable[[], bool]], None]
CancelCallbackFn = Callable[[str], None]


@dataclass
class _ManagedJob:
    job_id: str
    job_kind: str
    task_fn: JobTaskFn
    on_queued_cancel: Optional[CancelCallbackFn] = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    state: str = "queued"  # queued, running, finished, cancelled


class BoundedJobExecutor:
    """Thread-safe bounded executor with explicit queue limit and cancellation."""

    def __init__(self, max_workers: int = 2, max_queue_size: int = 8) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be >= 1")
        if max_queue_size < 0:
            raise ValueError("max_queue_size must be >= 0")

        self.max_workers = max_workers
        self.max_queue_size = max_queue_size

        self._lock = threading.Lock()
        self._queue: Deque[_ManagedJob] = deque()
        self._jobs: Dict[str, _ManagedJob] = {}
        self._active_workers: Dict[str, threading.Thread] = {}
        self._shutting_down = False

    def submit(
        self,
        job_id: str,
        job_kind: str,
        task_fn: JobTaskFn,
        on_queued_cancel: Optional[CancelCallbackFn] = None,
    ) -> str:
        """Submit a job for immediate execution or bounded queueing.

        Returns ``"running"`` if started immediately or ``"queued"`` if waiting
        in the pending queue.
        """
        with self._lock:
            if self._shutting_down:
                raise JobExecutorShutdownError("Job executor is shutting down; new jobs are rejected.")

            if len(self._active_workers) < self.max_workers:
                managed = _ManagedJob(
                    job_id=job_id,
                    job_kind=job_kind,
                    task_fn=task_fn,
                    on_queued_cancel=on_queued_cancel,
                    state="running",
                )
                self._jobs[job_id] = managed
                self._start_worker_locked(managed)
                return "running"

            if len(self._queue) >= self.max_queue_size:
                raise JobQueueFullError(
                    f"Execution capacity exhausted: {len(self._active_workers)}/{self.max_workers} "
                    f"running and {len(self._queue)}/{self.max_queue_size} queued."
                )

            managed = _ManagedJob(
                job_id=job_id,
                job_kind=job_kind,
                task_fn=task_fn,
                on_queued_cancel=on_queued_cancel,
                state="queued",
            )
            self._jobs[job_id] = managed
            self._queue.append(managed)
            return "queued"

    def _start_worker_locked(self, managed: _ManagedJob) -> None:
        thread = threading.Thread(
            target=self._run_worker,
            args=(managed,),
            name=f"nee-job-{managed.job_kind}-{managed.job_id[:8]}",
            daemon=True,
        )
        self._active_workers[managed.job_id] = thread
        thread.start()

    def _run_worker(self, managed: _ManagedJob) -> None:
        try:
            if managed.cancel_event.is_set():
                return
            managed.task_fn(managed.cancel_event.is_set)
        except Exception:
            logger.exception("Unhandled exception inside job worker %s (%s)", managed.job_id, managed.job_kind)
        finally:
            with self._lock:
                if managed.state == "running":
                    managed.state = "finished"
                self._active_workers.pop(managed.job_id, None)
                self._jobs.pop(managed.job_id, None)
                self._dispatch_next_locked()

    def _dispatch_next_locked(self) -> None:
        while not self._shutting_down and len(self._active_workers) < self.max_workers and self._queue:
            next_job = self._queue.popleft()
            if next_job.cancel_event.is_set() or next_job.state == "cancelled":
                self._jobs.pop(next_job.job_id, None)
                continue
            next_job.state = "running"
            self._start_worker_locked(next_job)

    def cancel(self, job_id: str, reason: str = "Cancelled by user.") -> Optional[str]:
        """Request cancellation of a queued or running job.

        Returns:
            ``"cancelled_queued"`` if removed before execution started,
            ``"cancel_requested"`` if currently running and signaled to stop,
            or ``None`` if not managed (already finished or unknown).
        """
        queued_cb: Optional[CancelCallbackFn] = None
        with self._lock:
            managed = self._jobs.get(job_id)
            if not managed:
                return None
            managed.cancel_event.set()
            if managed.state == "queued":
                managed.state = "cancelled"
                try:
                    self._queue.remove(managed)
                except ValueError:
                    pass
                self._jobs.pop(job_id, None)
                queued_cb = managed.on_queued_cancel
                outcome = "cancelled_queued"
            elif managed.state == "running":
                outcome = "cancel_requested"
            else:
                return None

        if queued_cb is not None:
            try:
                queued_cb(reason)
            except Exception:
                logger.exception("Error in on_queued_cancel callback for job %s", job_id)
        return outcome

    def is_cancel_requested(self, job_id: str) -> bool:
        with self._lock:
            managed = self._jobs.get(job_id)
            return bool(managed and managed.cancel_event.is_set())

    def stats(self) -> dict:
        with self._lock:
            return {
                "max_workers": self.max_workers,
                "max_queue_size": self.max_queue_size,
                "running_jobs": len(self._active_workers),
                "queued_jobs": len(self._queue),
                "shutting_down": self._shutting_down,
                "running_job_ids": sorted(self._active_workers.keys()),
                "queued_job_ids": [j.job_id for j in self._queue],
            }

    def shutdown(self, timeout_seconds: float = 5.0) -> None:
        """Cancel queued/running jobs and wait up to ``timeout_seconds`` for workers."""
        queued_callbacks: list[tuple[str, CancelCallbackFn]] = []
        with self._lock:
            self._shutting_down = True
            while self._queue:
                j = self._queue.popleft()
                j.cancel_event.set()
                j.state = "cancelled"
                self._jobs.pop(j.job_id, None)
                if j.on_queued_cancel is not None:
                    queued_callbacks.append((j.job_id, j.on_queued_cancel))
            for j in list(self._jobs.values()):
                j.cancel_event.set()
            threads = list(self._active_workers.values())

        for jid, cb in queued_callbacks:
            try:
                cb("Cancelled due to server shutdown.")
            except Exception:
                logger.exception("Error cancelling queued job %s during shutdown", jid)

        deadline = threading.Event()
        remaining = max(0.0, timeout_seconds)
        import time

        end = time.monotonic() + remaining
        for t in threads:
            wait_for = max(0.0, end - time.monotonic())
            t.join(timeout=wait_for)
        del deadline

    def reset_for_accepting_jobs(self) -> None:
        """Re-enable accepting jobs (used by FastAPI lifespan restarts / tests)."""
        with self._lock:
            self._shutting_down = False


_executor_singleton: Optional[BoundedJobExecutor] = None
_singleton_lock = threading.Lock()


def get_job_executor() -> BoundedJobExecutor:
    """Return the process-wide bounded job executor configured from settings."""
    global _executor_singleton
    with _singleton_lock:
        if _executor_singleton is None:
            from app.config import get_settings

            s = get_settings()
            _executor_singleton = BoundedJobExecutor(
                max_workers=s.max_concurrent_jobs,
                max_queue_size=s.max_queued_jobs,
            )
        return _executor_singleton


def recover_interrupted_jobs(db) -> dict:
    """Mark leftover ``pending``/``running`` jobs from prior crashes as ``failed``.

    Never marks interrupted jobs as ``completed``.
    """
    from app.models.agent import AgentRunModel
    from app.models.experiment import ComparisonJobModel, OptimizationJobModel

    now = _utcnow()
    opt_recovered = 0
    cmp_recovered = 0
    agent_recovered = 0

    for job in (
        db.query(OptimizationJobModel)
        .filter(OptimizationJobModel.status.in_(["pending", "running"]))
        .all()
    ):
        job.status = "failed"
        job.error_message = "Interrupted by server restart before completion."
        job.completed_at = now
        opt_recovered += 1

    for cjob in (
        db.query(ComparisonJobModel)
        .filter(ComparisonJobModel.status.in_(["pending", "running"]))
        .all()
    ):
        cjob.status = "failed"
        cjob.error_message = "Interrupted by server restart before completion."
        cjob.completed_at = now
        cmp_recovered += 1

    active_agent_states = [
        "PENDING",
        "VALIDATING_INPUT",
        "ANALYZING",
        "DIAGNOSING",
        "PLANNING",
        "SELECTING_STRATEGY",
        "CONFIGURING",
        "OPTIMIZING",
        "EVALUATING",
        "ADAPTING",
        "VALIDATING_RESULT",
        "EXPLAINING",
        "GENERATING_REPORT",
    ]
    for arun in db.query(AgentRunModel).filter(AgentRunModel.status.in_(active_agent_states)).all():
        arun.status = "FAILED"
        arun.current_stage = "FAILED"
        arun.outcome = "failed"
        arun.error_message = "Interrupted by server restart before completion."
        arun.termination_reason = "Interrupted by server restart before completion."
        arun.completed_at = now
        agent_recovered += 1

    if opt_recovered or cmp_recovered or agent_recovered:
        db.commit()
        logger.warning(
            "Recovered interrupted jobs on startup: %d optimization, %d comparison, %d agent.",
            opt_recovered,
            cmp_recovered,
            agent_recovered,
        )

    return {
        "optimization_jobs_recovered": opt_recovered,
        "comparison_jobs_recovered": cmp_recovered,
        "agent_runs_recovered": agent_recovered,
    }
