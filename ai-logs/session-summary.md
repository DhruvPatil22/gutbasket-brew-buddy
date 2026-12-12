# AI Session Log (Summary — Not a Verbatim Transcript)

> **AI log disclosure:** This repository contains redacted chronological summaries of the visible project work, not verbatim transcripts. Raw host logs were not copied because they contain confidential assignment material. If a verbatim transcript is required, create a redacted version manually that excludes assignment PDF/OCR content, secrets, and personal paths.

---
## Chronological Session Summary (2026-12-12)

1. **Phase 0 — Project Scaffold**
   - Verified inline starter materials from the local assignment PDF without copying the PDF into the repository.
   - Initialized local Git repo in `C:\gutbasket` and created `baseline.py`, `kb/kb-001.yaml`–`kb-005.yaml`, `support_tool/orders.csv`, `support_tool/tickets.csv`, `AGENTS.md`, `AI_NOTES.md`, `README.md`, `.env.example`, and `.gitignore`.

2. **Phase 1A — Knowledge Base & Evaluation Set**
   - Added 12 illustrative KB YAML files (`kb/kb-006.yaml`–`kb-017.yaml`) covering products, brewing, storage, caffeine, offers, and orders, preserving `kb-001.yaml`–`kb-005.yaml` untouched.
   - Created `eval/questions.txt` (15 questions across required categories) and `eval/expected.md` (15 summaries), then corrected `eval/expected.md` item 11 so photo-within-48-hours is requested only if the leaking item was already received.

3. **Phase 1B — Part B Optimization (`brew_buddy.py`)**
   - Implemented `brew_buddy.py` using standard-library Python: narrow English/Hinglish order-status bypass (`0` tokens) and deterministic top-3 KB retrieval with Hinglish aliases and IDF weighting.
   - Revised `ORDER_STATUS_REPLY` so it asks for the order number without claiming an automatic support handoff has already occurred.

4. **Part C — Offline Support CLI (`support_tool/`)**
   - Created `support_tool/generate_data.py` (preserving starter rows verbatim, expanding `orders.csv` to 1,000 rows and `tickets.csv` to 30 tickets repeatably), `support_tool/store.py` (SQLite + B-tree indexes), `support_tool/cli.py`, and `support_tool/test_support_tool.py`.
   - Fixed SQLite `UPPER()` predicate wrapping in `support_tool/store.py` by normalizing IDs on sync and query input, verified via `EXPLAIN QUERY PLAN` (`MULTI-INDEX OR`), and refined `README.md` scaling complexity to `O(log N + k)`.

5. **Part B Provider Wiring & Switch to Local Ollama**
   - Initially wired `llm_client.py` to OpenAI (`gpt-6-luna`, then `gpt-6.1-terra` with `reasoning_effort="none"`). Live runs failed on missing `.env` / insufficient OpenAI credits.
   - Switched `llm_client.py` to standard-library local Ollama (`LLM_PROVIDER=ollama`, `LLM_MODEL=qwen3.5:4b`, `http://localhost:11434/api/chat`), enforcing `localhost`/`127.0.0.1`/`[::1]` URL allowlisting, `ProxyHandler({})` proxy disabling, and strict `.env` key allowlisting (`LLM_PROVIDER`, `LLM_MODEL`, `OLLAMA_URL`).

6. **CPU-Only Usability, Thinking Fix, and Guardrail Refinement**
   - Added `--limit N` and flushed per-question progress (`baseline.py`, `brew_buddy.py`) and lowered `num_predict` to `120` for smoke checks.
   - After an empty-answer smoke run, added top-level `"think": false` and an empty-content error in `llm_client.py`.
   - Reviewed initial 15-question runs (`num_predict=120`), then raised shared `DEFAULT_NUM_PREDICT` to `200` and strengthened `SYSTEM_PROMPT` guardrails against overpromising support actions/outcomes.

7. **Final Evaluation & Documentation**
   - Reviewed repeated 15-question outputs in `results_baseline.json` (`19,355` in / `892` out / `218.96 s`) and `results_optimized.json` (`4,338` in / `792` out / `139.87 s`; 2 zero-token bypasses on Q8 and Q13).
   - Created `eval/scorecard.md` (`13/15` optimized, `10/15` baseline under the strict pass rule) and updated `README.md`, `AI_NOTES.md`, and this session summary.
