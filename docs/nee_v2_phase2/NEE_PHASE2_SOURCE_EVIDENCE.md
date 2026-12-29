# NEE 2.0 Phase 2 — Source Evidence

## 1. Fixed Mutation Operator-to-Weight Mapping
- **File**: `backend/app/services/evolution_engine.py`
```python
    MUTATION_OPERATORS: Tuple[Tuple[str, float], ...] = (
        ("add_link", 0.22),
        ("add_redundancy", 0.25),
        ("increase_capacity", 0.22),
        ("decrease_capacity", 0.11),
        ("rewire_link", 0.12),
        ("remove_link", 0.08),
    )

    @classmethod
    def select_mutation_order(cls, rng: random.Random, k: int = 4) -> List[str]:
        """Select ``k`` mutation operators while preserving exact operator-to-weight mapping."""
        ops = [name for name, _ in cls.MUTATION_OPERATORS]
        weights = [w for _, w in cls.MUTATION_OPERATORS]
        return rng.choices(ops, weights=weights, k=k)
```

## 2. Bounded Progress Callback Denominator
- **File**: `backend/app/services/evolution_engine.py`
```python
            if progress_cb:
                effective_total = max(req.generations, gen) if max_evaluations is not None else req.generations
                progress_cb(gen, effective_total, history)
```

## 3. Reusable Bounded Job Executor
- **File**: `backend/app/services/job_executor.py`
  - `BoundedJobExecutor(max_workers=2, max_queue_size=8)`
  - Raises `JobQueueFullError` (mapped to HTTP `429`) when workers + queue are full.
  - Raises `JobExecutorShutdownError` (mapped to HTTP `503`) during shutdown.
  - `recover_interrupted_jobs(db)` marks leftover `pending`/`running` rows as `failed`.

## 4. Non-Blocking Comparison & Guarded Sync Endpoint
- **File**: `backend/app/api/optimization_routes.py`
  - `POST /api/optimization/compare/jobs` (`202 Accepted`)
  - `GET /api/optimization/compare/jobs/{job_id}` (with `db.expire_all()`)
  - `POST /api/optimization/compare/jobs/{job_id}/cancel`
  - `POST /api/optimization/compare` guarded by `max_sync_compare_budget=120` and `max_sync_compare_repeats=3`.

## 5. Strict Python 3.12 Discovery
- **File**: `start.bat`
  - Checks: existing valid `backend\.venv` → `NEE_PYTHON_EXE` → `py -3.12` → `uv python find 3.12` → `python` on `PATH` (only if `3.12.x`). Never silently falls back to `3.13`/`3.14`.
