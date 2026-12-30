# NEE 2.0 — Current Source Evidence

- **Git Commit**: `e878f49988c5deb19227408b7ab13a057174cf22` (`30DECNight`), `181` tracked files, clean working tree.
- **Astra Phase 3.5 Evidence**:
  - `docs/nee_v2_phase3_5/VERIFICATION.md`
  - `docs/nee_v2_phase3_5/verification.sha256`
  - `backend/app/tests/test_phase35_correctness.py` (16 passing tests)
  - `backend/requirements-browser.txt` (`playwright==1.56.0`)
  - `scripts/browser_validation.py` (10/10 views passed live on Chrome `159.0.8154.113`)
- **Astra Phase 4 Evidence**:
  - `backend/app/services/agent/history.py` (272 lines — `context_key`, `describe`, `similarity`, `retrieve`, `apply_evidence`, `plan_from_history`)
  - `backend/app/tests/test_phase4_history.py` (6 passing tests)
  - `frontend/src/components/HistoryEvidence.tsx` (75 lines)
  - `experiments/nee_v2_phase4_history/manifest.json` & `runs.json` (21 runs, SHA-256 MATCH)
  - `docs/nee_v2_phase4/NEE_PHASE4_CHATGPT_HANDOVER.md`
- **No Phase 5 / LLM Evidence**: Repo-wide search of `backend/app` and `frontend/src` returned **0** hits for `openai`, `anthropic`, `gemini`, `langchain`, `langgraph`, `ollama`, `chatbot`, `prompt`, `NotImplementedError`, `TODO:`, or `FIXME:`.
