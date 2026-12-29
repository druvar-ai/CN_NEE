# NEE AI & Intelligence Capability Audit

## 1. Executive Verdict

**Does an autonomous AI orchestration agent already exist in NEE?** **NO.**

NEE implements **computational intelligence (Genetic Algorithm)**, **domain-aware heuristic search (Greedy hill-climbing)**, **Random Search baseline**, and a **deterministic rule-based recommendation engine** (`RecommendationEngine`). Across the entire repository (excluding `node_modules` lockfile URLs), there are **zero** occurrences of:
- Large Language Models (OpenAI, Anthropic, Gemini, Ollama, LangChain, LangGraph)
- Machine Learning libraries (scikit-learn, PyTorch, TensorFlow, Keras, XGBoost)
- Reinforcement Learning (Q-learning, DQN, PPO)
- Autonomous agentic workflow orchestration
- Natural language intent parsing / prompt interfaces
- Learning or warm-starting from stored historical experiments

## 2. Existing Intelligent / Computational Components

| Component | Source Path | Class / Function | Classification | Integrated? | Manual Intervention? |
| :--- | :--- | :--- | :--- | :---: | :--- |
| Genetic Algorithm | `backend/app/services/evolution_engine.py` | `EvolutionEngine._run_ga`, `TopologyMutator` | Evolutionary computation (metaheuristic) | YES | User picks method, weights, constraints, budget |
| Greedy Hill-Climbing | `backend/app/services/evolution_engine.py` | `EvolutionEngine._run_greedy` | Domain-aware deterministic heuristic | YES | User picks method, weights, constraints, budget |
| Random Search | `backend/app/services/evolution_engine.py` | `EvolutionEngine._run_random_search` | Stochastic baseline | YES | User picks method, weights, constraints, budget |
| Multi-Objective Fitness | `backend/app/services/fitness_engine.py` | `FitnessEngine.evaluate` | Weighted sum + hard constraints | YES | Weights/constraints user-configured |
| Pareto Ranking | `backend/app/services/fitness_engine.py` | `nsga2_pareto_ranks` | Multi-objective algorithm (unused) | **NO** | Extension point only |
| Explainable Recommendations | `backend/app/services/recommendation_engine.py` | `RecommendationEngine.generate` | Deterministic rule-based diffing | YES | Generated post-run only |

## 3. AI Autonomy Capability Matrix (25 Capabilities)

| # | Capability | Classification | Source Evidence |
| :---: | :--- | :--- | :--- |
| 1 | Accept a network topology | Manually triggered | `POST /api/topology` |
| 2 | Understand network requirements (NL/goals) | **Not implemented** | Only numeric forms/JSON |
| 3 | Validate the topology | Manually triggered / auto on create | `TopologyManager.validate_components` |
| 4 | Analyze network weaknesses | Manually triggered (auto on select in UI) | `NetworkAnalyzer.analyze` |
| 5 | Detect bottlenecks | Manually triggered | `NetworkAnalyzer.analyze`, `SimulationEngine.run` |
| 6 | Identify single points of failure | Manually triggered | `nx.articulation_points`, `nx.bridges` |
| 7 | Generate traffic scenarios | **Not implemented** | User/JSON supplies static demands |
| 8 | Generate failure scenarios | Partially autonomous | `build_systematic_single_link_scenarios` auto-generates single-link sweeps |
| 9 | Establish optimization objectives | Manually triggered | `ObjectiveWeights` defaults or user sliders |
| 10 | Select appropriate optimization algorithms | **Not implemented** | Manual dropdown (`method`) |
| 11 | Configure algorithm parameters | **Not implemented** | Fixed defaults or manual form |
| 12 | Execute optimization | Manually triggered | `POST /api/optimization` |
| 13 | Compare alternative solutions | Manually triggered | `POST /api/optimization/compare` |
| 14 | Reject invalid solutions | Fully autonomous (within run) | `_rank_key` + hard constraints in `FitnessEngine` |
| 15 | Retry unsuccessful optimization attempts | **Not implemented** | Single run terminates on fail/stagnation |
| 16 | Adapt strategy based on intermediate results | **Not implemented** | Static hyperparameters throughout run |
| 17 | Evaluate cost-performance trade-offs | Partially autonomous | `FitnessEngine` + `RecommendationEngine` |
| 18 | Select a recommended topology | Partially autonomous | Best feasible candidate returned by `_rank_key` |
| 19 | Explain its decisions | Partially autonomous | Rule-based `RecommendationEngine` (post-run diff only) |
| 20 | Generate complete assessment report | **Not implemented** | Fragmented across 5 UI views; no unified report export |
| 21 | Store previous experiments | Manually triggered | `POST /api/experiments` |
| 22 | Use historical experiments to improve future runs | **Not implemented** | Experiments are read-only in History page |
| 23 | Request human approval where appropriate | **Not implemented** | `apply_to_new_topology` checkbox only |
| 24 | Operate through a single user command | **Not implemented** | Requires navigating multiple pages |
| 25 | Handle errors and recover from failed execution | Partially autonomous | Error captured in `OptimizationJobModel.error_message`; no auto-recovery |

