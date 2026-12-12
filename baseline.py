# baseline.py: the naive version. Sends the WHOLE knowledge base every time.
import argparse, glob, time, json
from llm_client import call_ollama

def load_kb():
    text = ""
    for path in sorted(glob.glob("kb/*")):
        text += open(path, encoding="utf-8").read() + "\n"
    return text

SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer every part of the customer's question concisely using ONLY the knowledge base below. If the answer is not in it, say you are not sure and offer to connect the customer to the support team.
Never give medical advice.
Never claim you checked an order, contacted support, or arranged a refund or replacement.
For a delayed or leaking order, apologize and request the order number; ask for a photo only if the leaking item was received within 48 hours of delivery. Do not promise an outcome.

KNOWLEDGE BASE:
{kb}
"""

def call_llm(system, user):
    """Plug in your provider here (Claude, OpenAI, Gemini, Groq...).
    Must return: (answer_text, input_tokens, output_tokens).
    Most provider responses include token usage; use those numbers."""
    return call_ollama(system, user)

def answer(question):
    kb = load_kb()
    start = time.time()
    text, tok_in, tok_out = call_llm(SYSTEM_PROMPT.format(kb=kb), question)
    return {"question": question, "answer": text,
            "input_tokens": tok_in, "output_tokens": tok_out,
            "latency_s": round(time.time() - start, 2)}

def run_eval(limit=None, output_path="results_baseline.json", questions_path="eval/questions.txt"):
    if limit is not None and limit <= 0:
        raise ValueError("--limit must be a positive integer")
    with open(questions_path, encoding="utf-8") as f:
        questions = [q.strip() for q in f if q.strip()]
    if limit is not None:
        questions = questions[:limit]

    total = len(questions)
    results = []
    run_start = time.time()
    for idx, q in enumerate(questions, 1):
        print(f"[baseline {idx}/{total}] Running: {q}", flush=True)
        res = answer(q)
        results.append(res)
        total_elapsed = time.time() - run_start
        print(
            f"[baseline {idx}/{total}] Done in {res['latency_s']:.2f}s "
            f"(elapsed {total_elapsed:.2f}s) | in={res['input_tokens']} out={res['output_tokens']}",
            flush=True,
        )

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"done: {len(results)} questions in {time.time() - run_start:.2f}s", flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run full-KB baseline evaluation.")
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N questions.")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be a positive integer")
    run_eval(limit=args.limit)
