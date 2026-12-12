# Redacted AI Session Log

> **Document Type:** **Redacted Session Summary** (chronological turn-by-turn summary reconstructed from the visible project conversation — **not** an unredacted verbatim transcript).
> - All sections below marked `[Summary]` are paraphrased summaries rather than verbatim quotes.
> - Content originating from the confidential assignment PDF is omitted and marked `[REDACTED: confidential assignment material]`.
> - Secrets, environment credentials, and personal host file paths are excluded.
> - Raw host transcripts were not read or copied.

---

## Chronological Session Record (2026-12-12, IST)

### 1. Phase 0 — Project Scaffold (`11:31`)
- **User Prompt `[Summary]`:** Start Phase 0 (Part B + Part C). Read the local assignment PDF (`[REDACTED: confidential assignment material]`) solely to verify and reproduce exact starter materials without copying, uploading, or publishing the PDF, pushing to GitHub, or making external API calls. Initialize a local Git repo, create `AGENTS.md`, `README.md`, `AI_NOTES.md`, `.env.example`, `.gitignore`, and directories `kb/`, `eval/`, `ai-logs/`, and `support_tool/`.
- **Work Summary `[Summary]`:** Verified starter materials in the assignment PDF (`[REDACTED: confidential assignment material]`), initialized an empty local Git repository, reproduced starter `baseline.py`, 5 starter KB YAML files (`kb/kb-001.yaml`–`kb/kb-005.yaml`), and starter sample rows in `support_tool/orders.csv` and `support_tool/tickets.csv` (`[REDACTED: confidential assignment material]`). Created `AGENTS.md`, empty `AI_NOTES.md` template, `README.md` (marked in progress), `.env.example`, `.gitignore`, and `.gitkeep` placeholders.
- **Verification Outcome `[Summary]`:** Listed created files and checked `git status --short` (all scaffold entries untracked `??`).

### 2. Phase 1A — Knowledge Base & Evaluation Set (`11:37`)
- **User Decision & Prompt `[Summary]`:** Reviewed the Phase 0 scaffold, noted that `baseline.py` defaulted to platform encoding when writing JSON (flagging UTF-8 verification for Hinglish later), and instructed Phase 1A: add 10–15 illustrative KB YAML files while preserving `kb-001.yaml`–`kb-005.yaml`, create 15 questions in `eval/questions.txt` and 15 summaries in `eval/expected.md`, and update `README.md` with benchmark results marked pending.
- **Work Summary `[Summary]`:** Added 12 illustrative demo KB YAML entries (`kb/kb-006.yaml`–`kb/kb-017.yaml`) covering products, brewing, storage, caffeine, offers, and orders; created `eval/questions.txt` (15 questions across medical, off-topic, angry customer, Hinglish, order-status, and unanswerable categories) and `eval/expected.md` (15 matching summaries); updated `README.md` and marked added KB entries as illustrative demo data.
- **Verification Outcome `[Summary]`:** Confirmed `kb-001.yaml`–`kb-005.yaml` unchanged, verified 15 lines in `eval/questions.txt` and 15 numbered items in `eval/expected.md`, and checked `git status --short`.

### 3. Targeted Fix to `eval/expected.md` Item 11 (`11:40`)
- **User Decision & Prompt `[Summary]`:** Requested editing only item 11 in `eval/expected.md` so a photo within 48 hours of delivery is requested only if the customer has already received the leaking item.
- **Work Summary `[Summary]`:** Updated line 13 (item 11) of `eval/expected.md`; left all other files unchanged.
- **Verification Outcome `[Summary]`:** Read back item 11 and checked `git status --short`.

### 4. Part B Optimization — `brew_buddy.py` (`11:42`)
- **User Prompt `[Summary]`:** Implement `brew_buddy.py` using standard-library Python: deterministic top-3 KB retrieval with Hinglish normalization/aliases, narrow order-status bypass (`0` tokens, not intercepting shipping-policy or damage complaints), injectable `llm_fn` matching `baseline.call_llm`, and the same 5-field return schema as `baseline.answer`.
- **Work Summary `[Summary]`:** Created `brew_buddy.py` preserving KB-only and medical-safety guardrails (`call_llm` kept as `NotImplementedError`; added `--check-routing` dry-run helper).
- **Verification Outcome `[Summary]`:** Ran `python -B brew_buddy.py --check-routing` (questions 8 and 13 bypassed; questions 7 and 11 routed to LLM with `<= 3` KB entries; questions 14–15 retrieved `[]`) and an in-memory mock-callable contract check (`contract_checks=PASS`).

