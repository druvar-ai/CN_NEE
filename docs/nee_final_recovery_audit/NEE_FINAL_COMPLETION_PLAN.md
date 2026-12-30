# NEE 2.0 — Final Completion Execution Plan

The repository is **clean, green, and verified across all 10 views** (`54/54` backend tests, `5/5` frontend tests, `tsc`, `vite build`, real Playwright Chrome E2E). No P0 blockers remain.

## Recommended Single-Session Final Sequence

1. **Checkpoint 1 — Optional Phase 5 (Natural-Language Interface, Offline-First)** *(only if desired for viva/faculty)*:
   - Add deterministic NL-to-`AgentRunRequest` parser (keywords/regex/structured form confirmation) + optional LLM tool-calling wrapper (`NEE_LLM_PROVIDER=none` default).
   - Gate: 100% works offline, LLM cannot alter hard constraints or invent metrics, unit tests pass.
2. **Checkpoint 2 — Final Scientific Evaluation (`experiments/nee_v2_final/`)**:
   - Re-run the 30-topology benchmark under corrected mutation weights + exact call accounting (`Phase 3.5`).
   - Evaluate Phase 4 `paired_cases_v1` historical learning on **unseen** topologies (strict train/test split, zero leakage).
   - Gate: SHA-256 manifest generated, old `experiments/` untouched.
3. **Checkpoint 3 — Dependency & Release Hygiene**:
   - Test compatible `vitest` / `jsdom` upgrades or document explicit devDependency waiver.
   - Add concise final viva demo script & verify `start.bat` clean startup.
4. **Checkpoint 4 — Final Verification Gate**:
   - Re-run `pytest`, `tsc --noEmit`, `npm test -- --no-cache`, `npm run build`, and `scripts/browser_validation.py`.
   - Update `README.md` and final presentation slides with verified post-fix numbers.

> **Out-of-Scope Recommendations (Do Not Over-Engineer for Local Academic Submission)**: Full distributed Celery/Redis queue, Kubernetes, full auth/RBAC multi-tenancy, packet-level simulator rewrite, or mandatory paid LLM APIs.
