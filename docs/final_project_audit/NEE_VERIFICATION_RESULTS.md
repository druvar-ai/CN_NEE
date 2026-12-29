# NEE Verification Results

- **Audit Date**: 2026-12-28
- **Environment**: Windows 11, PowerShell 5.1
- **Host Runtimes Detected**:
  - `python --version` → `Python 3.14.0`
  - `py -0` → `3.14 *`, `Astral/CPython3.12.14` (not matched by `py -3.12`)
  - `node --version` → `v26.13.1`
  - `npm --version` → `11.20.0`

## 1. Environment & Dependency Check

| Check | Command | Result | Status |
| :--- | :--- | :--- | :--- |
| Backend virtualenv exists | `Test-Path backend\.venv\Scripts\python.exe` | `False` | NOT INSTALLED |
| Frontend `node_modules` exists | `Test-Path frontend\node_modules` | `False` | NOT INSTALLED |
| `py -3.12` launcher check | `py -3.12 -c ...` | Exit code 1 (`No suitable Python runtime found`) | BLOCKER for default `start.bat` path |
| SQLite `.db` files in repo | Recursive search `*.db,*.sqlite,*.sqlite3` | None found | CLEAN CLONE |
| `.env` files in repo | Recursive search `.env,.env.*` | Only `.env.example` and `backend/.env.example` | CLEAN CLONE |

## 2. Runtime Test & Build Execution Results

Because this audit strictly avoids modifying the working environment or installing unrequested dependencies into the repository (`backend/.venv` and `frontend/node_modules` are absent in the clean clone):

| Test / Verification | Command | Exit Code | Status | Reason / Note |
| :--- | :--- | :---: | :--- | :--- |
| Backend `pytest` suite (18 tests claimed) | Skipped (`NO_BACKEND_VENV`) | N/A | **NOT RUN (Blocked)** | `backend\.venv` not present |
| Frontend `tsc --noEmit` | Skipped (`NO_FRONTEND_NODE_MODULES`) | N/A | **NOT RUN (Blocked)** | `frontend\node_modules` not present |
| Frontend `npm test` (Vitest) | Skipped (`NO_FRONTEND_NODE_MODULES`) | N/A | **NOT RUN (Blocked)** | `frontend\node_modules` not present |
| Frontend `npm run build` | Skipped (`NO_FRONTEND_NODE_MODULES`) | N/A | **NOT RUN (Blocked)** | `frontend\node_modules` not present |
| Live FastAPI server & `/api/health` | Not launched | N/A | **NOT RUN (Blocked)** | Requires installed backend venv |
| Live browser E2E / screenshots | Not launched | N/A | **NOT RUN (Blocked)** | Requires running backend + frontend + Playwright |

> Note: Existing historical verification results are documented in `docs/VALIDATION_REPORT.md` (claiming 0 console errors across 9 pages in Chrome via Playwright and 18 passing backend tests). Those historical claims were **not** independently re-executed during this clean-clone audit.

## 3. Independent Benchmark Artifact Verification (Executed)

Executed using Python 3.14 stdlib (read-only, script placed in artifact scratch directory):

- **Script**: `C:\Users\druva\.gemini\antigravity\brain\eeb503d9-637c-4b22-a641-f66c88541fea\scratch\verify_bench.py`
- **Exit Code**: `0`

### SHA-256 Integrity Verification (`experiments/phase4_experiment_manifest.json`)
| Artifact | Status |
| :--- | :---: |
| `phase3_topologies_manifest.csv` | **MATCH** (`e7ef163f220d...`) |
| `phase3_final_runs.csv` | **MATCH** (`47413067d615...`) |
| `phase3_checkpoint_runs.csv` | **MATCH** (`d1b47fd628fb...`) |
| `phase4_topology_level_aggregates.csv` | **MATCH** (`f875edfded25...`) |
| `phase4_cluster_summary.csv` | **MATCH** (`1c73b92fadb8...`) |
| `phase4_topology_paired_stats.csv` | **MATCH** (`85b6c4692546...`) |

### Row Count Verification
- `phase3_topologies_manifest.csv`: **30** data rows (10 campus, 10 enterprise, 10 datacenter; 8–20 nodes)
- `phase3_final_runs.csv`: **450** data rows
- `phase3_checkpoint_runs.csv`: **2,700** data rows
- `phase4_topology_level_aggregates.csv`: **90** data rows
- `phase4_cluster_summary.csv`: **12** data rows
- `phase4_topology_paired_stats.csv`: **12** data rows
- `phase3_scalability_results.csv`: **6** data rows (24–300 nodes)

### Independently Recalculated Overall Cluster Statistics
| Method | Topology Clusters | Recalculated Mean | Recalculated Median | Recalculated Std | Recalculated Feas. Rate | Matches `phase4_cluster_summary.csv`? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `greedy` | 30 | `0.7802` | `0.7830` | `0.0531` | `0.9933` | **YES** |
| `genetic_algorithm` | 30 | `0.7522` | `0.7625` | `0.0755` | `0.9800` | **YES** |
| `random_search` | 30 | `0.5348` | `0.6316` | `0.2060` | `0.7667` | **YES** |

### Independently Recalculated Paired Win Counts ($N = 30$)
- `genetic_algorithm` vs `greedy`: **3 / 27** (`ties = 0`, mean Δ = `-0.0280`) — **MATCHES**
- `genetic_algorithm` vs `random_search`: **30 / 0** (`ties = 0`, mean Δ = `+0.2174`) — **MATCHES**
- `greedy` vs `random_search`: **30 / 0** (`ties = 0`, mean Δ = `+0.2454`) — **MATCHES**

## 4. Environment Changes Made During Audit
- Created `docs/final_project_audit/` containing only the 9 requested audit report files.
- Created one temporary read-only verification script in the conversation scratch directory (outside the repository).
- **Zero** modifications to application source code, dependencies, configs, databases, or existing experiment artifacts.