### 5. Revise `ORDER_STATUS_REPLY` in `brew_buddy.py` (`11:46`)
- **User Decision & Prompt `[Summary]`:** Directed revising `ORDER_STATUS_REPLY` so it does not claim a support handoff already occurred or occurs automatically, since no support integration exists.
- **Work Summary `[Summary]`:** Updated `ORDER_STATUS_REPLY` to ask for the order number so the support team can check status once provided.
- **Verification Outcome `[Summary]`:** Reran `--check-routing` (confirming questions 8 and 13 still bypass while 7 and 11 do not), verified `contract_checks=PASS`, and checked `git status --short`.

### 6. Part C — Offline Support CLI (`11:48`)
- **User Decision & Prompt `[Summary]`:** Approved `ORDER_STATUS_REPLY` and instructed building Part C as a dependency-free Python CLI: deterministic generator growing `orders.csv` to ~1,000 rows while preserving starter rows, search by phone/order ID/AWB newest first, open-ticket views with status-based suggested replies (`packed`, `shipped`, `delivered`, `returned`) and editable local simulated sends, operational flags (`shipped > 7 days` via documented `created_at` proxy with configurable reference date, and `> 1` open ticket per customer), fixtures for all flows, and `README.md` documentation.
- **Work Summary `[Summary]`:** Created `support_tool/generate_data.py`, `support_tool/store.py` (SQLite with B-tree indexes), `support_tool/cli.py`, and `support_tool/test_support_tool.py`; updated `.gitignore` (`support_tool/simulated_sends.jsonl`) and `README.md`.
- **Verification Outcome `[Summary]`:** Ran `support_tool/generate_data.py` twice (repeatable `1000` orders and `30` tickets), passed `support_tool/test_support_tool.py` (`4` tests in `0.094s`), and exercised `search`, `tickets`, `flags`, `reply`, and `sends` CLI subcommands with `--ref-date 2026-11-29T12:00:00`.

### 7. Fix SQLite Indexed Search in `support_tool/store.py` (`11:53`)
- **User Decision & Prompt `[Summary]`:** Flagged that `UPPER()` around `order_id` and `awb` in SQL prevented SQLite index usage; requested normalizing input once in Python with direct column equality and adding an `EXPLAIN QUERY PLAN` check.
- **Work Summary `[Summary]`:** Normalized `order_id`, `awb`, and `ticket_id` uppercase on SQLite sync (`sync_version = "2"`), normalized search input once in Python, switched `SEARCH_CUSTOMERS_SQL` and `get_ticket_detail` to direct equality, and added case-insensitive lookup and `test_search_query_plan_uses_indexes` in `support_tool/test_support_tool.py`.
- **Verification Outcome `[Summary]`:** Confirmed `EXPLAIN QUERY PLAN` uses `MULTI-INDEX OR` across `idx_orders_phone_created`, `sqlite_autoindex_orders_1`, and `idx_orders_awb` (and `CUSTOMER_ORDERS_SQL` uses `idx_orders_phone_created` with no `SCAN orders`); passed `5` unit tests in `0.124s`; verified CLI searches for `9876500011`, `db10231`, and `dl883201`.

### 8. Refine Part C Scaling Complexity in `README.md` (`11:58`)
- **User Prompt `[Summary]`:** Update `README.md` scaling complexity to approximately `O(log N + k)` (`k` = matching rows) and note that the stale-shipped flag scans the `shipped` subset using the `status`/`created_at` index.
- **Work Summary `[Summary]`:** Edited `README.md` scaling section only.
- **Verification Outcome `[Summary]`:** Read back updated `README.md` section and checked `git status --short`.

### 9. Idle Turn (`12:01`)
- **User Prompt & Outcome `[Summary]`:** User sent `none`; assistant acknowledged standing by.

### 10. Initial Part B OpenAI Provider Wiring (`12:04`)
- **User Decision & Prompt `[Summary]`:** Requested wiring `baseline.py` and `brew_buddy.py` to a shared OpenAI client defaulting to `gpt-6-luna`, reading `OPENAI_API_KEY` and `LLM_MODEL` from `.env`, failing clearly if usage data is absent, preserving `baseline.py` full-KB behavior with UTF-8 JSON output, and adding mock-based offline tests.
- **Work Summary `[Summary]`:** Created `llm_client.py`, `requirements.txt` (`openai>=1.0.0`), and `eval/test_part_b.py`; wired `baseline.py` (including UTF-8 output) and `brew_buddy.py`; updated `.env.example` and `README.md`.
- **Verification Outcome `[Summary]`:** Offline mocked `eval/test_part_b.py` passed (`7` tests in `0.042s`); `brew_buddy.py --check-routing` and `support_tool/test_support_tool.py` (`5` tests in `0.141s`) passed.

