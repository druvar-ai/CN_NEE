# NEE 2.0 Manual Test Topology Library

All topologies in this directory are **explicitly synthetic** fixtures formatted in NEE's native JSON import schema (`TopologyCreate`, imported via **Topology Designer -> Import JSON** or `POST /api/topology/import`).

Units: bandwidth in `Mbps`, latency in `ms`, cost in abstract cost units, reliability in `(0, 1]`, packet size in `bytes`, volume in `GB`.

| Fixture | Nodes | Links | Demands | Cost | Valid | Comp | Bridges | APs | Delivery | Max Util | Category |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| [`01_linear_bus.json`](01_linear_bus.json) | 5 | 4 | 2 | 5900 | Yes | 1 | 4 | 3 | 100.0% | 86.0% | `bus` |
| [`02_star.json`](02_star.json) | 6 | 5 | 3 | 6600 | Yes | 1 | 5 | 1 | 100.0% | 50.0% | `star` |
| [`03_ring.json`](03_ring.json) | 5 | 5 | 3 | 11600 | Yes | 1 | 0 | 0 | 100.0% | 75.0% | `ring` |
| [`04_full_mesh.json`](04_full_mesh.json) | 5 | 10 | 3 | 17500 | Yes | 1 | 0 | 0 | 100.0% | 40.0% | `full_mesh` |
| [`05_tree.json`](05_tree.json) | 7 | 6 | 3 | 11620 | Yes | 1 | 6 | 3 | 100.0% | 92.0% | `tree` |
| [`06_hybrid.json`](06_hybrid.json) | 8 | 9 | 3 | 16270 | Yes | 1 | 3 | 2 | 100.0% | 100.0% | `hybrid` |
| [`07_partial_mesh.json`](07_partial_mesh.json) | 6 | 8 | 4 | 17670 | Yes | 1 | 0 | 0 | 100.0% | 87.5% | `partial_mesh` |
| [`08_disconnected_network.json`](08_disconnected_network.json) | 4 | 2 | 2 | 6400 | Yes | 2 | 2 | 0 | 33.3% | 15.0% | `negative_validation` |
| [`09_single_bridge_bottleneck.json`](09_single_bridge_bottleneck.json) | 6 | 7 | 2 | 15020 | Yes | 1 | 1 | 2 | 60.0% | 100.0% | `bottleneck` |
| [`10_overloaded_network.json`](10_overloaded_network.json) | 4 | 4 | 3 | 8600 | Yes | 1 | 0 | 0 | 42.1% | 100.0% | `congestion` |
| [`11_campus_network.json`](11_campus_network.json) | 8 | 9 | 5 | 19970 | Yes | 1 | 3 | 2 | 86.2% | 100.0% | `campus` |
| [`12_enterprise_network.json`](12_enterprise_network.json) | 10 | 12 | 4 | 27770 | Yes | 1 | 3 | 3 | 71.4% | 100.0% | `enterprise` |
| [`13_data_center_network.json`](13_data_center_network.json) | 10 | 12 | 4 | 33800 | Yes | 1 | 4 | 4 | 72.2% | 100.0% | `datacenter` |
| [`14_redundant_backbone.json`](14_redundant_backbone.json) | 6 | 10 | 3 | 28500 | Yes | 1 | 0 | 0 | 100.0% | 65.0% | `backbone` |
| [`15_infeasible_budget_scenario.json`](15_infeasible_budget_scenario.json) | 4 | 3 | 1 | 8900 | Yes | 1 | 3 | 2 | 20.0% | 100.0% | `negative_validation` |

> **Negative Validation Fixtures:** `08_disconnected_network.json` is intentionally disconnected and `15_infeasible_budget_scenario.json` is intentionally under-provisioned to test rejection/infeasibility handling when paired with tight budgets.
