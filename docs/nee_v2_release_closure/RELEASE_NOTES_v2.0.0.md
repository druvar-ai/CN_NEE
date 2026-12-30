# Release Notes — NEE v2.0.0

Network Evolution Engine (NEE) `v2.0.0` is an offline-first, full-stack academic Computer Networks platform combining graph-theoretic analysis, deterministic steady-state flow simulation, failure injection, evolutionary optimization, a 17-state autonomous AI agent, offline case-based historical learning, a safe natural-language goal interface, optional Argon2id authentication/RBAC, Docker Compose deployment, GitHub Actions CI, and comprehensive reproducible benchmarks.

### Verification Summary
- Backend `pytest`: **65 passed, 0 failed**
- Frontend `tsc` / `vitest` / `build`: **0 errors, 5 passed, succeeded**
- Real Chrome Playwright E2E: **10/10 views + full NL execution & injection blocking passed**
- Production `npm audit --omit=dev`: **0 vulnerabilities**
- Benchmarks: Historical 30-topo (450 runs) preserved + Phase 7 final held-out (750 runs) + Closure policy evaluation (`experiments/nee_v2_release_closure/`)
