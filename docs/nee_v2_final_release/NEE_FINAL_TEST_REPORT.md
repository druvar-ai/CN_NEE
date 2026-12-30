# NEE 2.0 — Final Test Report

| Suite | Command | Exit Code | Result |
| :--- | :--- | :---: | :--- |
| Backend `pytest` | `backend\.venv\Scripts\python.exe -B -m pytest -q backend/app/tests` | `0` | **65 passed, 0 failed, 1 warning** (`32.31s`) |
| Frontend `tsc` | `npx tsc --noEmit` | `0` | **0 errors** |
| Frontend `vitest` | `npm test -- --no-cache` | `0` | **2 files, 5 passed, 0 failed** (`3.11s`) |
| Frontend `build` | `npm run build` | `0` | **Succeeded** (`3.58s`, `CopilotPage` 27.51 kB / 7.26 kB gzip) |
| Playwright Chrome E2E | `backend\.venv\Scripts\python.exe -B scripts/browser_validation.py` | `0` | **10/10 views PASSED** (`45s`) |
| Production `npm audit` | `npm audit --omit=dev` | `0` | **0 vulnerabilities** |
| Docker Compose config | `docker compose config --quiet` | `0` | **Valid** |
| CI Workflow YAML | `yaml.safe_load('.github/workflows/ci.yml')` | `0` | **Valid** |
| 750-Run Final Benchmark | `backend\.venv\Scripts\python.exe -B -u scripts/final_scientific_benchmark.py` | `0` | **750/750 accounted** (`15m04s`) |
