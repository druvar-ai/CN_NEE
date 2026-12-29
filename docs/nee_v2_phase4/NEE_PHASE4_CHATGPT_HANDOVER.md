# Phase 4 handover — offline learning from prior experiments

NEE uses deterministic case-based learning. Past outcomes can change the opening method and allocation of fitness calls between attempts. There is no training service, network request, model file or extra optimization run hidden in planning. This phase leaves topology mutations, fitness, validation and the infrastructure ceiling under the existing engines' control.

## User workflow

Open **AI Optimization Copilot**. The **Automatic** setting uses local experience by default. **Use local experiment history** can be turned off to reproduce the Phase 3.5 planning rules. A locked method overrides historical adjustment on every attempt. Turning off history disables reading evidence for the current decision. Completed runs still enter the local database and can be controls in later experiments.

For a small demonstration on a fresh database, select Small Campus Network, Balanced, 90 evaluations and one attempt. Run Greedy and Genetic algorithm separately at seed 41 and repeat at seed 42. Choose Automatic and seed 44. Inspect **Local experiment evidence** and compare against the same run with history off. For allocation adaptation use 60 calls and three attempts, then run Automatic with seeds 41, 42 and 43. Existing compatible evidence can change both demonstrations. The smoke script isolates the database and freezes its evaluation sets.

## Implementation and data contract

- [History policy](../../backend/app/services/agent/history.py) uses the existing run, attempt and result tables. No database migration or additional Python dependency is required. The run plan stores versioned input features and evidence in JSON.
- [Orchestrator](../../backend/app/services/agent/orchestrator.py) consults the policy after diagnosis. [Selector](../../backend/app/services/agent/strategy_selector.py) applies the opening decision. [Planner](../../backend/app/services/agent/planner.py) redistributes the existing attempt allowance. Explicit method locks and retry actions retain precedence.
- [Copilot](../../frontend/src/pages/CopilotPage.tsx) and [evidence panel](../../frontend/src/components/HistoryEvidence.tsx) show the default and selected methods, allocations, support, observed gains and source identifiers.
- POST `/api/agent/runs` accepts optional `use_history` (default true) and `history_run_ids` (at most 24 IDs). Omission permits automatic retrieval. An empty list restricts retrieval to zero cases. Set `auto_select_strategy=false` and supply `preferred_method` to lock a method.
- GET `/api/agent/runs/{id}` returns `plan.history`. The report contains `execution_plan.history` and `reproducibility.history_run_ids`. The decision trace includes a `historical_evidence` event. Markdown lists the supporting IDs and observations. Old plans without this field remain readable.
- For replay, supply the recorded IDs with identical input, settings and seed. Compare the resulting evidence digest, methods, allocations, validation and fitness. Only eligible IDs available in the same database count. Missing or invalid cases may change the digest. IDs, timestamps, durations and plan identifiers can vary.

## Evidence rules

The compatibility key includes policy, engine and feature versions, goal, normalized weights, hard constraints, directedness, routing, failure suite, evaluation ceiling, attempts, time limit and target. Relative budgets match on multiplier and use the current original cost to establish the ceiling. Explicit limits must match. Custom scenarios match their resolved specifications. Systematic sweeps match the scenario count and limit.

Retrieval considers up to 128 recent matching runs completed before submission. It checks snapshot integrity, validation, accounting, method, context and score consistency. Cancelled, failed, unversioned and incomplete records do not vote. Legacy CSVs and older manually saved experiments lack this verified evidence contract and are left untouched. Validated infeasibility is evidence of feasibility failure and receives no successful gain.

The feature vector uses graph size, density, articulation and bridge shares, overload share, delivery, peak utilization, worst failure delivery, cost, requested traffic, demand count, baseline feasibility, connectivity and initial fitness. Connectivity and baseline feasibility must agree. For each remaining feature use the absolute difference divided by the largest of one and both absolute values. Reject any distance above 0.4. Require one minus mean distance to reach 0.85. Retain up to 24 nearest unique observations, with deterministic ordering. Display names and canvas positions do not create additional independent cases.

