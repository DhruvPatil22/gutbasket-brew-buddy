# AGENTS.md

Project instructions and constraints for AI coding assistants working in this repository.

## Scope & Current State
- **Selected parts**: Part B (Brew Buddy assistant optimization & evaluation) + Part C ("Where is my order?" internal support tool).
- **Current state**: Part B (`baseline.py`, `brew_buddy.py`, `llm_client.py`) and Part C (`support_tool/`) are implemented, local Ollama evaluations (`qwen3.5:4b`, `think=false`, `num_predict=200`, `temperature=0.2`) and offline tests are complete, and project documentation (`README.md`, `eval/scorecard.md`, `AI_NOTES.md`, `ai-logs/`) is written.
- **Git / submission state**: Changes are local only in `C:\gutbasket`; no Git commit, remote configuration, push, or submission has happened yet.

## Repository Structure
- `baseline.py` — Supplied starter naive Brew Buddy runner wired to `llm_client.py` (full KB per prompt, UTF-8 JSON output; starter logic preserved).
- `brew_buddy.py` — Optimized Part B assistant wired to `llm_client.py` (narrow order-status bypass + deterministic top-3 KB retrieval).
- `llm_client.py` — Shared local-only Ollama HTTP client (`qwen3.5:4b` default, `localhost`/`127.0.0.1`/`[::1]` URL allowlist, environment proxies disabled, `stream=False`, `think=False`, shared `temperature=0.2` and `num_predict=200`, strict `prompt_eval_count`/`eval_count` checks).
- `requirements.txt` — Notes standard-library-only runtime (no third-party packages required).
- `kb/` — Knowledge base entries (`kb-001.yaml`–`kb-005.yaml` preserved starter entries; `kb-006.yaml`–`kb-017.yaml` illustrative assignment demo entries).
- `eval/` — `questions.txt` (15 test questions), `expected.md` (15 expected-answer summaries), `scorecard.md` (strict manual scoring: `10/15` baseline, `13/15` optimized), and `test_part_b.py` (mocked offline tests).
- `results_baseline.json` & `results_optimized.json` — Measured 15-question evaluation outputs from local `qwen3.5:4b` runs (`results_*_initial_120.json` backups are git-ignored).
- `support_tool/` — Part C offline SQLite-backed CLI (`orders.csv` expanded to 1,000 rows and `tickets.csv` to 30 rows with starter rows preserved, `generate_data.py`, `store.py`, `cli.py`, `test_support_tool.py`).
- `ai-logs/` — Redacted session summaries (`session-summary.md`, `redacted-session-log.md`), **not** raw verbatim transcripts. Must never include confidential PDF/OCR content, secrets, or `.env` values.
- `AI_NOTES.md` — Three real AI mistakes caught/fixed and the user's decision to switch from paid OpenAI API usage to local Ollama.
- `README.md` — Setup instructions, honest Part B benchmark table, Part C CLI guide, and 1-lakh-orders scaling notes.
- `.env.example` & `.gitignore` — Safe local configuration template and ignore rules (`.env`, `*.db`, `support_tool/simulated_sends.jsonl`, `results_*_initial_120.json`).

## Non-Negotiable Constraints
1. **Keep starter materials and measured results intact**:
   - Preserve `baseline.py`'s full-KB starter behavior and structure; compare `brew_buddy.py` against it under identical generation settings.
   - Preserve the 5 starter KB entries (`kb-001.yaml`–`kb-005.yaml`) and the original sample rows in `support_tool/orders.csv` and `support_tool/tickets.csv`.
   - Preserve `results_baseline.json` and `results_optimized.json` intact as the measured evaluation outputs.
2. **Use local-only Ollama and protect secrets & confidentiality**:
   - Run Part B strictly against local Ollama (`LLM_PROVIDER=ollama`, `http://localhost` / `http://127.0.0.1` / `http://[::1]` only, proxies disabled) with only `LLM_PROVIDER`, `LLM_MODEL`, and `OLLAMA_URL` loaded from `.env`.
   - Never hardcode, log, or load API keys or secrets (including `OPENAI_API_KEY`) into code, docs, CSVs, or `ai-logs/`.
   - Never copy, publish, or commit the confidential assignment PDF or PDF/OCR excerpts anywhere in the repository or `ai-logs/`.
   - Do not commit, publish, or push to GitHub or any external service unless explicitly instructed by the user.
3. **Require honest measurements**:
   - Report only real, observed token counts (`prompt_eval_count`, `eval_count`), latencies, `$0` local API cost (noting unmeasured electricity/hardware), and strict manual scores from actual runs.
   - Never fabricate or extrapolate benchmark numbers, test results, or verbatim AI transcripts.
4. **Medical, factual, and support-handoff guardrails**:
   - Brew Buddy must answer concisely using only the knowledge base and never give medical advice.
   - Neither Brew Buddy nor the Part C support tool has a live support-handoff integration or external messaging integration: the support tool saves simulated replies locally only, and Brew Buddy may offer support follow-up/ask for an order number (plus a conditional 48-hour photo check only if a leaking item was already received) without ever claiming a handoff, order check, refund, or replacement has already happened or is guaranteed.
