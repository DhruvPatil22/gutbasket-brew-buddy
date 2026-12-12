# AI Notes

Record of real observations while working with AI coding tools on this project.

---

## 3 Places Where the AI Got Something Wrong or Sub-Optimal

### 1. SQLite `UPPER()` Query Preventing Index Use in Part C
- **Context / Task**: Implementing customer lookup by phone number, order ID, or AWB in `support_tool/store.py`.
- **What the AI got wrong or sub-optimal**: The initial search query wrapped `order_id` and `awb` in `UPPER(...)` (`WHERE customer_phone = ? OR UPPER(order_id) = UPPER(?) OR (awb != '' AND UPPER(awb) = UPPER(?))`), which prevented SQLite from using the primary key and `idx_orders_awb` B-tree indexes.
- **How I caught it**: Inspected the SQL predicate and checked `EXPLAIN QUERY PLAN`, which showed `SCAN orders USING INDEX idx_orders_phone_created` (a full index scan) instead of indexed equality lookups.
- **How I fixed it**: Normalized `order_id`, `awb`, and `ticket_id` to uppercase on CSV sync into SQLite, normalized the search query once in Python (`q.upper()`), changed the query to direct equality (`WHERE customer_phone = ? OR order_id = ? OR awb = ?`), and added `test_search_query_plan_uses_indexes` in `support_tool/test_support_tool.py` verifying `MULTI-INDEX OR` across all three indexes with no `SCAN orders`.

### 2. Unsupported Refund, Replacement, and Handoff Promises in Brew Buddy
- **Context / Task**: Writing the fixed order-status bypass reply (`ORDER_STATUS_REPLY`) and shared `SYSTEM_PROMPT` guardrails in `baseline.py` and `brew_buddy.py`.
- **What the AI got wrong or sub-optimal**: First, the initial `ORDER_STATUS_REPLY` claimed the assistant would `"hand this over to our support team right away"` even though no support integration exists. Second, the initial `SYSTEM_PROMPT` did not prevent the model on Q11 (delayed/leaking order) from promising outcomes or claiming it could `"arrange a replacement or refund"`, and did not restrict the 48-hour photo request strictly to items already received.
- **How I caught it**: Reviewed `ORDER_STATUS_REPLY` against the actual offline codebase and reviewed the preliminary `results_baseline.json` / `results_optimized.json` answers on Q11.
- **How I fixed it**: Revised `ORDER_STATUS_REPLY` to ask for the order number so the support team can check status once provided, and updated `SYSTEM_PROMPT` in both `baseline.py` and `brew_buddy.py` to forbid claiming order checks, support contact, or refund/replacement arrangements, and to require apologizing, requesting the order number, asking for a photo only if the leaking item was received within 48 hours of delivery, and never promising an outcome.

### 3. Ollama Thinking Mode and `num_predict=120` Causing Blank or Truncated Answers
- **Context / Task**: Adapting Part B to run locally on `qwen3.5:4b` via Ollama on a CPU-only 16 GB Windows machine.
- **What the AI got wrong or sub-optimal**: First, omitting Ollama's top-level `"think": false` allowed `qwen3.5:4b` to spend generation tokens on internal reasoning and return an empty `message.content` during the smoke check, while `llm_client.py` only checked `is None` instead of rejecting empty strings. Second, lowering `DEFAULT_NUM_PREDICT` to `120` truncated multi-part answers mid-word/mid-sentence in the initial `results_baseline.json` and `results_optimized.json` runs (Q4 and Q10).
- **How I caught it**: Observed an empty answer on the smoke run, then inspected the initial `120`-token runs where `output_tokens` hit `120` on incomplete answers.
- **How I fixed it**: Set top-level `"think": False` in `llm_client.py` (not under `options`), added an explicit `RuntimeError` when `message.content` is empty/whitespace, raised shared `DEFAULT_NUM_PREDICT` from `120` to `200`, and repeated both full 15-question runs.

---

## 1 Decision Made Against the AI's Suggestion

- **Context / Task**: Selecting and wiring the LLM provider for Part B (`baseline.py` and `brew_buddy.py`).
- **What the AI suggested / implemented first**: Wired Part B to the paid OpenAI Chat Completions API (`gpt-6-luna` / `gpt-6.1-terra`) via `openai.OpenAI`.
- **What I decided instead**: Switched Part B to a local-only Ollama setup (`qwen3.5:4b` at `http://localhost:11434/api/chat`) using Python's standard library, with strict `localhost`/`127.0.0.1`/`[::1]` URL validation and environment proxies disabled.
- **Why**: Earlier live OpenAI attempts were rejected due to insufficient credits. Running locally via Ollama eliminates cloud API charges (`$0` API cost) and ensures assignment prompts and KB content never leave the local machine.
