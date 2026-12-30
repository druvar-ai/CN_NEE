# NEE 2.0 — Final Dependency Audit (npm + pip-audit)

## 1. Frontend (`npm audit`)
- **Production Runtime (`npm audit --omit=dev`)**: **`0` vulnerabilities** (`NPM_AUDIT_PROD=0`).
- **Full Audit (including `devDependencies`)**: `8` advisories (`3 critical, 2 high, 3 moderate`) strictly in `vitest`, `jsdom`, and transitive test packages (`@vitest/mocker`, `esbuild`, `parse5`, `tinypool`, `vite` nested inside vitest, `vite-node`). All require major SemVer bumps (`vitest 5.1.2`, `jsdom 31.3.0`); not force-upgraded to preserve lockfile stability.

## 2. Backend (`pip-audit -r backend/requirements.txt`)
Ran **live** (`PIP_AUDIT_EXIT=1`): **`18` advisories across `3` pinned packages**:
| Package | Pinned Version | Advisories | Representative IDs | Fixed Version | Scope |
| :--- | :---: | :---: | :--- | :---: | :--- |
| `python-dotenv` | `1.0.1` | 2 | `PYSEC-2026-2270` | `1.2.2` | Runtime (`.env` loader) |
| `pytest` | `8.3.4` | 2 | `PYSEC-2026-1845` | `9.0.3` | Dev / test only |
| `starlette` | `0.41.3` | 14 | `PYSEC-2026-1941`, `PYSEC-2026-1942`, `PYSEC-2026-161` | `0.47.2` / `1.0.1` | Runtime (via `fastapi==0.115.6`) |

**Release Impact**: Acceptable for **localhost academic demonstration**; **must** upgrade `python-dotenv>=1.2.2`, `pytest>=9.0.3`, and `fastapi`/`starlette>=0.47.2` (with full regression re-test) before any **public production deployment**.
