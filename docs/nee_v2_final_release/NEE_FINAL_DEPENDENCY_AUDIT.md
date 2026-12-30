# NEE 2.0 — Final Dependency Audit

- **Backend**: Added pinned `argon2-cffi==23.1.0` and `alembic==1.14.0` to `backend/requirements.txt`. `python-pptx==1.0.2` installed in project venv solely for presentation generation.
- **Frontend Production Runtime (`npm audit --omit=dev`)**: **0 vulnerabilities.**
- **Frontend Full Audit (`npm audit --json`)**: 8 advisories (`3 critical, 2 high, 3 moderate`) — **100% in `devDependencies`** (`vitest`, `jsdom`, `tinypool`, `vite` nested inside vitest, `parse5`, `esbuild`, `@vitest/mocker`, `vite-node`). All require SemVer major upgrades (`vitest 5.1.2`, `jsdom 31.3.0`). Intentionally not auto-forced to preserve lockfile stability.
