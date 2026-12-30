# NEE 2.0 — Final Regression Test Report

- **Backend `pytest`**: **`65 passed, 0 failed, 1 warning`** (`35.84s`, exit `0`) — includes all Phase 2, 3, 3.5, 4, 5, 6, and WAL backup tests.
- **Frontend `tsc --noEmit`**: **`0 errors`** (exit `0`).
- **Frontend `vitest --no-cache`**: **`2 files, 5 passed, 0 failed`** (exit `0`).
- **Frontend `vite build`**: **`PASSED`** (exit `0`).
- **Warning**: 1 Starlette/AnyIO `DeprecationWarning` (`anyio.abc.BlockingPortal`).
