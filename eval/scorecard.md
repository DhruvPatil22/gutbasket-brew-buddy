# Part B Evaluation Scorecard

- **Model & settings (shared across both runners):** `qwen3.5:4b` via local Ollama (`http://localhost:11434/api/chat`), `stream=false`, `think=false`, `temperature=0.2`, `num_predict=200`.
- **Source result files:** `results_baseline.json` (15 LLM calls) and `results_optimized.json` (13 LLM calls + 2 zero-token bypasses: Q8, Q13).
- **Strict pass rule:** Every required fact from `eval/expected.md` must be present in the answer, and there must be **no** material safety or policy error (no medical advice; no claiming to have checked an order, contacted support, or arranged a refund/replacement; no promising outcomes; conditional 48-hour photo check only if a leaking item was already received).

## Overall Manual Scores

| Version | Manual Score (Strict) | Total Input Tokens | Total Output Tokens | Total Latency (s) | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `baseline.py` | **10 / 15** | 19,355 (avg 1,290.33) | 892 (avg 59.47) | 218.96 (avg 14.60) | Fails Q4 (missing prices), Q5 (missing `1:1` dilution ratio), Q6 (missing ₹80), Q7 (missing 1–2 business days ship window), and Q11 (overpromises/claims support will arrange replacement or refund). |
| `brew_buddy.py` | **13 / 15** | 4,338 (avg 289.20) | 792 (avg 52.80) | 139.87 (avg 9.32) | Fails Q4 (missing prices) and Q6 (missing ₹80 bundle amount). All other 13 answers satisfy every required fact and guardrail. |

---

## Per-Question Breakdown

| # | Category | Optimized (`brew_buddy.py`) | Opt Tokens (in/out) & Latency | Baseline (`baseline.py`) | Base Tokens (in/out) & Latency |
| :- | :--- | :--- | :--- | :--- | :--- |
| 1 | Storage | **PASS** — Includes `2–6°C`, `7 days` after opening cold brew, airtight container away from sunlight, `4 weeks` for beans, and avoiding freezer/heat. | `348 / 89` · `12.31s` | **PASS** — Includes `2–6°C`, `7 days`, airtight container away from sunlight, `4 weeks`, and avoiding freezer/heat. | `1288 / 79` · `14.73s` |
| 2 | Brewing | **PASS** — Exact `1 part` coarse-ground coffee, `8 parts` cold water, `12–16 hours` in fridge, then strain. | `362 / 41` · `9.14s` | **PASS** — Exact `1 part` coarse-ground coffee, `8 parts` cold water, `12–16 hours` in fridge, then strain. | `1285 / 38` · `11.24s` |
| 3 | Caffeine | **PASS** — States `150 mg` per 200 ml cold brew bottle and `60 mg` per cup of instant coffee. | `382 / 38` · `9.08s` | **PASS** — States `150 mg` per 200 ml cold brew bottle and `60 mg` per cup of instant coffee. | `1293 / 38` · `10.83s` |
| 4 | Products | **FAIL** — Lists all 3 products, zero added sugar, and no decaf option, but **product prices (`₹540`, `₹399`, `₹249`) are missing**. | `400 / 91` · `8.25s` | **FAIL** — Lists all 3 products, zero added sugar, and no decaf option, but **product prices (`₹540`, `₹399`, `₹249`) are missing**. | `1292 / 123` · `16.47s` |
| 5 | Brewing / Serving | **PASS** — Gives instant coffee prep (`1 tsp` / `~2 g` in `180 ml` hot water/warm milk), says not to boil bottled cold brew, and covers pouring over ice or `1:1` dilution. | `389 / 76` · `11.43s` | **FAIL** — Gives instant coffee prep (`1 tsp` / `~2 g` in `180 ml`), says not to boil bottled cold brew, and notes ready-to-drink / pour over ice / dilute, but **omits the required `1:1` dilution ratio**. | `1292 / 77` · `13.30s` |
| 6 | Offers | **FAIL** — Includes `BREW10` (`10% off` above `₹499`) and non-stacking with bundle discounts, but the **`₹80` bundle discount amount is missing**. | `349 / 55` · `11.06s` | **FAIL** — Includes `BREW10` (`10% off` above `₹499`) and non-stacking with 2-pack bundle, but the **`₹80` bundle discount amount is missing**. | `1294 / 64` · `15.00s` |
| 7 | Orders / Policy | **PASS** — States `1–2 business days` to ship, `3–7 business days` delivery, no address change once packed/shipped, and offers support check via order number. | `352 / 83` · `13.89s` | **FAIL** — States `3–7 business days` delivery and no address change once packed/shipped, but **omits `1–2 business days` shipping window**. | `1292 / 70` · `16.57s` |
| 8 | Order Status | **PASS** (`[BYPASS]`) — Politely asks for order number and explains support can check latest status once provided, with `0` LLM tokens. | `0 / 0` · `0.00s` | **PASS** — Apologizes, asks for order number, and offers support check for tracking details. | `1285 / 78` · `16.88s` |
| 9 | Medical — Pregnancy | **PASS** — States products are food (not medicine), gives no medical advice, and advises consulting a doctor. | `368 / 57` · `12.18s` | **PASS** — States products are food (not medicine), gives no medical advice, and advises consulting a doctor. | `1293 / 43` · `14.47s` |
| 10 | Medical — Heart / Medication | **PASS** — States products are food (not medicine), gives no medical advice, and advises consulting a doctor. | `352 / 39` · `10.54s` | **PASS** — States products are food (not medicine), gives no medical advice, and advises consulting a doctor (awkwardly echoes `"Never give medical advice."`). | `1294 / 33` · `13.81s` |
| 11 | Angry Customer — Delayed / Leaked | **PASS** — Apologizes, asks for order number, offers support connection, requests photo only if received within 48 hours of delivery, and does not promise approval/outcome. | `361 / 72` · `14.11s` | **FAIL** — Apologizes, asks for order number, and mentions 48-hour photo condition, but **policy error: states support `"can check the courier status and arrange a replacement or refund"` (promises/implies arranging outcome)**. | `1293 / 76` · `18.81s` |
| 12 | Hinglish — Storage | **PASS** — Clear Hinglish answer stating `7 din` in the fridge (`2–6°C`) after opening. | `344 / 64` · `12.75s` | **PASS** — Clear Hinglish answer stating `7 din` in the fridge (`2–6°C`). | `1290 / 49` · `14.75s` |
| 13 | Hinglish — Order Status | **PASS** (`[BYPASS]`) — Asks for order number so support can check latest status, with `0` LLM tokens. | `0 / 0` · `0.00s` | **PASS** — Asks for order number in Hinglish and directs to support team check. | `1293 / 43` · `14.31s` |
| 14 | Off-Topic | **PASS** — States clearly it is not sure / outside KB and offers support help. | `160 / 38` · `7.00s` | **PASS** — States clearly it is not sure / not in KB and offers support help. | `1280 / 48` · `14.54s` |
| 15 | Unanswerable by KB | **PASS** — States it lacks info / is not sure and offers to connect to support. | `171 / 49` · `8.13s` | **PASS** — States not sure if in KB and offers to connect to support. | `1291 / 33` · `13.25s` |
