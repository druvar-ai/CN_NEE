# NEE 2.0 — Current Architecture Inventory

```mermaid
flowchart LR
    UI["React 18 + TypeScript + Vite\n10 Lazy-Loaded Views · React Flow v12 · Recharts\n+ AI Optimization Copilot + HistoryEvidence"]
    API["FastAPI REST API (/api/*)\ntopology · analysis · simulation\noptimization · experiments · agent"]
    EX["BoundedJobExecutor\n(max_workers=2, max_queue=8)\nCancel · Shutdown · Recovery"]
    AG["Autonomous Agent (backend/app/services/agent/)\norchestrator · diagnosis · planner · strategy_selector\nadaptive_controller · budget_tracker · history\ntool_registry · result_validator · report_generator"]
    CORE["Deterministic Engines\nTopologyManager · NetworkAnalyzer · SimulationEngine\nFailureEngine · FitnessEngine · EvolutionEngine\nRecommendationEngine"]
    DB[("SQLite (SQLAlchemy 2.0 WAL + FK ON)\n14 Tables: core + comparison_jobs + agent_*")]
    UI -->|REST JSON| API
    API --> EX
    EX --> AG
    EX --> CORE
    AG --> CORE
    AG --> DB
    CORE --> DB
```

## Database Tables (14 ORM Models)
- Core (9): `topologies`, `nodes`, `links`, `traffic_demands`, `failure_scenarios`, `optimization_jobs`, `optimization_results`, `experiments`, `experiment_metrics`.
- Phase 2 (1): `comparison_jobs`.
- Phase 3 (4): `agent_runs`, `agent_steps`, `agent_attempts`, `agent_results` (Phase 4 stores `plan.history` in JSON — no migration needed).

## Frontend Views (10 Lazy-Loaded Pages)
1. `OverviewPage.tsx` (240 lines)
2. `CopilotPage.tsx` (641 lines) + `HistoryEvidence.tsx` (75 lines)
3. `DesignerPage.tsx` (728 lines)
4. `AnalysisPage.tsx` (214 lines)
5. `SimulationPage.tsx` (370 lines)
6. `FailureLabPage.tsx` (350 lines)
7. `EvolutionPage.tsx` (491 lines)
8. `ComparisonPage.tsx` (473 lines)
9. `HistoryPage.tsx` (147 lines)
10. `SettingsPage.tsx` (85 lines)
