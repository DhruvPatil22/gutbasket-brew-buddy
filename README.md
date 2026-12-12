# Daily Brew — Take-Home Project (Part B + Part C)

> **Status: Complete (Part B Local Ollama Evaluation + Part C Local CLI)**
> Part B was evaluated end-to-end on local Ollama (`qwen3.5:4b`, `think=false`, `num_predict=200`, `temperature=0.2`) after earlier paid OpenAI API attempts were rejected for insufficient credits. Part C's offline SQLite-backed CLI (`support_tool/`) and deterministic sample data generator are implemented and locally tested.

## Overview
- **Part B**: Optimize the **Brew Buddy** customer assistant (`baseline.py`) to reduce token cost without degrading answer quality, evaluated on a 15-question test set.
- **Part C**: Build an internal **"Where is my order?"** support tool (`support_tool/`) with search, suggested replies for open tickets, and operational flags.

## Project Structure
- `baseline.py` — Starter naive Brew Buddy implementation wired to `llm_client.py` (full KB per prompt, UTF-8 JSON output)
- `brew_buddy.py` — Optimized Part B assistant wired to `llm_client.py` (narrow order-status bypass + deterministic top-3 KB retrieval)
- `llm_client.py` — Shared local-only Ollama HTTP client using Python's standard library (`qwen3.5:4b` default, `localhost`/`127.0.0.1`/`[::1]` URL allowlist, proxies disabled, `stream=False`, `think=False`, shared `temperature=0.2` and `num_predict=200`, `LLM_PROVIDER=ollama` validation, strict `prompt_eval_count`/`eval_count` checks)
- `requirements.txt` — Documents standard-library-only runtime (no third-party packages required)
- `kb/` — Knowledge base entries:
  - `kb-001.yaml` to `kb-005.yaml`: original starter entries (preserved unmodified).
  - `kb-006.yaml` to `kb-017.yaml`: 12 additional YAML entries covering brewing, storage, caffeine, products, offers, and orders. **Note:** These added entries are illustrative assignment demo data created for evaluation/testing, not verified policies of any real company.
- `eval/` — Evaluation materials for Part B:
  - `eval/questions.txt`: 15 test questions (including medical, off-topic, angry customer, Hinglish, order-status, and unanswerable cases).
  - `eval/expected.md`: 15 concise expected-answer summaries matching `eval/questions.txt` in order.
  - `eval/scorecard.md`: per-question strict manual scoring (`10/15` baseline, `13/15` optimized) against `eval/expected.md`.
  - `eval/test_part_b.py`: mock-based offline unit tests for `llm_client.py`, `baseline.py`, and `brew_buddy.py`.
- `results_baseline.json` & `results_optimized.json` — Saved 15-question outputs from the repeated local `qwen3.5:4b` runs (`num_predict=200`, `think=false`).
- `support_tool/` — Part C "Where is my order?" offline support CLI:
  - `support_tool/orders.csv` & `support_tool/tickets.csv`: original starter rows preserved, deterministically expanded to 1,000 orders and 30 tickets.
  - `support_tool/generate_data.py`: repeatable data generator preserving starter rows and adding fixtures for all 4 statuses, newest-first ordering, and both flags.
  - `support_tool/store.py`: SQLite-indexed lookup, flags, suggested reply templates, and local simulated-send persistence.
  - `support_tool/cli.py`: dependency-free interactive & subcommand CLI.
  - `support_tool/test_support_tool.py`: standard-library offline unit tests.
- `ai-logs/` — Redacted AI session summaries (`ai-logs/session-summary.md` and `ai-logs/redacted-session-log.md`), **not** verbatim transcripts; confidential assignment PDF/OCR content and secrets are excluded (see `session-summary.md` for manual raw-export notes).
- `AGENTS.md` — Project instructions and constraints for AI tools
- `AI_NOTES.md` — Three real AI mistakes caught/fixed and one human decision made against paid cloud API usage
- `.env.example` — Environment variable template (no real keys committed)