**Opening method.** Match Greedy and GA on network, base seed, lock mode and default allocation. A network/seed combination has at most one vote. A feasible run beats an infeasible one. Two infeasible results or feasible gains differing by less than 0.005 count as a tie. At least two pairs and 75% agreement are required. The leading method receives an additive heuristic bonus of 0.25 times agreement for two or three pairs and 0.45 times agreement from four pairs. The labels are policy thresholds, not statistical confidence intervals. Multi-attempt comparisons describe the whole policy starting with a method, so later switches can affect the outcome.

**Retry allocation.** At least two automatic default-split runs with retries and the selected opening method are required. A retry is useful if it recovers feasibility or improves the first feasible result by at least 0.005. At 75% useful retries, transfer up to 10% of the attempt allowance toward later attempts. At 25% or less, transfer toward the first attempt only if all first and final outcomes were feasible. The policy preserves reserves and the global ceiling. Shifted runs cannot serve as default controls. Once at least two matched default/shifted outcomes exist, keep the shift only if at least 75% show a meaningful gain or recover feasibility. The final independent validator remains mandatory.

## Execution evidence

All **54 backend tests** and **5 frontend tests** passed. TypeScript and production Vite build passed. The backend emitted an existing Starlette/AnyIO deprecation warning. The complete Playwright suite passed on Chrome 159.0.8154.113 with an isolated database and production frontend. It exercised all ten views, the paired controls, method change, source IDs, report downloads, history opt-out, automatic budget shift, cancellation and restart recovery. The 20 pre-existing experiment files matched their pre-change hashes.

[Smoke runner](../../scripts/phase4_history_smoke.py) produced [21 run records](../../experiments/nee_v2_phase4_history/runs.json) and a [manifest](../../experiments/nee_v2_phase4_history/manifest.json). The script uses a temporary SQLite database, reopens the app between acquisition and evaluation, and refuses to overwrite output directories.

```powershell
backend/.venv/Scripts/python.exe -B -m pytest -q backend/app/tests
Push-Location frontend
npm test -- --no-cache
npm run build
Pop-Location
backend/.venv/Scripts/python.exe -B scripts/browser_validation.py
backend/.venv/Scripts/python.exe -B scripts/phase4_history_smoke.py
```

The 21 runs comprised six evidence runs at seeds 41 and 42, twelve fixed-evidence comparisons on seeds 43–45, two fresh decisions on seed 46 and one zero-cost-ceiling check. All runs used the same synthetic campus. Higher fitness is better.

| Comparison | Seed | History off | History on |
| --- | ---: | ---: | ---: |
| 90 calls, GA vs Greedy | 43 | 0.8058 | 0.8238 |
| 90 calls, GA vs Greedy | 44 | 0.8212 | 0.7654 |
| 90 calls, GA vs Greedy | 45 | 0.8405 | 0.8144 |
| 60 calls, 31/13/14 vs 26/16/16 | 43 | 0.7631 | 0.7633 |
| 60 calls, 31/13/14 vs 26/16/16 | 44 | 0.7566 | 0.7570 |
| 60 calls, 31/13/14 vs 26/16/16 | 45 | 0.7636 | 0.7625 |

Mean fitness went from 0.8225 to 0.8012 for the opening-method change and from 0.7611 to about 0.7609 for the allocation change. With all evidence visible on seed 46, Greedy won only three of five pairs and the adjusted split achieved no gain of at least 0.005 in three pairs. The policy reverted to GA and the original retry split respectively. The zero ceiling produced no recommendation.

These results demonstrate behavior and feedback. They do not show general performance improvement. The policy thresholds are engineering choices. One topology, a few seeds, correlated observations and possible selection bias limit inference. Further evaluation should freeze evidence and settings before testing on genuinely unseen networks. The existing historical benchmarks have not been regenerated. No Phase 5 work is included.
