# Final Release Checklist — NEE v2.0.0

- [x] Backend tests passing (`65/65`)
- [x] Frontend `tsc`, `vitest` (`5/5`), and `vite build` passing
- [x] Playwright Chrome 10/10 views + full NL E2E passing
- [x] Secret scan clean (`0` hits)
- [x] WAL-consistent SQLite backup implemented
- [x] Historical benchmark artifacts preserved
- [x] Clean install verified in isolated path with spaces
- [x] Corrected 43-criterion acceptance matrix & exact scorecard arithmetic
- [ ] Start Docker Desktop and verify `docker compose up --build` (blocked: daemon offline)
- [ ] Verify hosted GitHub Actions run status after user-authorized push
- [ ] Upgrade pinned `starlette` / `python-dotenv` before any public deployment (`pip-audit` advisories documented)

## Recommended Release Commands (User Review Only — Not Auto-Executed)
```bash
git status
git add -A
git commit -m "chore(release): NEE v2.0.0 closure, WAL backup, budget_aware_v2 eval, and verified audit docs"
git tag -a v2.0.0 -m "Network Evolution Engine v2.0.0"
git push origin main --tags
```
