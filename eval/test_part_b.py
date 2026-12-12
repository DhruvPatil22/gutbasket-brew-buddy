"""Offline mock-based tests for local Ollama wiring in llm_client.py, baseline.py, and brew_buddy.py."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import baseline  # noqa: E402
import brew_buddy  # noqa: E402
import llm_client  # noqa: E402

EXPECTED_RESULT_KEYS = {"question", "answer", "input_tokens", "output_tokens", "latency_s"}


class _FakeHTTPResponse:
    def __init__(self, payload_dict):
        self._body = json.dumps(payload_dict).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeUrlOpen:
    def __init__(self, payload_dict):
        self.payload_dict = payload_dict
        self.requests = []

    def __call__(self, req, timeout=None):
        body = json.loads(req.data.decode("utf-8"))
        self.requests.append(
            {
                "url": req.full_url,
                "method": req.get_method(),
                "timeout": timeout,
                "body": body,
            }
        )
        return _FakeHTTPResponse(self.payload_dict)


class TestPartBOllamaWiring(unittest.TestCase):
    def setUp(self):
        self._orig_cwd = os.getcwd()
        os.chdir(ROOT_DIR)

    def tearDown(self):
        os.chdir(self._orig_cwd)

    def test_env_loading_and_default_ollama_config(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = os.path.join(tmpdir, ".env")
            with open(env_path, "w", encoding="utf-8") as f:
                f.write(
                    "LLM_PROVIDER=ollama\n"
                    "LLM_MODEL=\n"
                    "OLLAMA_URL=\n"
                    "OPENAI_API_KEY=should-never-load\n"
                    "OTHER_SECRET=ignore-me\n"
                )
            with mock.patch.dict(os.environ, {}, clear=True):
                cfg = llm_client.get_llm_config(env_path=env_path)
                self.assertEqual(cfg["provider"], "ollama")
                self.assertEqual(cfg["model"], "qwen3.5:4b")
                self.assertEqual(cfg["url"], "http://localhost:11434/api/chat")
                self.assertNotIn("OPENAI_API_KEY", os.environ)
                self.assertNotIn("OTHER_SECRET", os.environ)

            with open(env_path, "w", encoding="utf-8") as f:
                f.write("LLM_PROVIDER=Ollama\nLLM_MODEL=qwen3.5:9b\nOLLAMA_URL=http://127.0.0.1:11434/api/chat\n")
            with mock.patch.dict(os.environ, {}, clear=True):
                cfg = llm_client.get_llm_config(env_path=env_path)
                self.assertEqual(cfg["provider"], "ollama")
                self.assertEqual(cfg["model"], "qwen3.5:9b")
                self.assertEqual(cfg["url"], "http://127.0.0.1:11434/api/chat")

    def test_local_only_url_validation_and_remote_rejection(self):
        for ok_url in (
            "http://localhost:11434/api/chat",
            "http://127.0.0.1:11434/api/chat",
            "http://[::1]:11434/api/chat",
        ):
            with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama", "OLLAMA_URL": ok_url}, clear=True):
                cfg = llm_client.get_llm_config(env_path="")
                self.assertEqual(cfg["url"], ok_url)

        called = False

        def _should_not_run(req, timeout=None):
            nonlocal called
            called = True
            raise AssertionError("Remote URL must be rejected before opening a request")

        for bad_url in (
            "https://localhost:11434/api/chat",
            "http://api.openai.com/v1/chat/completions",
            "http://example.com:11434/api/chat",
            "http://192.168.1.50:11434/api/chat",
            "http://localhost.evil.com:11434/api/chat",
            "http://user@localhost:11434/api/chat",
        ):
            with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama", "OLLAMA_URL": bad_url}, clear=True):
                with self.assertRaises(RuntimeError) as ctx:
                    llm_client.call_ollama("sys", "user", urlopen_fn=_should_not_run, env_path="")
                self.assertFalse(called)
                self.assertIn("refusing", str(ctx.exception).lower())

    def test_default_local_opener_disables_env_proxies(self):
        fake_open = _FakeUrlOpen(
            {
                "message": {"role": "assistant", "content": "Local ok."},
                "prompt_eval_count": 42,
                "eval_count": 7,
            }
        )
        fake_opener = mock.Mock()
        fake_opener.open.side_effect = fake_open
        seen_proxies = []

        orig_proxy_handler = llm_client.urllib.request.ProxyHandler

        def _capture_proxy_handler(proxies=None):
            seen_proxies.append(proxies)
            return orig_proxy_handler(proxies)

        with mock.patch.dict(
            os.environ,
            {
                "LLM_PROVIDER": "ollama",
                "HTTP_PROXY": "http://proxy.example.com:8080",
                "HTTPS_PROXY": "http://proxy.example.com:8080",
            },
            clear=True,
        ):
            with mock.patch("urllib.request.ProxyHandler", side_effect=_capture_proxy_handler):
                with mock.patch("urllib.request.build_opener", return_value=fake_opener):
                    res = llm_client.call_ollama("sys", "usr", env_path="")

        self.assertEqual(res, ("Local ok.", 42, 7))
        self.assertEqual(seen_proxies, [{}])
        self.assertEqual(fake_open.requests[0]["url"], "http://localhost:11434/api/chat")

    def test_invalid_provider_fails_clearly(self):
        for bad_provider in ("openai", "anthropic", ""):
            with mock.patch.dict(os.environ, {"LLM_PROVIDER": bad_provider}, clear=True):
                with self.assertRaises(RuntimeError) as ctx:
                    llm_client.call_ollama("sys", "user", env_path="")
                self.assertIn("LLM_PROVIDER", str(ctx.exception))

    def test_call_ollama_contract_and_shared_settings(self):
        fake_open = _FakeUrlOpen(
            {
                "message": {"role": "assistant", "content": "Keep cold brew at 2-6C."},
                "prompt_eval_count": 310,
                "eval_count": 18,
            }
        )
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama", "LLM_MODEL": ""}, clear=True):
            text, tok_in, tok_out = llm_client.call_ollama(
                "system prompt", "user question", urlopen_fn=fake_open, env_path=""
            )

        self.assertEqual((text, tok_in, tok_out), ("Keep cold brew at 2-6C.", 310, 18))
        self.assertEqual(len(fake_open.requests), 1)
        sent = fake_open.requests[0]
        self.assertEqual(sent["url"], "http://localhost:11434/api/chat")
        self.assertEqual(sent["method"], "POST")
        body = sent["body"]
        self.assertEqual(body["model"], "qwen3.5:4b")
        self.assertIs(body["stream"], False)
        self.assertIs(body["think"], False)
        self.assertNotIn("think", body["options"])
        self.assertEqual(llm_client.DEFAULT_NUM_PREDICT, 200)
        self.assertEqual(
            body["options"],
            {"temperature": llm_client.DEFAULT_TEMPERATURE, "num_predict": 200},
        )
        self.assertEqual(
            body["messages"],
            [
                {"role": "system", "content": "system prompt"},
                {"role": "user", "content": "user question"},
            ],
        )

    def test_call_ollama_fails_when_not_running(self):
        def _refused(req, timeout=None):
            raise urllib.error.URLError("Connection refused")

        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                llm_client.call_ollama("sys", "usr", urlopen_fn=_refused, env_path="")
            self.assertIn("running", str(ctx.exception).lower())

    def test_call_ollama_fails_when_model_missing(self):
        def _missing_model(req, timeout=None):
            fp = io.BytesIO(b'{"error":"model \'qwen3.5:4b\' not found"}')
            raise urllib.error.HTTPError(
                req.full_url, 404, "Not Found", hdrs=None, fp=fp
            )

        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                llm_client.call_ollama("sys", "usr", urlopen_fn=_missing_model, env_path="")
            self.assertIn("not found", str(ctx.exception).lower())

    def test_call_ollama_fails_without_token_counts(self):
        fake_missing_tokens = _FakeUrlOpen({"message": {"role": "assistant", "content": "hi"}})
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                llm_client.call_ollama("sys", "usr", urlopen_fn=fake_missing_tokens, env_path="")
            self.assertIn("prompt_eval_count", str(ctx.exception))

        fake_partial_tokens = _FakeUrlOpen(
            {"message": {"role": "assistant", "content": "hi"}, "prompt_eval_count": 50}
        )
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
            with self.assertRaises(RuntimeError) as ctx2:
                llm_client.call_ollama("sys", "usr", urlopen_fn=fake_partial_tokens, env_path="")
            self.assertIn("eval_count", str(ctx2.exception))

    def test_call_ollama_fails_when_content_empty(self):
        for empty_content in ("", "   \n\t  "):
            fake_empty = _FakeUrlOpen(
                {
                    "message": {"role": "assistant", "content": empty_content},
                    "prompt_eval_count": 50,
                    "eval_count": 120,
                }
            )
            with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
                with self.assertRaises(RuntimeError) as ctx:
                    llm_client.call_ollama("sys", "usr", urlopen_fn=fake_empty, env_path="")
                self.assertIn("empty", str(ctx.exception).lower())

    def test_baseline_preserves_full_kb_and_schema(self):
        fake_open = _FakeUrlOpen(
            {
                "message": {"role": "assistant", "content": "Cold brew fridge mein 7 din chalega."},
                "prompt_eval_count": 950,
                "eval_count": 22,
            }
        )
        fake_opener = mock.Mock()
        fake_opener.open.side_effect = fake_open
        with mock.patch("llm_client.load_env_file"):
            with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
                with mock.patch("urllib.request.build_opener", return_value=fake_opener):
                    res = baseline.answer("Cold brew bottle kholne ke baad fridge mein kitne din chalega?")

        self.assertEqual(set(res.keys()), EXPECTED_RESULT_KEYS)
        self.assertEqual(res["input_tokens"], 950)
        self.assertEqual(res["output_tokens"], 22)
        self.assertIsInstance(res["latency_s"], float)

        sent_body = fake_open.requests[0]["body"]
        self.assertEqual(sent_body["model"], "qwen3.5:4b")
        self.assertIs(sent_body["stream"], False)
        self.assertIs(sent_body["think"], False)
        self.assertNotIn("think", sent_body["options"])
        self.assertEqual(
            sent_body["options"],
            {"temperature": llm_client.DEFAULT_TEMPERATURE, "num_predict": 200},
        )
        sys_prompt = sent_body["messages"][0]["content"]
        self.assertEqual(sys_prompt.count("- id: kb-"), 17)
        self.assertIn("kb-001", sys_prompt)
        self.assertIn("kb-017", sys_prompt)

    def test_brew_buddy_uses_shared_client_and_keeps_bypass_and_top3(self):
        fake_open = _FakeUrlOpen(
            {
                "message": {"role": "assistant", "content": "Fridge mein 7 din tak chalega."},
                "prompt_eval_count": 210,
                "eval_count": 15,
            }
        )
        fake_opener = mock.Mock()
        fake_opener.open.side_effect = fake_open
        with mock.patch("llm_client.load_env_file"):
            with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
                with mock.patch("urllib.request.build_opener", return_value=fake_opener):
                    bypass_res = brew_buddy.answer("Where is my order? It was supposed to arrive yesterday.")
                    self.assertEqual(set(bypass_res.keys()), EXPECTED_RESULT_KEYS)
                    self.assertEqual(bypass_res["input_tokens"], 0)
                    self.assertEqual(bypass_res["output_tokens"], 0)
                    self.assertEqual(len(fake_open.requests), 0)

                    llm_res = brew_buddy.answer("Cold brew bottle kholne ke baad fridge mein kitne din chalega?")
                    self.assertEqual(set(llm_res.keys()), EXPECTED_RESULT_KEYS)
                    self.assertEqual(llm_res["input_tokens"], 210)
                    self.assertEqual(llm_res["output_tokens"], 15)
                    self.assertEqual(len(fake_open.requests), 1)

                sent_body = fake_open.requests[0]["body"]
                self.assertEqual(sent_body["model"], "qwen3.5:4b")
                self.assertIs(sent_body["stream"], False)
                self.assertIs(sent_body["think"], False)
                self.assertNotIn("think", sent_body["options"])
                self.assertEqual(
                    sent_body["options"],
                    {"temperature": llm_client.DEFAULT_TEMPERATURE, "num_predict": 200},
                )
                sys_prompt = sent_body["messages"][0]["content"]
                self.assertLessEqual(sys_prompt.count("- id: kb-"), 3)
                self.assertIn("Never give medical advice.", sys_prompt)
                self.assertIn("concisely using ONLY the knowledge base below.", sys_prompt)

    def test_shared_token_limit_and_support_guardrails(self):
        self.assertEqual(llm_client.DEFAULT_NUM_PREDICT, 200)
        self.assertEqual(baseline.SYSTEM_PROMPT, brew_buddy.SYSTEM_PROMPT)
        for prompt_name, prompt in (
            ("baseline", baseline.SYSTEM_PROMPT),
            ("brew_buddy", brew_buddy.SYSTEM_PROMPT),
        ):
            lowered = prompt.lower()
            self.assertIn("every part", lowered, prompt_name)
            self.assertIn("concisely", lowered, prompt_name)
            self.assertIn("only the knowledge base", lowered, prompt_name)
            self.assertIn("never give medical advice", lowered, prompt_name)
            self.assertIn("never claim you checked an order, contacted support, or arranged a refund or replacement", lowered, prompt_name)
            self.assertIn("apologize and request the order number", lowered, prompt_name)
            self.assertIn("within 48 hours of delivery", lowered, prompt_name)
            self.assertIn("do not promise an outcome", lowered, prompt_name)

    def test_runners_limit_and_progress_output(self):
        fake_open = _FakeUrlOpen(
            {
                "message": {"role": "assistant", "content": "Mock reply."},
                "prompt_eval_count": 150,
                "eval_count": 20,
            }
        )
        fake_opener = mock.Mock()
        fake_opener.open.side_effect = fake_open

        with tempfile.TemporaryDirectory() as tmpdir:
            base_out = os.path.join(tmpdir, "results_baseline.json")
            opt_out = os.path.join(tmpdir, "results_optimized.json")
            buf_base = io.StringIO()
            buf_opt = io.StringIO()

            with mock.patch("llm_client.load_env_file"):
                with mock.patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True):
                    with mock.patch("urllib.request.build_opener", return_value=fake_opener):
                        with contextlib.redirect_stdout(buf_base):
                            base_results = baseline.run_eval(limit=2, output_path=base_out)
                        with contextlib.redirect_stdout(buf_opt):
                            opt_results = brew_buddy.run_eval(limit=8, output_path=opt_out)

            self.assertEqual(len(base_results), 2)
            self.assertEqual(len(opt_results), 8)
            self.assertTrue(os.path.exists(base_out))
            self.assertTrue(os.path.exists(opt_out))
            # 2 baseline calls + 7 brew_buddy LLM calls (Q8 bypasses).
            self.assertEqual(len(fake_open.requests), 9)
            self.assertEqual(opt_results[7]["input_tokens"], 0)
            self.assertEqual(opt_results[7]["output_tokens"], 0)

            base_log = buf_base.getvalue()
            self.assertIn("[baseline 1/2]", base_log)
            self.assertIn("[baseline 2/2]", base_log)
            self.assertIn("elapsed", base_log)

            opt_log = buf_opt.getvalue()
            self.assertIn("[brew_buddy 1/8]", opt_log)
            self.assertIn("[brew_buddy 8/8] [BYPASS]", opt_log)
            self.assertIn("elapsed", opt_log)

        with self.assertRaises(ValueError):
            baseline.run_eval(limit=0)
        with self.assertRaises(ValueError):
            brew_buddy.run_eval(limit=-1)

    def test_utf8_json_roundtrip(self):
        sample = [{"question": "Cold brew kitne din chalega?", "answer": "2–6°C pe 7 din chalega ☕"}]
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "out.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(sample, f, indent=2, ensure_ascii=False)
            with open(out_path, encoding="utf-8") as f:
                loaded = json.load(f)
            self.assertEqual(loaded, sample)


if __name__ == "__main__":
    unittest.main(verbosity=2)
