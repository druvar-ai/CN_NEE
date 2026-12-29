# NEE 2.0 Phase 3 — Agent Architecture

```mermaid
flowchart TD
    UI["AI Optimization Copilot (CopilotPage.tsx)\nSingle-Command UI"] -->|POST /api/agent/runs| API["agent_routes.py\n(202 Accepted)"]
    API -->|Snapshot + Fingerprint| DB[("SQLite\nagent_runs / steps / attempts / results")]
    API -->|submit run_id, 'agent'| EX["BoundedJobExecutor\n(max_workers=2, max_queue=8)"]
    EX -->|Direct Worker Call (No Nested Submit)| ORCH["AgentOrchestrator"]
    ORCH --> DIAG["NetworkDiagnoser"]
    ORCH --> PLAN["AgentPlanner"]
    ORCH --> SEL["StrategySelector"]
    ORCH --> CTRL["AdaptiveController"]
    ORCH --> BT["AgentBudgetTracker"]
    ORCH --> TR["AgentToolRegistry"]
    ORCH --> VAL["ResultValidator"]
    ORCH --> REP["ReportGenerator"]
    TR --> ENG["NetworkAnalyzer · SimulationEngine · FailureEngine\nFitnessEngine · EvolutionEngine · RecommendationEngine"]
    ORCH -->|Persist States/Events/Attempts/Result| DB
```

## Explicit 17-State Machine (`decision_trace.py`)

`PENDING` → `VALIDATING_INPUT` → `ANALYZING` → `DIAGNOSING` → `PLANNING` → `SELECTING_STRATEGY` → `CONFIGURING` → `OPTIMIZING` → `EVALUATING` → `ADAPTING` → (`SELECTING_STRATEGY` loop OR `VALIDATING_RESULT`) → `EXPLAINING` → `GENERATING_REPORT` → `COMPLETED` | `NO_FEASIBLE_SOLUTION_FOUND` | `CANCELLED` | `FAILED`.

All transitions are validated against `ALLOWED_TRANSITIONS`; illegal transitions raise `InvalidStateTransitionError`.

## Modules (`backend/app/services/agent/`)

| Module | Responsibility |
| :--- | :--- |
| `orchestrator.py` | Explicit state machine execution inside allocated `BoundedJobExecutor` worker |
| `decision_trace.py` | Allowed transition graph + `DecisionTracer` event recorder |
| `budget_tracker.py` | Central global budget, baseline, reserved validation, cache hits, time limit |
| `tool_registry.py` | Safe typed timed wrapper over existing NEE computational engines |
| `diagnosis.py` | Structured threshold-documented findings from real metrics |
| `strategy_selector.py` | Deterministic explainable scoring (`greedy` vs `genetic_algorithm`) + SHA-256 seed derivation |
| `planner.py` | Topology- and diagnosis-specific execution plan and budget split |
| `adaptive_controller.py` | Post-attempt decision logic (accept, switch, retry, stop) |
| `result_validator.py` | Independent recomputation of structure, constraints, fitness, and snapshot immutability |
| `report_generator.py` | Offline deterministic JSON & Markdown report builder |
