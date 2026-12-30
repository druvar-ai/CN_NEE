# NEE 2.0 — Security & Operational Hardening Audit

## `npm audit --json` Results
Total: **8 vulnerabilities (`3 critical, 2 high, 3 moderate`)** — **100% in `devDependencies`** (`vitest`, `jsdom`, and transitive packages). **0 production runtime dependencies** affected.

| Package | Severity | Direct? | Affected Range |
| :--- | :---: | :---: | :--- |
| `vitest` | Critical | Yes (dev) | `<=4.1.10` |
| `tinypool` | Critical | No (dev) | `<=2.1.1` |
| `vite` (nested in vitest) | Critical | No (dev) | `<=6.4.5` |
| `jsdom` | High | Yes (dev) | `20.0.0 - 27.0.0` |
| `parse5` | High | No (dev) | `7.0.0 - 8.1.0` |
| `@vitest/mocker` | Moderate | No (dev) | `<=4.1.11` |
| `esbuild` | Moderate | No (dev) | `<=0.24.2` |
| `vite-node` | Moderate | No (dev) | `<=2.2.0-beta.2` |

All fixes require SemVer major upgrades (`vitest 5.1.2`, `jsdom 31.3.0`); `npm audit fix --force` was intentionally **not** run.

## Application Security Posture
| Finding | Severity | Blocks Local Demo? | Blocks Public Deploy? |
| :--- | :---: | :---: | :---: |
| No authentication / RBAC / rate limiting | High (public) / Info (local) | No | **YES** |
| Single-process in-memory job queue | Medium | No | **YES** |
| DevDependency npm audit vulns (8 total) | Medium | No | Review before CI/public |
| No Docker / CI/CD pipeline | Low | No | **YES** |
| No Alembic schema migrations (additive `create_all` only) | Low | No | **YES** |
| Secrets management | Info | No | `.env` properly ignored; 0 secrets committed |
| Constraint/export safety gating | Strength | Verified | Legacy/infeasible report exports gated by `ResultValidator` |
