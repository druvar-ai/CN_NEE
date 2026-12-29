# NEE 2.0 Phase 3 — Agent REST API Contract

| Method | Endpoint | Status Codes | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/agent/presets` | `200` | List 7 documented goal presets & resolved default weights/constraints |
| `POST` | `/api/agent/runs` | `202`, `400`, `404`, `422`, `429`, `503` | Capture immutable snapshot & enqueue autonomous agent run |
| `GET` | `/api/agent/runs?limit=20&offset=0` | `200` | Paginated agent run history summaries |
| `GET` | `/api/agent/runs/{run_id}` | `200`, `404` | Full run state, progress, diagnosis, plan, budget summary |
| `GET` | `/api/agent/runs/{run_id}/steps` | `200`, `404` | Ordered auditable decision events |
| `GET` | `/api/agent/runs/{run_id}/attempts` | `200`, `404` | Optimization attempts table |
| `POST` | `/api/agent/runs/{run_id}/cancel` | `200`, `404` | Cooperative cancellation for queued or running runs |
| `GET` | `/api/agent/runs/{run_id}/result` | `200`, `404`, `409` | Independently validated final result |
| `GET` | `/api/agent/runs/{run_id}/report?format=json\|markdown` | `200`, `404`, `409` | Downloadable offline JSON or Markdown assessment report |
