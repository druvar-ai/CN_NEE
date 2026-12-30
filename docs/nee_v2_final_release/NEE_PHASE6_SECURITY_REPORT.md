# NEE 2.0 — Phase 6 Security & Engineering Hardening Report

- **Deployment Modes**:
  1. `local` (default): Loopback-only academic demonstration (`NEE_AUTH_REQUIRED=false`).
  2. `authenticated`: Remote single-instance mode (`NEE_DEPLOYMENT_MODE=authenticated` or `NEE_AUTH_REQUIRED=true`); **fails closed** on startup without an active admin user or `NEE_BOOTSTRAP_ADMIN_USERNAME`/`PASSWORD`.
- **Authentication & RBAC** (`backend/app/models/auth.py`, `backend/app/services/security.py`, `backend/app/api/auth_routes.py`):
  - **Argon2id** password hashing (`argon2-cffi==23.1.0`).
  - Opaque server-side session tokens stored as SHA-256 hashes in `auth_sessions` (`HttpOnly`, `SameSite=Lax`, expiry & revocation).
  - Role matrix: `viewer` (read), `operator` (read + mutate/run), `admin` (user management + all).
  - Global middleware enforces RBAC, login throttling (`15/min`), API rate limiting (`600/min`), body size limit (`2 MiB` → HTTP `413`), security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`), and `X-Request-ID`.
- **Database Migrations**: `backend/app/services/migrations.py` (`apply_additive_migration`) creates timestamped backups before adding missing tables and tracks `schema_versions`.
- **Container & CI**: `Dockerfile.backend` (non-root `nee`, single worker for in-process executor, healthcheck), `Dockerfile.frontend` (multi-stage Nginx same-origin `/api` proxy), `compose.yaml` (validated with `docker compose config --quiet`), `.dockerignore`, and `.github/workflows/ci.yml` (minimal `contents: read` permissions).
- **Production `npm audit --omit=dev`**: **0 vulnerabilities** in production runtime dependencies. All 8 advisories remain strictly in devDependencies (`vitest`, `jsdom`, and transitive packages).