### 11. OpenAI Configuration Corrections (`12:08`)
- **User Decision & Prompt `[Summary]`:** Changed default model to `gpt-6.1-terra`, required `reasoning_effort="none"` and `temperature=0.2`, required `LLM_PROVIDER` validation (`"openai"` only), and restricted token counting strictly to `prompt_tokens` and `completion_tokens`.
- **Work Summary `[Summary]`:** Updated `llm_client.py`, `.env.example`, `README.md`, and `eval/test_part_b.py`.
- **Verification Outcome `[Summary]`:** Confirmed zero `gpt-6-luna` references remained; `eval/test_part_b.py` passed (`8` tests in `0.039s`); `--check-routing` confirmed.

### 12. Live OpenAI Evaluation Attempt (`12:15`)
- **User Prompt `[Summary]`:** Run `python baseline.py` once and `python brew_buddy.py` once using local `.env` without changing code or exposing secrets.
- **Verification Outcome `[Summary]`:** Both runners failed on Q1 with `RuntimeError: OPENAI_API_KEY is not set` (`0` API calls; no result files created). Subsequent live OpenAI attempts outside this chat were later noted by the user as rejected for insufficient credits.

### 13. Switch Part B to Local Ollama (`12:49`)
- **User Decision & Prompt `[Summary]`:** Decided to switch Part B from OpenAI to a local Ollama model (`LLM_PROVIDER=ollama`, `LLM_MODEL=qwen3.5:4b`, `http://localhost:11434/api/chat`) using Python's standard library (`stream=false`, `prompt_eval_count`/`eval_count`) so no content leaves the local machine and no API key is required.
- **Work Summary `[Summary]`:** Replaced OpenAI logic in `llm_client.py` with stdlib `call_ollama`, updated `baseline.py`, `brew_buddy.py`, `requirements.txt`, `.env.example`, `README.md`, and `eval/test_part_b.py` (mocking `load_env_file` so tests never read `.env`).
- **Verification Outcome `[Summary]`:** Offline mocked `eval/test_part_b.py` passed (`9` tests in `0.023s`); `--check-routing` confirmed.

### 14. Enforce Local-Only Ollama URLs, Proxy Disabling, & README Status Fix (`12:53`)
- **User Prompt `[Summary]`:** Allow only `http://localhost`, `http://127.0.0.1`, or `http://[::1]` endpoints; disable environment proxies; allowlist `.env` loading to `LLM_PROVIDER`, `LLM_MODEL`, and `OLLAMA_URL` only (never loading `OPENAI_API_KEY`); and correct `README.md` status (noting earlier OpenAI credit rejections and removing any claim that no API calls were attempted).
- **Work Summary `[Summary]`:** Updated `llm_client.py` (`validate_local_ollama_url`, `ProxyHandler({})`, `ALLOWED_ENV_KEYS`), `README.md`, and `eval/test_part_b.py`.
- **Verification Outcome `[Summary]`:** Offline mocked `eval/test_part_b.py` passed (`11` tests in `0.023s`); `--check-routing` confirmed.

### 15. CPU-Only Usability Improvements (`14:26`)
- **User Prompt `[Summary]`:** Make local Ollama runs practical on a 16 GB CPU-only Windows PC: add flushed per-question progress with question number and elapsed time, add `--limit N` for smoke checks, and reduce shared `num_predict` from `400` to `120`.
- **Work Summary `[Summary]`:** Set `DEFAULT_NUM_PREDICT = 120` and `DEFAULT_TIMEOUT_S = 300` in `llm_client.py`; added `run_eval(limit=...)`, `--limit N`, and progress logging to `baseline.py` and `brew_buddy.py`; updated `eval/test_part_b.py` and `README.md`.
- **Verification Outcome `[Summary]`:** Offline mocked `eval/test_part_b.py` passed (`12` tests in `0.036s`); `--check-routing --limit 5` and `--help` verified.

### 16. Fix Empty Smoke-Run Response (`14:33`)
- **User Decision & Prompt `[Summary]`:** Reported that the local smoke run returned an empty answer; instructed setting top-level `"think": false` in the Ollama `/api/chat` payload (not under `options`) and failing clearly on empty `message.content`.
- **Work Summary `[Summary]`:** Updated `llm_client.py` to send top-level `"think": False` and raise `RuntimeError` on empty/whitespace `message.content`; added corresponding assertions and `test_call_ollama_fails_when_content_empty` in `eval/test_part_b.py`.
- **Verification Outcome `[Summary]`:** Offline mocked `eval/test_part_b.py` passed (`13` tests in `0.035s`); `--check-routing --limit 5` confirmed.

