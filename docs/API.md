# REST API Reference

Base URL: `http://127.0.0.1:8000/api`  
Interactive OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`

## Health
- `GET /api/health` — Returns backend runtime status, platform, Python version, and simulation mode.

## Topologies
- `GET /api/topology` — List topology summaries.
- `POST /api/topology` — Create a validated topology (`201 Created` or `400 Bad Request`).
- `GET /api/topology/{id}` — Retrieve full topology with nodes, links, demands, and saved failure scenarios.
- `PUT /api/topology/{id}` — Update topology metadata or replace nodes/links/demands atomically.
- `DELETE /api/topology/{id}` — Delete topology and cascaded resources (`204 No Content`).
- `POST /api/topology/import` — Import topology JSON payload.
- `GET /api/topology/{id}/export` — Export topology as portable JSON.
- `POST /api/topology/{id}/validate` — Run structural graph validation.
- `POST /api/topology/seed-samples` — Seed synthetic sample topologies if missing.

### Nodes, Links & Demands
- `POST /api/topology/{id}/nodes` · `PUT /api/topology/{id}/nodes/{node_id}` · `DELETE /api/topology/{id}/nodes/{node_id}`
- `POST /api/topology/{id}/links` · `PUT /api/topology/{id}/links/{link_id}` · `DELETE /api/topology/{id}/links/{link_id}`
- `POST /api/topology/{id}/demands` · `DELETE /api/topology/{id}/demands/{demand_id}`

## Analysis
- `POST /api/analysis/{id}` — Compute centrality, articulation points, bridges, weighted latency diameter, algebraic connectivity, and structural findings.

## Traffic Simulation & Failure Laboratory
- `POST /api/simulation/{id}` — Run deterministic flow simulation (`routing_strategy`, `traffic_scale`, `random_seed`).
- `POST /api/simulation/{id}/failures` — Run systematic single-link failures and/or custom node, link, bandwidth, surge, latency, and combined scenarios.

## Evolutionary Optimization & Benchmarks
- `POST /api/optimization` — Launch non-blocking background optimization job (`202 Accepted`).
- `GET /api/optimization` — List recent optimization jobs.
- `GET /api/optimization/{job_id}` — Poll live generation progress, history, and final result.
- `POST /api/optimization/{job_id}/cancel` — Safely request cancellation of a running job.
- `POST /api/optimization/compare` — Run fair comparison across `random_search`, `greedy`, and `genetic_algorithm`.

## Experiments
- `GET /api/experiments` — List persisted optimization experiments.
- `POST /api/experiments` — Persist an optimization job as a named experiment with comparison metrics.
- `GET /api/experiments/{id}` — Retrieve saved experiment.
- `DELETE /api/experiments/{id}` — Delete experiment.
