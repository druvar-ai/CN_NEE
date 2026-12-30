# NEE 2.0 — Phase 5 Natural-Language AI Interface Report

- **Modules**: `backend/app/schemas/nl.py`, `backend/app/services/nl_interface.py`, `backend/app/api/nl_routes.py`, `frontend/src/components/NaturalLanguagePanel.tsx`.
- **Default Mode**: `NEE_LLM_PROVIDER=none` (**100% offline deterministic grammar parser**, zero API keys required).
- **Supported Intents**: `analyze`, `simulate_traffic`, `simulate_failures`, `optimize`, `compare_algorithms`, `explain_run`, `inspect_history`, `get_report`.
- **Key Safety Guarantees**:
  - Preview-and-confirm workflow (`confirmed=true` enforced server-side).
  - Infrastructure cost ceiling (`120%` / `+20%` → `budget_multiplier=1.20`) strictly separated from computational evaluation budget (`80 evaluations`).
  - Unsupported hard constraints (e.g., hard `ms` latency cap, physical router/OSPF/BGP configs) explicitly surfaced rather than invented.
  - Code-enforced prompt-injection blocking (bypass budget, disable validation, mark infeasible as feasible, reveal secrets, run shell commands, modify benchmarks, exfiltrate data).
  - Optional `local` / `openai_compatible` LLM adapter uses admin-configured env URLs only (SSRF-safe), bounded timeout (`10s`), size limit (`32 KB`), strict JSON schema validation, and safe offline fallback.
- **Verification**: All Phase 5 unit/API tests pass inside `65/65` pytest suite; real Chrome screenshot captured (`docs/nee_v2_final_release/screenshots/copilot_nl_preview.png`).