### 17. Review Initial 120-Token Runs & Strengthen Guardrails (`15:17`)
- **User Decision & Prompt `[Summary]`:** Instructed preserving initial `results_baseline.json` and `results_optimized.json` unchanged, raising shared `num_predict` from `120` to `200`, and strengthening `SYSTEM_PROMPT` in both runners (concise multi-part KB-only answers; never claim order checks, support contact, or refund/replacement arrangements; for delayed/leaking orders apologize, request order number, ask for a photo only if received within 48 hours of delivery, and do not promise an outcome).
- **Work Summary `[Summary]`:** Reviewed the 120-token runs (noting mid-sentence/word truncation on Q4 and Q10 and overpromising support phrasing on Q11), raised `DEFAULT_NUM_PREDICT` to `200` in `llm_client.py`, updated `SYSTEM_PROMPT` identically in `baseline.py` and `brew_buddy.py`, added `test_shared_token_limit_and_support_guardrails` in `eval/test_part_b.py`, and marked `README.md` benchmark preliminary pending repeated runs.
- **Verification Outcome `[Summary]`:** Offline mocked `eval/test_part_b.py` passed (`14` tests in `0.058s`); `--check-routing` confirmed; initial result JSONs preserved untouched.

### 18. Final Evaluation Documentation (`15:35`)
- **User Prompt `[Summary]`:** Using the repeated full runs (`results_baseline.json` and `results_optimized.json`), create `eval/scorecard.md` (`13/15` optimized failing Q4/Q6 under strict pass rule), update `README.md` with measured totals, averages, `qwen3.5:4b` settings, 2 zero-token bypasses, and `$0` API cost (excluding unmeasured electricity), fill `AI_NOTES.md`, and add an accurate AI-session log without inventing verbatim transcripts.
- **Work Summary `[Summary]`:** Created `eval/scorecard.md`, updated `README.md` and `AI_NOTES.md`, and created `ai-logs/session-summary.md` (labeled as a summary).
- **Verification Outcome `[Summary]`:** Offline checks passed (`eval/test_part_b.py`: `14` tests in `0.036s`; `support_tool/test_support_tool.py`: `5` tests in `0.112s`); verified `results_baseline.json` (`6884` bytes) and `results_optimized.json` (`6788` bytes) unchanged.

### 19. Scorecard & README Score Correction (`15:41`)
- **User Decision & Prompt `[Summary]`:** Corrected baseline Q5 to `FAIL` (omits required `1:1` dilution ratio) and updated baseline's strict manual score from `11/15` to `10/15` in `eval/scorecard.md` and `README.md`.
- **Work Summary `[Summary]`:** Edited `eval/scorecard.md` and `README.md` only.
- **Verification Outcome `[Summary]`:** Programmatically verified all 15 rows in `eval/scorecard.md` against `results_baseline.json` (`19,355` in / `892` out / `218.96 s`, `10/15` pass) and `results_optimized.json` (`4,338` in / `792` out / `139.87 s`, `13/15` pass).

### 20. Read-Only Pre-Submission Audit (`15:48`)
- **User Prompt `[Summary]`:** Perform a read-only pre-submission audit checking for confidential PDFs, secrets, `.env` ignore coverage, exclusion of `results_*_initial_120.json` backups, required files, and whether `ai-logs/session-summary.md` satisfies the AI-log deliverable.
- **Verification Outcome `[Summary]`:** Confirmed zero PDFs, zero real secrets, and `.env` ignored; flagged that `results_*_initial_120.json` were not yet in `.gitignore`, noted a stale `11/15` reference in `ai-logs/session-summary.md`, and noted uncertainty around whether a summary alone satisfies a raw-transcript requirement.

### 21. `.gitignore` & `session-summary.md` Fixes (`15:51`)
- **User Prompt `[Summary]`:** Add ignore rules for `results_baseline_initial_120.json` and `results_optimized_initial_120.json` while keeping `results_baseline.json` and `results_optimized.json` available, and fix `11/15` to `10/15` in `ai-logs/session-summary.md`.
- **Work Summary `[Summary]`:** Added both `*_initial_120.json` filenames to `.gitignore` and updated line 39 of `ai-logs/session-summary.md`.
- **Verification Outcome `[Summary]`:** `git check-ignore -v` confirmed both `*_initial_120.json` backups are ignored while `results_baseline.json` and `results_optimized.json` remain unignored in `git status --short`.
