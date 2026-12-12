"""Optimized Brew Buddy assistant built on top of baseline.py.

Cost optimizations implemented (standard-library Python only):
1. Narrow order-status bypass: detects direct order-tracking / order-status
   queries (English and Hinglish) and returns a fixed support-handoff reply
   without calling the LLM (0 input/output tokens).
2. Deterministic KB retrieval: for all other queries, scores kb/*.yaml entries
   with normalized keywords, Hinglish/domain aliases, topic matching, and IDF
   weighting, sending at most the top 3 entries instead of the entire KB.
"""

import argparse
import glob
import json
import math
import os
import re
import time

from llm_client import call_ollama

# Preserve the shared KB-only, medical-safety, and support-response guardrails.
SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer every part of the customer's question concisely using ONLY the knowledge base below. If the answer is not in it, say you are not sure and offer to connect the customer to the support team.
Never give medical advice.
Never claim you checked an order, contacted support, or arranged a refund or replacement.
For a delayed or leaking order, apologize and request the order number; ask for a photo only if the leaking item was received within 48 hours of delivery. Do not promise an outcome.

KNOWLEDGE BASE:
{kb}
"""

ORDER_STATUS_REPLY = (
    "I'd be happy to help you get an update on your order. Please share your "
    "order number (for example, DB10231) so our support team can check the "
    "latest shipping and courier status once you provide it."
)

# Common English and Hinglish filler words excluded from retrieval scoring so
# shared phrasing does not crowd out specific product/policy keywords.
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "did", "do", "does", "for", "from", "had", "has", "have", "he",
    "her", "his", "how", "i", "if", "in", "into", "is", "it", "its", "just",
    "me", "my", "no", "not", "of", "on", "once", "one", "or", "our", "out",
    "per", "she", "so", "some", "that", "the", "their", "them", "then",
    "there", "these", "they", "this", "to", "up", "us", "was", "we", "were",
    "what", "when", "where", "which", "who", "will", "with", "would", "you",
    "your",
    # Hinglish / conversational filler words
    "abhi", "bhai", "hai", "hain", "hua", "hui", "ke", "ka", "ki", "ko",
    "kya", "mein", "mera", "meri", "mere", "nahi", "se", "tak", "yaar",
}

# Normalization aliases expand Hinglish words and common customer synonyms into
# canonical KB terms without requiring embeddings or external NLP packages.
TOKEN_ALIASES = {
    # Hinglish storage / shelf-life terms (e.g. Q12)
    "kholne": {"open", "opened"},
    "khola": {"open", "opened"},
    "khole": {"open", "opened"},
    "baad": {"after"},
    "fridge": {"fridge", "refrigerated"},
    "kitne": {"days", "long"},
    "kitna": {"days", "long"},
    "din": {"days", "day"},
    "chalega": {"finish", "within", "storage", "refrigerated"},
    "chalegi": {"finish", "within", "storage", "refrigerated"},
    "rahega": {"finish", "within", "storage"},
    "tikega": {"finish", "within", "storage"},
    # Hinglish order / status terms (e.g. Q13)
    "deliver": {"deliver", "delivery", "ship", "arrived"},
    "kaise": {"check", "status"},
    "kahan": {"where", "status", "order"},
    "pahuncha": {"deliver", "delivery", "order"},
    "wapas": {"refund", "return"},
    "paise": {"refund", "money"},
    # English domain synonyms
    "store": {"storage", "refrigerated", "container", "sealed"},
    "keep": {"storage", "refrigerated", "finish", "within"},
    "last": {"finish", "within", "storage"},
    "expire": {"finish", "within", "best-before"},
    "make": {"brew", "brewing", "mix", "steep", "stir"},
    "prepare": {"brew", "brewing", "stir", "pour"},
    "recipe": {"brew", "brewing", "mix", "steep"},
    "heat": {"boil", "hot", "warm"},
    "warm": {"hot", "warm", "boil"},
    "price": {"product", "sell", "pack", "bag", "jar"},
    "cost": {"product", "sell", "pack", "bag", "jar"},
    "buy": {"product", "sell", "offer"},
    "sell": {"product", "sell"},
    "discount": {"offer", "discount", "code", "bundle"},
    "coupon": {"offer", "code", "promo", "discount"},
    "promo": {"offer", "code", "promo", "discount"},
    "combine": {"combine", "bundle", "offer", "code"},
    "stack": {"combine", "bundle", "offer", "code"},
    "shipping": {"ship", "delivery", "order"},
    "delivery": {"delivery", "ship", "order"},
    "delayed": {"delay", "transit", "courier", "order"},
    "delay": {"delay", "transit", "courier", "order"},
    "leaked": {"leaking", "damaged", "refund", "replacement"},
    "leak": {"leaking", "damaged", "refund", "replacement"},
    "broken": {"damaged", "refund", "replacement"},
    "refund": {"refund", "replacement", "damaged"},
    "money": {"refund", "replacement"},
    "change": {"update", "address", "packed", "order"},
    "modify": {"update", "address", "packed", "order"},
    "pregnant": {"pregnancy", "health", "safety", "doctor"},
    "pregnancy": {"pregnancy", "health", "safety", "doctor"},
    "medicine": {"medication", "health", "safety", "doctor"},
    "medication": {"medication", "health", "safety", "doctor"},
    "heart": {"heart", "health", "safety", "doctor"},
    "blood": {"medication", "heart", "health", "safety", "doctor"},
    "pressure": {"medication", "heart", "health", "safety", "doctor"},
    "safe": {"health", "safety", "doctor", "medical"},
    "cafes": {"cafe"},
}

KEY_PHRASES = (
    "cold brew",
    "instant coffee",
    "coffee beans",
    "heart condition",
    "blood pressure",
    "order number",
    "delivery time",
    "business days",
    "discount code",
    "bundle discount",
    "free shipping",
)

# Narrow order-status patterns: match direct tracking/arrival inquiries without
# catching general shipping-policy questions ("how long does delivery take")
# or damaged-item/refund complaints ("leaked", "money back") that need tailored KB help.
ORDER_STATUS_PATTERNS = (
    re.compile(r"\bwhere(?:'s| is)?\s+my\s+order\b", re.I),
    re.compile(r"\border\s+status\b", re.I),
    re.compile(r"\bstatus\s+of\s+(?:my\s+)?order\b", re.I),
    re.compile(r"\b(?:check|track)\s+(?:my\s+)?order\b", re.I),
    re.compile(r"\bmy\s+order\s+(?:has\s+not|hasn't|didn't|did\s+not)\s+(?:arrive|arrived|come|delivered)\b", re.I),
    re.compile(r"\bsupposed\s+to\s+arrive\b", re.I),
    re.compile(r"\border\s+db\d+\b", re.I),
    # Hinglish order-status phrases
    re.compile(r"\bmera\s+order\b.*\b(?:nahi\s+(?:aaya|aya|deliver|mila)|kahan|status)\b", re.I),
    re.compile(r"\border\s+abhi\s+tak\b.*\b(?:nahi|deliver|status)\b", re.I),
    re.compile(r"\bdeliver\s+nahi\s+hua\b", re.I),
    re.compile(r"\bstatus\s+kaise\s+check\b", re.I),
)

ORDER_STATUS_EXCLUSIONS = re.compile(
    r"\b(?:how\s+long|usually\s+take|shipping\s+policy|delivery\s+time|"
    r"change\s+(?:my\s+)?address|cancel|refund|money\s+back|leak(?:ed|ing)?|"
    r"damaged|broken|missing\s+item)\b",
    re.I,
)


def _normalize_token(token):
    """Apply lightweight suffix trimming so singular/plural/tense variants align."""
    for suffix in ("ing", "ed", "es", "s"):
        if len(token) > 4 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def _tokenize(text, expand_aliases=False):
    """Extract normalized tokens while stripping the brand name 'daily brew'."""
    cleaned = re.sub(r"\bdaily\s+brew\b", " ", text.lower())
    raw_tokens = re.findall(r"[a-z0-9]+", cleaned)
    tokens = []
    for raw in raw_tokens:
        if raw in STOPWORDS:
            continue
        norm = _normalize_token(raw)
        if norm not in STOPWORDS:
            tokens.append(norm)
        if expand_aliases:
            aliases = set(TOKEN_ALIASES.get(raw, ())) | set(TOKEN_ALIASES.get(norm, ()))
            for alias in aliases:
                alias_norm = _normalize_token(alias)
                if alias_norm not in STOPWORDS:
                    tokens.append(alias_norm)
    return tokens


def load_kb_entries(kb_glob="kb/*"):
    """Load and parse structured entries from kb/*.yaml using stdlib only."""
    entries = []
    for path in sorted(glob.glob(kb_glob)):
        if os.path.isdir(path):
            continue
        with open(path, encoding="utf-8") as f:
            content = f.read().strip()
        if not content:
            continue

        parsed = []
        current = None
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("- id:"):
                if current:
                    parsed.append(current)
                current = {
                    "id": stripped.split(":", 1)[1].strip(),
                    "topic": "",
                    "text": "",
                    "source": path,
                    "lines": [line],
                }
            elif current is not None:
                current["lines"].append(line)
                if stripped.startswith("topic:"):
                    current["topic"] = stripped.split(":", 1)[1].strip()
                elif stripped.startswith("text:"):
                    current["text"] = stripped.split(":", 1)[1].strip()
                elif stripped and current["text"]:
                    current["text"] += " " + stripped
        if current:
            parsed.append(current)

        if not parsed:
            parsed.append({
                "id": os.path.basename(path),
                "topic": "",
                "text": content,
                "source": path,
                "lines": content.splitlines(),
            })

        for item in parsed:
            item["raw"] = "\n".join(item.pop("lines")).strip()
            entries.append(item)
    return entries


def is_order_status_question(question):
    """Return True only for direct order-status/tracking inquiries."""
    if ORDER_STATUS_EXCLUSIONS.search(question):
        return False
    return any(pattern.search(question) for pattern in ORDER_STATUS_PATTERNS)


def retrieve_kb(question, entries=None, max_entries=3):
    """Return up to max_entries KB dicts ranked by deterministic keyword+IDF score."""
    if entries is None:
        entries = load_kb_entries()
    if not entries or max_entries <= 0:
        return []

    query_tokens = set(_tokenize(question, expand_aliases=True))
    if not query_tokens:
        return []

    query_lower = re.sub(r"\bdaily\s+brew\b", " ", question.lower())

    # Precompute document token sets and inverse document frequencies across KB.
    doc_tokens_list = []
    doc_freq = {}
    for entry in entries:
        doc_tokens = set(_tokenize(f"{entry['topic']} {entry['text']}", expand_aliases=False))
        doc_tokens_list.append(doc_tokens)
        for tok in doc_tokens:
            doc_freq[tok] = doc_freq.get(tok, 0) + 1

    num_docs = len(entries)
    scored = []
    for idx, (entry, doc_tokens) in enumerate(zip(entries, doc_tokens_list)):
        overlap = query_tokens & doc_tokens
        if not overlap:
            continue

        score = sum(math.log((num_docs + 1) / (doc_freq[t] + 1)) + 1.0 for t in overlap)

        topic_tokens = set(_tokenize(entry["topic"], expand_aliases=False))
        score += 1.5 * len(query_tokens & topic_tokens)

        entry_lower = entry["text"].lower()
        for phrase in KEY_PHRASES:
            if phrase in query_lower and phrase in entry_lower:
                score += 1.5

        scored.append((score, -idx, entry))

    scored.sort(reverse=True)
    return [item[2] for item in scored[:max_entries]]


def build_system_prompt(entries):
    """Format SYSTEM_PROMPT using only the retrieved KB entries."""
    if entries:
        kb_text = "\n".join(entry["raw"] for entry in entries)
    else:
        kb_text = "(No relevant knowledge base entries found.)"
    return SYSTEM_PROMPT.format(kb=kb_text)


def call_llm(system, user):
    """Call shared local Ollama client matching baseline.call_llm's contract.

    Must return: (answer_text, input_tokens, output_tokens).
    Inject a custom callable into answer(..., llm_fn=...) for testing.
    """
    return call_ollama(system, user)


def answer(question, llm_fn=None, entries=None, max_entries=3):
    """Answer a customer question using order-status bypass or top-K KB retrieval."""
    start = time.time()

    if is_order_status_question(question):
        return {
            "question": question,
            "answer": ORDER_STATUS_REPLY,
            "input_tokens": 0,
            "output_tokens": 0,
            "latency_s": round(time.time() - start, 2),
        }

    retrieved = retrieve_kb(question, entries=entries, max_entries=max_entries)
    system_prompt = build_system_prompt(retrieved)
    caller = llm_fn if llm_fn is not None else call_llm
    text, tok_in, tok_out = caller(system_prompt, question)
    return {
        "question": question,
        "answer": text,
        "input_tokens": tok_in,
        "output_tokens": tok_out,
        "latency_s": round(time.time() - start, 2),
    }


def _check_routing(limit=None):
    """Dry-run helper to inspect order-status bypass and retrieved KB IDs locally."""
    if limit is not None and limit <= 0:
        raise ValueError("--limit must be a positive integer")
    entries = load_kb_entries()
    with open("eval/questions.txt", encoding="utf-8") as f:
        questions = [q.strip() for q in f if q.strip()]
    if limit is not None:
        questions = questions[:limit]
    for i, q in enumerate(questions, 1):
        bypass = is_order_status_question(q)
        ids = [e["id"] for e in retrieve_kb(q, entries=entries, max_entries=3)]
        mode = "BYPASS" if bypass else "LLM   "
        print(f"{i:2d}. [{mode}] kb={ids} | {q}")


def run_eval(
    limit=None,
    output_path="results_optimized.json",
    questions_path="eval/questions.txt",
    llm_fn=None,
):
    """Run optimized evaluation with visible per-question progress and optional --limit."""
    if limit is not None and limit <= 0:
        raise ValueError("--limit must be a positive integer")
    entries = load_kb_entries()
    with open(questions_path, encoding="utf-8") as f:
        questions = [q.strip() for q in f if q.strip()]
    if limit is not None:
        questions = questions[:limit]

    total = len(questions)
    results = []
    run_start = time.time()
    for idx, q in enumerate(questions, 1):
        mode = "BYPASS" if is_order_status_question(q) else "LLM"
        print(f"[brew_buddy {idx}/{total}] [{mode}] Running: {q}", flush=True)
        res = answer(q, llm_fn=llm_fn, entries=entries)
        results.append(res)
        total_elapsed = time.time() - run_start
        print(
            f"[brew_buddy {idx}/{total}] [{mode}] Done in {res['latency_s']:.2f}s "
            f"(elapsed {total_elapsed:.2f}s) | in={res['input_tokens']} out={res['output_tokens']}",
            flush=True,
        )

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"done: {len(results)} questions in {time.time() - run_start:.2f}s", flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run optimized Brew Buddy evaluation.")
    parser.add_argument("--check-routing", action="store_true", help="Inspect bypass and top-3 retrieval without calling Ollama.")
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N questions.")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be a positive integer")

    if args.check_routing:
        _check_routing(limit=args.limit)
    else:
        run_eval(limit=args.limit)
