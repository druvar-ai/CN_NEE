# NEE 2.0 — Final Release Verification Report

**Repository:** `D:\coding\clg\CN_NEE` (`main` @ `5eabeb22a17995998a5d1db4bc8f77aaa717008c` — `final V-3`)  
**Verification Date:** 2026-12-30  
**Academic Release Readiness:** **`PASSED / READY`**  
**Public Deployment Readiness:** **`PARTIAL`** (Docker runtime test blocked; hosted GitHub Actions verification pending browser confirmation)

> All existing uncommitted release-closure changes (`split_v1` retained as active AI policy, `budget_aware_v2` retained as experimental candidate, WAL-consistent SQLite `backup()` fix, fresh 30-topology policy evaluation artifacts) and all historical benchmark artifacts were preserved without modification.

---

## 1. Dependencies Upgraded

### Backend (`backend/requirements.txt`)
| Package | Before | After | Reason |
| :--- | :--- | :--- | :--- |
| `fastapi` | `0.115.6` | `0.170.7` | Compatible with patched `starlette>=1.x` |
| `starlette` | `0.41.3` (transitive) | `1.11.2` (explicitly pinned) | Fixes 7 unique advisories (`14` entries reported by `pip-audit`) |
| `python-dotenv` | `1.0.1` | `1.2.5` | Fixes `PYSEC-2026-2270` (`CVE-2026-28684` / `GHSA-mf9w-mj56-hr94`) |
| `pytest` | `8.3.4` | `9.2.0` | Fixes `PYSEC-2026-1845` (`CVE-2025-71176` / `GHSA-6w46-j5rx-g56g`) |

- `pip check`: **`No broken requirements found.`**
- Isolated fresh venv install (`uv python find 3.12` → `Python 3.12.14` in path containing spaces): `44` packages resolved in `685ms`, installed in `714ms`, `CLEAN_IMPORT_OK` (`13` router mounts, `42` OpenAPI paths including `/api/agent/nl/{status,parse,execute}`).

### Frontend (`frontend/package.json` + `frontend/package-lock.json`)
| Package | Before | After | Reason |
| :--- | :--- | :--- | :--- |
| `vite` | `^6.0.7` | `^6.4.6` | Fixes `GHSA-p4f5-76q4-ffq7` (critical) & moderate Vite advisories while staying on Vite 6 |
| `vitest` | `^2.1.8` | `^5.1.2` | Fixes `vitest`, `@vitest/mocker`, `vite-node`, `tinypool`, `esbuild` |
| `jsdom` | `^25.0.1` | `^31.3.0` | Fixes `jsdom` and `parse5` (requires Node `^22.22.2 \|\| ^24.15.0 \|\| >=26.0.0`) |
| `@testing-library/jest-dom` | `^6.6.3` | `^8.0.0` | Required for `vitest >=5 <6` matcher type compatibility (`frontend/src/test/setup.ts` updated to `@testing-library/jest-dom/vitest`) |

- `.github/workflows/ci.yml`: Updated `node-version: "20"` → `"22"` solely to satisfy `jsdom@31.3.0` engine requirements.

---

## 2. Vulnerability Audits — Before vs. After

| Audit Scope | Before | After |
| :--- | :---: | :---: |
| `pip-audit -r backend\requirements.txt` | **18** (`starlette`: 14, `python-dotenv`: 2, `pytest`: 2) | **`0`** (`No known vulnerabilities found`, exit `0`) |
| `npm audit --omit=dev` (frontend production) | **0** | **`0`** (`found 0 vulnerabilities`, exit `0`) |
| `npm audit` (frontend full incl. devDependencies) | **8** (`3 critical, 2 high, 3 moderate`) | **`0`** (`found 0 vulnerabilities`, exit `0`) |

### Remaining Security Risks
- **Local venv non-runtime package:** `pillow 13.0.0` (pulled only by optional `python-pptx` used for slide generation; **not** listed in `backend/requirements.txt` or used by the NEE runtime) reports `CVE-2026-137940` with **no upstream fix version available**. Reachability in the NEE application runtime is **none**.
- **Minor deprecation warning:** `StarletteDeprecationWarning` on `starlette.testclient` using `httpx` (test-time warning only; suggests `httpx2`).
- **npm install-scripts notice:** `esbuild@0.25.12` postinstall script notice from npm (expected for Vite/esbuild).

---

## 3. All Test Results

