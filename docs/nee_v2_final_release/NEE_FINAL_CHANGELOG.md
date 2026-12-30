# NEE 2.0 — Final Changelog

- **Phase 5**: Added offline-first deterministic NL intent parser, prompt-injection guardrails, optional safe LLM adapter (`none` default), `/api/agent/nl/*` endpoints, `NaturalLanguagePanel.tsx` inside `CopilotPage.tsx`, and `test_phase5_nl_interface.py`.
- **Phase 6**: Added Argon2id password hashing, DB-backed opaque expiring/revocable sessions, RBAC (`admin`/`operator`/`viewer`), fail-closed remote auth mode, login/API rate limiting, body-size limit (`413`), security headers, `X-Request-ID`, additive SQLite backup/migration helper (`schema_versions`), Docker Compose + Nginx same-origin proxy, GitHub Actions CI, updated `.env.example` & `backend/requirements.txt`, and `test_phase6_security.py`.
- **Phase 7**: Added resumable `scripts/final_scientific_benchmark.py` and generated full **750-run** held-out dataset + frozen 24-run history corpus + ablation + cluster bootstrap CIs in `experiments/nee_v2_final/`.
- **Phase 8**: Generated final 9-slide PowerPoint presentation (`presentation/NEE_Final_Project_Presentation.pptx`), fresh real Chrome screenshots, faculty demo guide, viva Q&A, and complete final release documentation suite.
