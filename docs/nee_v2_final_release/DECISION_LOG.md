# Decision Log

- 2026-12-30: Preserve all Phase 1–4 working engines and historical benchmark CSVs byte-for-byte.
- 2026-12-30: Local academic demonstration mode remains loopback-only default (`NEE_DEPLOYMENT_MODE=local`, `NEE_AUTH_REQUIRED=false`). Authenticated mode (`NEE_DEPLOYMENT_MODE=authenticated` or `NEE_AUTH_REQUIRED=true`) fails closed without admin bootstrap / session secret.
- 2026-12-30: Phase 5 NL interface is 100% offline-first (`NEE_LLM_PROVIDER=none` default). Optional `local` / `openai_compatible` adapters strictly validate outputs and cannot bypass hard constraints or fabricate metrics.
