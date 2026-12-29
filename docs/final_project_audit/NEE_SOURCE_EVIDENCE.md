# NEE Source Evidence

Exact file paths, line ranges, and excerpts supporting major audit findings. No secrets or unrelated files included.

## 1. Subtle Bug: `rng.shuffle(ops)` Decouples Mutation Weights
- **File**: `backend/app/services/evolution_engine.py#L203-L212`
```python
    def mutate_random(
        cls,
        topo: InMemoryTopology,
        rng: random.Random,
        constraints: OptimizationConstraints,
        preferred_upgrade_links: Optional[List[str]] = None,
    ) -> InMemoryTopology:
        ops = ["add_link", "add_redundancy", "increase_capacity", "decrease_capacity", "rewire_link", "remove_link"]
        weights = [0.22, 0.25, 0.22, 0.11, 0.12, 0.08]
        rng.shuffle(ops)
        for op in rng.choices(ops, weights=weights, k=4):
```
**Finding**: `ops` is shuffled in-place while `weights` remains fixed, randomly reassigning the intended probabilities (`0.22, 0.25, 0.22, 0.11, 0.12, 0.08`) to arbitrary operators on every call.

## 2. Hard Constraints Separated from Weighted Soft Objectives
- **File**: `backend/app/services/fitness_engine.py#L195-L202`
```python
        weighted_fitness = _clamp01(
            w.performance * performance_score
            + w.resilience * resilience_score
            + w.reliability * reliability_score
            + w.bandwidth_efficiency * bw_eff_score
            + w.cost_efficiency * cost_eff_score
        )

        # Strictly penalize infeasible candidates so feasible designs always rank higher
        if not feasible:
            weighted_fitness = round(max(0.0, weighted_fitness * 0.35 - 0.05 * len(violations)), 4)
```
- **Ranking key** (`backend/app/services/evolution_engine.py#L467-L470`):
```python
    def _rank_key(cls, outcome: EvaluationOutcome) -> Tuple[int, float]:
        # Feasible candidates strictly outrank infeasible ones
        return (1 if outcome.scores.feasible else 0, outcome.scores.weighted_fitness)
```

## 3. Unused NSGA-II Pareto Extension Point
- **File**: `backend/app/services/fitness_engine.py#L229-L236`
```python
def nsga2_pareto_ranks(outcomes: List[EvaluationOutcome]) -> List[List[int]]:
    """Extension point for NSGA-II multi-objective Pareto optimization.

    Ranks feasible candidates using fast non-dominated sorting across the 5 normalized
    objectives: (performance, resilience, reliability, bandwidth_efficiency, cost_efficiency).
    Returns a list of Pareto fronts (each front is a list of indices into `outcomes`).
    """
```
**Finding**: Defined and clean, but zero callers exist in `backend/app/`.

## 4. Background Job Threading (No Queue / No Concurrency Cap)
- **File**: `backend/app/api/optimization_routes.py#L254-L260`
```python
    bind_engine = db.get_bind()
    worker = threading.Thread(
        target=_run_job_in_background,
        args=(job.id, payload.topology_id, payload.model_dump(mode="json"), bind_engine),
        daemon=True,
    )
    worker.start()
```

## 5. Synchronous Comparison Endpoint
- **File**: `backend/app/api/optimization_routes.py#L294-L302`
```python
@router.post("/compare", response_model=BenchmarkComparisonReport)
def compare_optimization_methods(payload: BenchmarkComparisonRequest, db: Session = Depends(get_db)):
    try:
        topo = TopologyManager.get_topology(db, payload.topology_id)
    except TopologyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    mem_topo = TopologyManager.to_in_memory(topo)
    return EvolutionEngine.run_benchmark_comparison(mem_topo, payload)
```

## 6. Deterministic Rule-Based Recommendation Engine (Not LLM/ML)
- **File**: `backend/app/services/recommendation_engine.py#L10-L18`
```python
class RecommendationEngine:
    """Generates evidence-backed topology recommendations by comparing initial vs optimized states."""

    @staticmethod
    def generate(
        initial: EvaluationOutcome,
        optimized: EvaluationOutcome,
    ) -> List[RecommendationItem]:
```

## 7. Security Posture: CORS + No Authentication
- **File**: `backend/app/main.py#L46-L52`
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
```
**Finding**: Zero authentication/authorization dependencies on any route; safe only for localhost academic demonstration.

## 8. `start.bat` Python Launcher Fallback
- **File**: `start.bat#L36-L42`
```bat
    py -3.12 -m venv backend\.venv 2>nul
    if errorlevel 1 (
        python -m venv backend\.venv
    )
```
**Finding**: On this audit host, `py -3.12` fails (`No suitable Python runtime found`) even though `Astral/CPython3.12.14` exists, causing fallback to `Python 3.14.0`, which may fail to build pinned wheels (`numpy==2.2.1`, `pandas==2.2.3`).
