# Algorithms, Simulation Model & Fitness Formulation

## 1. Graph-Theoretic Network Analysis

All path-based metrics use **`latency_ms` as edge weight**, never hop count:
- **Degree & Degree Centrality**: $C_D(v) = \frac{\deg(v)}{n - 1}$.
- **Betweenness Centrality**: Latency-weighted shortest-path fraction passing through node $v$ or edge $e$.
- **Closeness Centrality**: Reciprocal of average latency-weighted shortest-path distance from $v$ to reachable nodes.
- **Articulation Points & Bridges**: Computed on the active undirected projection via NetworkX (`nx.articulation_points`, `nx.bridges`) to expose single points of failure.
- **Structural Connectivity**: Algebraic connectivity (Fiedler value $\lambda_2$ of the graph Laplacian) and global minimum edge cut (`nx.edge_connectivity`).
- **Alternative Path Availability**: Edge-disjoint and node-disjoint path counts between traffic demand endpoints.

---

## 2. Deterministic Traffic Simulation Model

Demands are ordered deterministically by priority (`high` $\rightarrow$ `medium` $\rightarrow$ `low`, tie-broken by `demand_id`).

### Routing Strategies
1. **`shortest_latency`**: Routes each flow along the single Dijkstra path minimizing $\sum \text{latency\_ms}$, capped by the minimum residual link bandwidth and node processing capacity along the path.
2. **`ecmp`**: Discovers up to 4 simple paths within $15\% + 0.5\text{ ms}$ of minimum latency and distributes traffic across residual capacities.
3. **`capacity_aware`** (default): Iteratively routes flows over a residual graph (excluding saturated links) weighted by:
   $$w_{\text{eff}}(e) = \text{latency\_ms}(e) \cdot \left(1 + 3 \cdot \rho(e)^2\right)$$
   where $\rho(e) = \frac{\text{used}(e)}{\text{bandwidth}(e)}$. If a single path cannot carry the full demand, residual flow splits across up to 4 alternate residual paths.

### Base Latency vs. Estimated Congestion Delay
For each link $e$ with utilization $\rho = \text{allocated} / \text{bandwidth}$:
- **Base Latency**: Configured propagation/serialization delay `latency_ms`.
- **Estimated Queuing Delay** (M/M/1-inspired, bounded):
  $$\text{delay}_{\text{queue}}(\rho) = \begin{cases} q \cdot \frac{\rho}{1 - \rho}, & \rho < 0.98 \\ q \cdot 49 + (\rho - 0.98) \cdot 120, & \rho \ge 0.98 \end{cases}$$
  where $q = 2.5\text{ ms}$ by default.

Links never silently carry infinite traffic; unallocated flow is recorded as `unmet_mbps`.

---

## 3. Fitness Function & Hard Constraints

### Hard Constraints (Evaluated Independently)
A candidate is marked **infeasible** (`feasible = False`) if any of the following fail:
1. Valid graph structure (no self-loops, no duplicate links, valid endpoints).
2. All links satisfy `bandwidth_mbps >= min_link_bandwidth_mbps`.
3. Every traffic demand pair `(source, destination)` has an active path (plus full graph connectivity when `require_full_connectivity = True`).
4. `total_cost <= max_budget` (where default `max_budget = baseline_cost * budget_multiplier`).
5. `delivery_ratio >= min_delivery_ratio`.
6. Optional `max_articulation_points` or `require_two_edge_connected` (`min_edge_cut >= 2`).

**Infeasible Dominance Rule**: Any feasible candidate strictly outranks any infeasible candidate during selection, elitism, and final ranking.

### Normalized Soft Objectives ($\in [0, 1]$, Higher = Better)
1. **Performance Score**:
   $$S_{\text{perf}} = 0.55 \cdot \text{delivery\_ratio} + 0.45 \cdot \frac{L_{\text{ref}}}{L_{\text{ref}} + L_{\text{e2e}}}$$
2. **Resilience Score** (across systematic single-link and custom failure scenarios):
   $$S_{\text{res}} = 0.50 \cdot \overline{D}_{\text{fail}} + 0.30 \cdot D_{\text{worst}} + 0.20 \cdot F_{\text{connected}}$$
3. **Reliability Score**:
   $$S_{\text{rel}} = 0.40 \cdot \left(1 - \frac{|AP|}{N}\right) + 0.40 \cdot \left(1 - \frac{|B|}{M}\right) + 0.20 \cdot \text{scaled}(\bar{r}_{\text{link}})$$
4. **Bandwidth Efficiency Score**:
   $$S_{\text{bw}} = \text{clamp}\!\left(0.65 \cdot (1 - \rho_{\max}) + 0.35 \cdot (1 - \bar{\rho}) - \text{overload\_penalty},\, 0,\, 1\right)$$
5. **Cost Efficiency Score**:
   $$S_{\text{cost}} = \text{clamp}\!\left(1 - 0.65 \cdot \min\!\left(\frac{\text{cost}}{\text{max\_budget}},\, 1.5\right),\, 0,\, 1\right)$$

**Weighted Objective** (default weights: $0.25, 0.25, 0.20, 0.15, 0.15$, auto-normalized):
$$F = w_1 S_{\text{perf}} + w_2 S_{\text{res}} + w_3 S_{\text{rel}} + w_4 S_{\text{bw}} + w_5 S_{\text{cost}}$$

*(Note: Link reliability values and composite scores are synthetic engineering optimization metrics, not empirical MTBF hardware predictions.)*

---

## 4. Evolutionary & Baseline Optimization Methods

1. **Genetic Algorithm**:
   - Seeded initial population of baseline + 1-to-2-mutation variants.
   - Tournament selection ($k=3$), elitism (`elite_count`), edge-set crossover with connectivity repair, and 6 topology mutations (`add_link`, `remove_link`, `rewire_link`, `increase_capacity`, `decrease_capacity`, `add_redundancy` targeting SPOFs/bridges).
   - Termination on max generations, target fitness, stagnation limit, or user cancellation.
   - Includes `nsga2_pareto_ranks` extension point in `fitness_engine.py` for multi-objective Pareto sorting.
2. **Random Search**: Samples random multi-mutation candidates from baseline under the same evaluation budget.
3. **Greedy Optimization**: Local hill-climber evaluating structural redundancy additions around bridges/APs, top-utilized link upgrades, and underutilized link pruning at each step.
