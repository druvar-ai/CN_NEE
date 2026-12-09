# Experimental Methodology & Synthetic Datasets

## Synthetic Sample Topologies (`data/`)

All sample parameters (bandwidth, latency, cost, reliability, and traffic volumes) are explicitly labeled as **synthetic** benchmark datasets created for reproducible topology optimization experiments:

1. **Small Campus Network (`data/campus_network.json`)**:
   - 8 nodes (`GW1`, `R1`, `R2`, `SW1`–`SW3`, `SRV1`, `SRV2`), 9 links, 5 traffic demands.
   - Structural weaknesses: Single-link bridges to `GW1`, `SW3`, and `SRV2`; `R1` and `R2` act as articulation points.
2. **Enterprise Office Network (`data/enterprise_office.json`)**:
   - 12 nodes (dual WAN gateways, core routers, distribution/access switches, servers), 13 links, 6 demands.
   - Structural weaknesses: Saturated 500 Mbps annex/access uplinks (`E7`, `E9`), single-link bridge to `DB1` (`E11`), baseline delivery drops under peak demand.
3. **Data-Center Spine-Leaf Fabric (`data/datacenter_fabric.json`)**:
   - 14 nodes (2 border gateways, 3 spine routers, 4 leaf switches, 5 compute/storage servers), 15 links, 5 high-volume east-west and north-south demands.
   - Structural weaknesses: Partial-mesh spine-leaf uplinks leaving single-homed leaf/server edges vulnerable to spine or link failures.

## Fair Optimization Comparison Protocol

When running `/api/optimization/compare` (or the Optimization Comparison tab):
1. All three methods (**Random Search**, **Greedy Optimization**, **Genetic Algorithm**) start from the exact same topology, traffic matrix, hard constraints, objective weights, and failure scenario suite.
2. All three methods receive comparable candidate evaluation budgets and deterministic per-trial seeds (`base_seed + trial * 101`).
3. Results report **best score**, **median score**, **mean score**, **average runtime**, **evaluations per run**, **feasible run count**, **normal delivery ratio & latency**, and **worst-case failure delivery ratio**.
4. The empirical winner is chosen strictly from observed experimental median/best feasible scores—no method is hardcoded to win.