## Setup & Running Part B
1. No third-party Python packages or cloud API keys are required (`llm_client.py` uses Python's standard library and local Ollama).
2. Ensure Ollama is running locally at `http://localhost:11434` with `qwen3.5:4b` available (or copy `.env.example` to `.env` to override `LLM_MODEL` / `OLLAMA_URL` while keeping `LLM_PROVIDER=ollama`). Never commit `.env`.
3. Run offline Part B contract & schema checks (no network/Ollama calls):
   ```powershell
   python -B eval/test_part_b.py
   python -B brew_buddy.py --check-routing
   ```
4. Run a quick smoke check first with `--limit N` (or run all 15 questions) against your local Ollama instance:
   ```powershell
   python baseline.py --limit 3
   python brew_buddy.py --limit 3
   # Full 15-question run:
   python baseline.py
   python brew_buddy.py
   ```

## Part B: Measurement Results

Evaluated on all 15 questions in `eval/questions.txt` using **local Ollama (`qwen3.5:4b`)** with identical generation settings across both runners (`stream=false`, `think=false`, `temperature=0.2`, `num_predict=200`). Detailed per-question pass/fail reasons are in [eval/scorecard.md](eval/scorecard.md).

| Version | Avg input tokens (Total) | Avg output tokens (Total) | Est. API cost per 1,000 questions | Avg latency (s) (Total) | Good answers (strict manual, out of 15) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Baseline (`baseline.py`) | **1,290.33** (19,355) | **59.47** (892) | **$0 / ₹0** *(local Ollama; excludes electricity)* | **14.60** (218.96 s) | **10 / 15** *(15 LLM calls)* |
| Mine (`brew_buddy.py`) | **289.20** (4,338) | **52.80** (792) | **$0 / ₹0** *(local Ollama; excludes electricity)* | **9.32** (139.87 s) | **13 / 15** *(13 LLM calls + 2 zero-token bypasses: Q8, Q13)* |

- **Token & latency delta:** `brew_buddy.py` reduced total input tokens by **77.6%** (`19,355` -> `4,338`), total output tokens by **11.2%** (`892` -> `792`), and total latency by **36.1%** (`218.96 s` -> `139.87 s`).
- **Optimization rationale:**
  1. **Deterministic top-3 KB retrieval (`retrieve_kb`)**: Uses normalized keywords, Hinglish/domain aliases, topic overlap, and IDF weighting so ordinary prompts carry at most 3 KB entries instead of all 17.
  2. **Narrow order-status bypass (`is_order_status_question`)**: Intercepts direct English/Hinglish order-tracking questions (Q8, Q13) with a fixed reply asking for the order number (`0` tokens, `0.00 s`), while letting shipping-policy (Q7) and damaged-item/refund complaints (Q11) reach the LLM.
- **Cost formula & honest limits:**
  - `Est. API cost per 1,000 questions = (avg_in * rate_in + avg_out * rate_out) * 1,000 = $0.00` because inference runs locally on Ollama (`rate_in = $0`, `rate_out = $0`), **excluding unmeasured local electricity and hardware wear**. Earlier OpenAI API attempts failed due to insufficient credits.
  - **Scoring & runtime limits:** Scores were graded manually under a strict rubric (all required facts in `eval/expected.md` present and no policy/safety error); `brew_buddy.py` scored `13/15` because `qwen3.5:4b` omitted product prices on Q4 and the `₹80` bundle discount amount on Q6 under concise instructions. Latencies reflect single CPU-only runs on a 16 GB Windows PC and will vary with system load.

## Part C: "Where is my order?" Support Tool (`support_tool/`)

Dependency-free Python CLI backed by local SQLite (`support_tool/support.db`, git-ignored and auto-synced from `orders.csv` / `tickets.csv`).

### How to Run
1. **Regenerate deterministic sample data (optional — already generated, repeatable without duplicates):**
   ```powershell
   python support_tool/generate_data.py
   ```
2. **Search by phone, order ID, or AWB (returns all orders for that customer, newest first):**
   ```powershell
   python support_tool/cli.py --ref-date 2026-11-29T12:00:00 search 9876500011
   python support_tool/cli.py --ref-date 2026-11-29T12:00:00 search DB10231
   python support_tool/cli.py --ref-date 2026-11-29T12:00:00 search DL883201
   ```
3. **List open tickets with latest order, operational flags, and status-based suggested replies:**
   ```powershell
   python support_tool/cli.py --ref-date 2026-11-29T12:00:00 tickets
   ```
4. **Show operational flags (`shipped > 7 days` and `> 1 open ticket`):**
   ```powershell
   python support_tool/cli.py --ref-date 2026-11-29T12:00:00 flags
   ```
5. **Review/edit a suggested reply and save a simulated send locally (interactive or non-interactive):**
   ```powershell
   python support_tool/cli.py --ref-date 2026-11-29T12:00:00 reply --ticket T501 --edit
   ```
6. **Launch interactive menu mode:**
   ```powershell
   python support_tool/cli.py --ref-date 2026-11-29T12:00:00
   ```
7. **Run offline Part C unit tests:**
   ```powershell
   python -B support_tool/test_support_tool.py
   ```

### Important Design Notes & Assumptions
- **What "simulated send" means:** Saving a reply writes a local record (`mode=SIMULATED_LOCAL_ONLY`, `external_delivery=false`) into the local SQLite table `simulated_sends` and `support_tool/simulated_sends.jsonl` (git-ignored). No WhatsApp, email, or external customer notification is ever sent.
- **Shipped-date proxy assumption:** The assignment CSV schema provides `created_at` and no `shipped_at` timestamp. For the *"shipped more than 7 days ago and still not delivered"* flag, `support_tool/store.py` uses `created_at` as a documented proxy (`(ref_date - created_at) > 7 days`) and accepts `--ref-date` so demos and boundary checks are repeatable.

## Part C: Scaling to 1 Lakh Orders
At 1,00,000 orders, linear CSV scans on every lookup would scale as `O(N)` per search. `support_tool/store.py` loads the CSVs into **SQLite** with B-tree indexes so indexed lookups by phone, order ID, or AWB scale as approximately `O(log N + k)`, where `k` is the number of matching rows returned:
- `orders(order_id PRIMARY KEY)` for direct order ID lookup
- `idx_orders_phone_created(customer_phone, created_at DESC, order_id DESC)` for customer lookup already ordered newest first
- `idx_orders_awb(awb)` for AWB tracking lookup
- `idx_orders_status_created(status, created_at)` so the stale-shipped flag scans only the `status = 'shipped'` subset rather than the full table (then checks age > 7 days via the `created_at` proxy)
- `idx_tickets_status_phone(status, customer_phone, created_at DESC)` for open-ticket lookup and multi-ticket aggregation

## What I'd Do Next With Another Week
1. **Tighten numeric fact recall in Brew Buddy (Q4/Q6):** Add lightweight post-checks or explicit prompt reminders to preserve prices and discount amounts when retrieved KB entries contain currency figures, and test whether structured bullet formatting eliminates the 2 remaining strict-rubric misses (`13/15` -> `15/15`).
2. **Connect Brew Buddy order lookups safely to Part C:** Allow authenticated/internal order-number verification against `support_tool/store.py` instead of handoff-only replies once an order ID is provided.
3. **Add automated regression checks for Part B quality:** Run an LLM-as-judge or deterministic fact-presence check alongside unit tests on every prompt/retrieval change.
4. **Upgrade Part C to a lightweight local web UI:** Expose `support_tool/store.py` over a simple local HTTP/HTML view with one-click ticket resolution state (`open` -> `closed`) and real `shipped_at` timestamp tracking in the order schema.