| Check | Command | Result |
| :--- | :--- | :--- |
| Backend full `pytest` (incl. auth/authz, migrations, WAL backup, NL/prompt injection, agent) | `backend\.venv\Scripts\python.exe -B -m pytest -q backend/app/tests` | **`65 passed, 0 failed, 1 warning`** (`36.43s`, exit `0`) |
| Backend `pip check` | `backend\.venv\Scripts\python.exe -m pip check` | **`No broken requirements found.`** (exit `0`) |
| Frontend `npm ci` | `npm ci` (in `frontend/`) | **`added 252 packages, found 0 vulnerabilities`** (`7s`, exit `0`) |
| Frontend TypeScript | `npx tsc --noEmit` | **`0 errors`** (exit `0`) |
| Frontend Vitest | `npm test -- --no-cache` | **`2 test files, 5 passed`** (`2.39s`, exit `0`) |
| Frontend production build | `npm run build` | **`built in 2.96s`** (`vite v6.4.6`, exit `0`) |
| Real Chrome Playwright 10-view E2E | `backend\.venv\Scripts\python.exe -B scripts/browser_validation.py` | **`10/10 views PASSED`** (Chrome `159.0.8154.113`, `42s`, exit `0`, interrupted job recovery verified) |
| Real Chrome NL command-to-result E2E | `verify_nl_full_e2e.py` | **`NL_FULL_E2E_OK=True`** (injection blocked, full execution reached terminal state, `0` console / `0` page / `0` HTTP 5xx errors) |
| Fresh clean backend venv (path with spaces) | `uv pip install -r backend\requirements.txt` into `clean final venv` | **`44 packages installed in 714ms`**, `CLEAN_IMPORT_OK` (exit `0`) |

---

## 4. Windows Startup Result
- `start.bat` preflight checks executed cleanly: `node` & `npm` detected on PATH, `backend\.venv\Scripts\python.exe` verified as Python `3.12`, all 11 core runtime/test imports succeeded, and dynamic port probe selected free port `8001` (`START_BAT_CHECKS_OK`, exit `0`).
- Note: Interactive `cmd /k` windows were not left hanging in this non-interactive session; runtime HTTP/UI behavior was fully exercised via `scripts/browser_validation.py` and `verify_nl_full_e2e.py`.

---

## 5. Docker Runtime Result
- **Status:** **`BLOCKED`**
- Docker CLI **is installed** (`Client: 29.6.1`, `API version: 1.55`, `windows/amd64`), but the **Docker Desktop Linux engine daemon is not running** (`failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`).
- Docker is **not** required for the localhost academic demonstration.

---

## 6. Hosted GitHub Actions CI Status
- **Status:** **Pending browser inspection (not modified unnecessarily)**
- Commit `5eabeb2` had hosted checks queued (~33 min), which is not a workflow failure.
- `.github/workflows/ci.yml` was inspected statically: valid YAML, `permissions: contents: read`, `ubuntu-latest`, Python `3.12`, no secrets or Windows-specific paths.
- Only change applied: `node-version: "20"` → `"22"` to match the `jsdom@31.3.0` engine requirement introduced by the security patch.
- All equivalent CI commands passed locally.

---

## 7. Historical Benchmark Integrity
Verified SHA-256 checksums directly against actual files on disk:
- `experiments/phase4_experiment_manifest.json` (`artifact_sha256`): **`6/6` verified, `0` mismatches**
- `experiments/nee_v2_final/final_experiment_manifest.json` (`artifacts_sha256`): **`6/6` verified, `0` mismatches**
- Closure policy evaluation artifacts preserved separately under `experiments/nee_v2_release_closure/` (`360` runs; `split_v1` retained as active default, `budget_aware_v2` retained as experimental candidate).

---

## 8. Exact Remaining Blockers
1. **Docker Desktop daemon offline:** Start Docker Desktop and run `docker compose up --build` to verify containerized deployment.
2. **Hosted GitHub Actions run status:** Inspect queued/completed runs for `5eabeb2` (and post-push commit) in the GitHub Actions browser UI.
3. **Optional `pillow 13.0.0` advisory (`CVE-2026-137940`):** Only affects optional `python-pptx` slide generation; no upstream patch yet.

---

## 9. Reviewed Git Staging and Release Commands (NOT Executed)

Modified tracked files (`git diff --stat`: 7 files, `420` insertions, `1875` deletions):
- `.github/workflows/ci.yml`
- `README.md`
- `backend/app/services/agent/planner.py`
- `backend/app/services/migrations.py`
- `backend/requirements.txt`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/src/test/setup.ts`

New untracked paths to review before staging:
- `docs/nee_v2_release_closure/`
- `experiments/nee_v2_release_closure/`
- `scripts/release_closure_policy_eval.py`

Excluded (not tracked): secrets/credentials, `.env`, virtual environments, `node_modules`, caches, and temporary databases.

```powershell
git status
git add .github/workflows/ci.yml README.md backend/app/services/agent/planner.py backend/app/services/migrations.py backend/requirements.txt frontend/package.json frontend/package-lock.json frontend/src/test/setup.ts docs/nee_v2_release_closure experiments/nee_v2_release_closure scripts/release_closure_policy_eval.py
git commit -m "chore(release): patch dependencies, verify E2E, and freeze NEE 2.0"
git tag -a v2.0.0 -m "NEE 2.0.0 academic release"
git push origin main --tags
```
