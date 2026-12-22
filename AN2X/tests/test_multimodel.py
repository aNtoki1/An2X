import unittest
from unittest.mock import patch

from app.agents import multimodel


class MultiModelTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = {
            "provider": "openai", "base_url": "https://api.openai.com/v1",
            "model": "test-openai", "response_language": "en",
        }

    async def test_parallel_responses_fall_back_to_a_successful_synthesizer(self):
        gemini_calls = 0

        async def fake_complete(provider, base_url, api_key, model, messages):
            nonlocal gemini_calls
            if provider == "openai":
                raise RuntimeError("quota")
            if provider == "gemini":
                gemini_calls += 1
                return "Gemini independent answer" if gemini_calls == 1 else "Synthesized answer"
            return "Synthesized answer"

        with patch.object(multimodel, "get_provider_api_key", side_effect=lambda p: "test-key" if p in {"openai", "gemini"} else ""), \
             patch.object(multimodel, "complete", side_effect=fake_complete) as completion:
            result = await multimodel.collaborate(
                message="Explain the task", history=[], settings=self.settings,
            )

        self.assertEqual(result["answer"], "Synthesized answer")
        self.assertEqual(result["providers_used"], ["gemini"])
        self.assertEqual(result["providers_failed"], ["OpenAI"])
        self.assertEqual(completion.await_count, 3)
        self.assertEqual(completion.await_args_list[-1].args[0], "gemini")

    async def test_requires_two_configured_providers(self):
        with patch.object(multimodel, "get_provider_api_key", return_value=""):
            with self.assertRaisesRegex(ValueError, "at least two"):
                await multimodel.collaborate(
                    message="Hello", history=[], settings=self.settings,
                )

    def test_connected_provider_response_contains_no_credentials(self):
        with patch.object(multimodel, "get_provider_api_key", side_effect=lambda p: "test-key" if p == "gemini" else ""):
            profiles = multimodel.connected_profiles(self.settings)

        self.assertEqual([profile["id"] for profile in profiles], ["gemini"])
        self.assertTrue(all("key" not in profile for profile in profiles))


if __name__ == "__main__":
    unittest.main()
