import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from app.core import config
from app.providers import native, openai_compatible, registry
from app.tools.research import _wikipedia_search


class NativeAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_anthropic_uses_native_messages_shape_and_extracts_text_blocks(self):
        mock_post = AsyncMock(return_value={"content": [
            {"type": "thinking", "thinking": "private"},
            {"type": "text", "text": "Hello from Claude."},
        ]})
        messages = [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "Hello?"},
        ]
        with patch.object(native, "post_json", mock_post):
            answer = await native.anthropic_completion("secret", "claude-test", messages)
        self.assertEqual(answer, "Hello from Claude.")
        args = mock_post.await_args.args
        self.assertEqual(args[0], "https://api.anthropic.com/v1/messages")
        self.assertEqual(args[1]["x-api-key"], "secret")
        self.assertEqual(args[1]["anthropic-version"], "2023-06-01")
        self.assertEqual(args[2]["system"], "Be concise.")
        self.assertEqual(args[2]["messages"], [{"role": "user", "content": "Hello?"}])

    async def test_gemini_uses_native_generate_content_shape(self):
        mock_post = AsyncMock(return_value={"candidates": [{"content": {"parts": [{"text": "Gemini says hi."}]}}]})
        messages = [
            {"role": "system", "content": "Be concise."},
            {"role": "assistant", "content": "Previous response."},
            {"role": "user", "content": "Hello?"},
        ]
        with patch.object(native, "post_json", mock_post):
            answer = await native.gemini_completion("secret", "gemini-test", messages)
        self.assertEqual(answer, "Gemini says hi.")
        args = mock_post.await_args.args
        self.assertEqual(args[0], "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent")
        self.assertEqual(args[1]["x-goog-api-key"], "secret")
        self.assertEqual(args[2]["systemInstruction"]["parts"][0]["text"], "Be concise.")
        self.assertEqual([item["role"] for item in args[2]["contents"]], ["model", "user"])

    async def test_provider_dispatch_selects_native_adapters(self):
        with patch.object(registry, "anthropic_completion", new=AsyncMock(return_value="Claude")) as claude:
            response = await registry.complete("anthropic", "https://ignored.invalid", "k", "m", [])
        self.assertEqual(response, "Claude")
        claude.assert_awaited_once_with("k", "m", [])
        with patch.object(registry, "gemini_completion", new=AsyncMock(return_value="Gemini")) as gemini:
            response = await registry.complete("gemini", "https://ignored.invalid", "k", "m", [])
        self.assertEqual(response, "Gemini")
        gemini.assert_awaited_once_with("k", "m", [])


class CompatibleAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_retries_a_rate_limit_once(self):
        request = httpx.Request("POST", "https://provider.example")
        responses = [httpx.Response(429, headers={"Retry-After": "0"}, request=request),
                     httpx.Response(200, json={"ok": True}, request=request)]

        class FakeClient:
            def __init__(self, **_kwargs):
                self.calls = 0

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def post(self, *_args, **_kwargs):
                self.calls += 1
                return responses.pop(0)

        with patch.object(openai_compatible.httpx, "AsyncClient", FakeClient), \
             patch.object(openai_compatible.asyncio, "sleep", new=AsyncMock()):
            result = await openai_compatible.post_json("https://provider.example", {}, {})
        self.assertEqual(result, {"ok": True})
        self.assertEqual(len(responses), 0)

    async def test_non_retryable_http_error_does_not_leak_provider_body(self):
        class FakeClient:
            def __init__(self, **_kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def post(self, *_args, **_kwargs):
                return httpx.Response(401, text="secret detail", request=httpx.Request("POST", "https://provider.example"))

        with patch.object(openai_compatible.httpx, "AsyncClient", FakeClient):
            with self.assertRaisesRegex(RuntimeError, "rejected the credentials") as caught:
                await openai_compatible.post_json("https://provider.example", {}, {})
        self.assertNotIn("secret detail", str(caught.exception))


class ProviderConfigTests(unittest.TestCase):
    def test_provider_credentials_are_separate_and_legacy_openai_key_migrates(self):
        with patch.dict(os.environ, {
            "AN2X_PROVIDER": "openai", "AN2X_API_KEY": "legacy-openai",
            "AN2X_GEMINI_API_KEY": "gemini-secret", "AN2X_MODEL": "model",
        }, clear=True):
            self.assertEqual(config.get_settings()["api_key"], "legacy-openai")
            os.environ["AN2X_PROVIDER"] = "gemini"
            self.assertEqual(config.get_settings()["api_key"], "gemini-secret")

    def test_save_settings_keeps_distinct_provider_keys(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(config, "ENV_FILE", Path(directory) / ".env"), \
             patch.dict(os.environ, {}, clear=True):
            config.save_provider_settings("openai", "https://api.openai.com/v1", "openai-secret", "model-a")
            config.save_provider_settings("gemini", "https://generativelanguage.googleapis.com", "gemini-secret", "model-b")
            self.assertEqual(os.environ["AN2X_OPENAI_API_KEY"], "openai-secret")
            self.assertEqual(os.environ["AN2X_GEMINI_API_KEY"], "gemini-secret")
            os.environ["AN2X_PROVIDER"] = "openai"
            self.assertEqual(config.get_settings()["api_key"], "openai-secret")
            stored = config.ENV_FILE.read_text(encoding="utf-8")
            self.assertIn("AN2X_OPENAI_API_KEY=openai-secret", stored)
            self.assertIn("AN2X_GEMINI_API_KEY=gemini-secret", stored)


if __name__ == "__main__":
    unittest.main()


class ResearchLanguageTests(unittest.IsolatedAsyncioTestCase):
    async def test_wikipedia_uses_selected_supported_language_domain(self):
        client = type("Client", (), {"get": AsyncMock(return_value=type("Response", (), {
            "raise_for_status": lambda self: None,
            "json": lambda self: {"query": {"pages": [{"title": "Océan", "fullurl": "https://fr.wikipedia.org/wiki/Oc%C3%A9an", "extract": "Excerpt."}]}},
        })())})()
        results = await _wikipedia_search(client, "océan", "fr")
        client.get.assert_awaited_once()
        self.assertTrue(client.get.await_args.args[0].startswith("https://fr.wikipedia.org/"))
        self.assertEqual(results[0]["title"], "Océan")
