"""Shared local Ollama client wrapper used by both baseline.py and brew_buddy.py.

Uses Python's standard library only so no third-party SDK or cloud API key is
needed, and keeps model and generation settings identical across baseline and
optimized runs.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_PROVIDER = "ollama"
DEFAULT_MODEL = "qwen3.5:4b"
DEFAULT_OLLAMA_URL = "http://localhost:11434/api/chat"
DEFAULT_TEMPERATURE = 0.2
DEFAULT_NUM_PREDICT = 200
DEFAULT_TIMEOUT_S = 300
ALLOWED_ENV_KEYS = {"LLM_PROVIDER", "LLM_MODEL", "OLLAMA_URL"}
ALLOWED_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def load_env_file(env_path=".env"):
    """Load only LLM_PROVIDER, LLM_MODEL, and OLLAMA_URL from .env without overwriting os.environ."""
    if not env_path or not os.path.exists(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :].strip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if key not in ALLOWED_ENV_KEYS:
                continue
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            if key not in os.environ:
                os.environ[key] = value


def validate_local_ollama_url(url):
    """Allow only local http://localhost, http://127.0.0.1, or http://[::1] endpoints."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "http":
        raise RuntimeError(
            f"Refusing non-HTTP Ollama URL {url!r}. Only local http:// endpoints are allowed."
        )
    if parsed.username is not None or parsed.password is not None:
        raise RuntimeError(f"Refusing Ollama URL with userinfo {url!r}.")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_LOCAL_HOSTS:
        raise RuntimeError(
            f"Refusing remote or non-local Ollama host {host!r} in {url!r}. "
            "Only http://localhost, http://127.0.0.1, or http://[::1] are allowed."
        )
    try:
        _ = parsed.port
    except ValueError as exc:
        raise RuntimeError(f"Invalid port in Ollama URL {url!r}: {exc}") from exc
    return url


def get_llm_config(env_path=".env", model=None, url=None):
    """Read and validate LLM_PROVIDER, LLM_MODEL, and local-only OLLAMA_URL."""
    load_env_file(env_path)
    raw_provider = os.environ.get("LLM_PROVIDER")
    provider = DEFAULT_PROVIDER if raw_provider is None else raw_provider.strip().lower()
    if provider != "ollama":
        raise RuntimeError(
            f"Unsupported LLM_PROVIDER={raw_provider!r}. Only 'ollama' is supported."
        )
    resolved_model = (model or os.environ.get("LLM_MODEL", "")).strip() or DEFAULT_MODEL
    resolved_url = (url or os.environ.get("OLLAMA_URL", "")).strip() or DEFAULT_OLLAMA_URL
    validate_local_ollama_url(resolved_url)
    return {"provider": provider, "model": resolved_model, "url": resolved_url}


def _open_local_request(req, timeout=DEFAULT_TIMEOUT_S):
    """Open local Ollama request with environment/system proxies disabled."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(req, timeout=timeout)


def call_ollama(
    system,
    user,
    *,
    model=None,
    url=None,
    temperature=DEFAULT_TEMPERATURE,
    num_predict=DEFAULT_NUM_PREDICT,
    timeout=DEFAULT_TIMEOUT_S,
    urlopen_fn=None,
    env_path=".env",
):
    """Call local Ollama /api/chat and return (answer_text, input_tokens, output_tokens)."""
    cfg = get_llm_config(env_path=env_path, model=model, url=url)
    payload = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "think": False,
        "options": {
            "temperature": temperature,
            "num_predict": num_predict,
        },
    }

    req = urllib.request.Request(
        cfg["url"],
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urlopen_fn if urlopen_fn is not None else _open_local_request

    try:
        with opener(req, timeout=timeout) as resp:
            raw_body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            err_raw = exc.read().decode("utf-8", errors="replace")
            err_json = json.loads(err_raw) if err_raw else {}
            detail = err_json.get("error", err_raw)
        except Exception:
            detail = str(exc.reason)
        if exc.code == 404 or "not found" in str(detail).lower():
            raise RuntimeError(
                f"Ollama model '{cfg['model']}' was not found at {cfg['url']} "
                f"(HTTP {exc.code}: {detail}). Ensure the model is available locally."
            ) from exc
        raise RuntimeError(
            f"Ollama returned HTTP {exc.code} from {cfg['url']}: {detail}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Could not connect to local Ollama at {cfg['url']}. "
            f"Ensure Ollama is running locally ({exc.reason})."
        ) from exc

    try:
        data = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Ollama returned invalid JSON.") from exc

    if isinstance(data, dict) and data.get("error"):
        err_msg = str(data["error"])
        if "not found" in err_msg.lower():
            raise RuntimeError(
                f"Ollama model '{cfg['model']}' was not found: {err_msg}"
            )
        raise RuntimeError(f"Ollama error: {err_msg}")

    prompt_tokens = data.get("prompt_eval_count") if isinstance(data, dict) else None
    eval_tokens = data.get("eval_count") if isinstance(data, dict) else None
    if prompt_tokens is None or eval_tokens is None:
        raise RuntimeError(
            "Ollama response is missing prompt_eval_count/eval_count token counts."
        )

    message = data.get("message")
    if not isinstance(message, dict) or message.get("content") is None:
        raise RuntimeError("Ollama response is missing message.content.")

    content_text = str(message["content"]).strip()
    if not content_text:
        raise RuntimeError("Ollama returned an empty message.content.")

    return content_text, int(prompt_tokens), int(eval_tokens)