## 4. AI Maturity Classification

On the project-specific audit scale (Level 0–5):
- **Level 0**: Manual network analysis
- **Level 1**: Automated deterministic analysis
- **Level 2**: **Intelligent or evolutionary optimization** ← **CURRENT NEE LEVEL**
- **Level 3**: Integrated intelligent workflow orchestration *(Target)*
- **Level 4**: Adaptive autonomous decision-support agent *(Stretch target)*
- **Level 5**: Validated closed-loop autonomous network management *(Out of scope for simulated academic tool)*

**Justification**: NEE cleanly exceeds Level 1 because it performs real evolutionary optimization (GA) and domain-aware heuristic optimization (Greedy) over multi-objective constraints and failure suites. It does **not** reach Level 3 because there is no orchestrator that autonomously inspects a topology, chooses an algorithm/parameters, executes, adapts/retries on failure or infeasibility, and produces a unified decision report from a single command.

## 5. Evaluation of Future AI Integration Approaches

| Approach | Feasibility | Offline? | Reliability | Academic Value | Complexity | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **A. Rule-Based Intelligent Orchestration** | Very High | Yes | Very High | Medium-High | Low | **Core backbone (Recommended)** |
| **B. Adaptive Optimization Agent** (rule-driven retry, budget escalation, Greedy→GA hybrid) | High | Yes | High | High | Medium | **Include in Phase 2** |
| **C. ML-Based Algorithm Selection** (meta-features → predict Greedy vs GA) | Medium | Yes | Medium | High | Medium-High | Optional (needs larger dataset >30 topos) |
| **D. RL-Based Topology Optimization** | Low-Med | Yes | Low-Med | High | Very High | **Not recommended** for final semester timeline |
| **E. LLM-Only Assistant** | Medium | No (API) | Low if unconstrained | Medium | Medium | **Reject standalone** (risk of hallucinated metrics) |
| **F. Hybrid Agent** (Deterministic Orchestrator + Adaptive Optimizer + Optional LLM Tool-Calling Layer) | **High** | **Yes (core works offline)** | **Very High** | **Very High** | **Medium** | **RECOMMENDED ARCHITECTURE** |

### Is an LLM Necessary?
- **No**, not for core correctness or optimization performance — deterministic graph analysis + Greedy/GA + rule-based orchestration already compute exact, reproducible metrics.
- **Yes (optional enhancement)** for **natural-language goal translation** (e.g., *"Make this campus network 2-edge-connected under a 25% budget increase"*) and **executive-readable synthesis** — strictly constrained to **read-only tool calls** into validated backend services (`NetworkAnalyzer`, `SimulationEngine`, `FailureEngine`, `EvolutionEngine`). It must **never** fabricate metrics or mutate physical devices.
