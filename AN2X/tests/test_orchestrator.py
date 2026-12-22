import unittest

from app.agents.orchestrator import run_orchestration


class OrchestratorTests(unittest.IsolatedAsyncioTestCase):
    async def test_web_search_sources_and_requested_reply_language_reach_chat(self):
        calls = []

        async def completion(base_url, api_key, model, messages):
            calls.append(messages)
            if "Decide whether the user's request benefits" in messages[0]["content"]:
                return '{"reason":"Simple answer","tasks":[]}'
            return "Bonjour. The cited source says this."

        async def research(query):
            self.assertIn("deepest ocean", query)
            return {"sources": [{"id": "", "kind": "wikipedia", "title": "Ocean", 
                                  "url": "https://fr.wikipedia.org/wiki/Oc%C3%A9an", "snippet": "Evidence excerpt."}],
                    "notices": []}

        result = await run_orchestration(
            message="Research the deepest ocean and answer briefly.", selected_agent="coordinator",
            history=[], settings={"base_url": "https://provider.example/v1", "api_key": "test",
                                  "model": "test-model", "response_language": "fr"},
            completion=completion, on_activity=lambda *_: None, research=research, research_enabled=True,
        )
        self.assertEqual(result.sources[0]["id"], "S1")
        self.assertIn("Retrieved source material", calls[-1][-1]["content"])
        self.assertIn("Reply in French", calls[-1][0]["content"])

    async def test_coordinator_delegates_and_synthesizes(self):
        responses = iter([
            '{"reason":"Needs implementation and risk review.","tasks":['
            '{"agent":"coding","instruction":"Suggest a minimal module design."},'
            '{"agent":"security","instruction":"Identify the main input risks."}]}',
            "Use a request model and a service layer.",
            "Validate lengths and reject unexpected fields.",
            "Use a request model, service layer, and strict input validation.",
        ])
        calls = []
        events = []

        async def completion(base_url, api_key, model, messages):
            calls.append(messages)
            return next(responses)

        result = await run_orchestration(
            message="Design an API for importing user files.",
            selected_agent="coordinator",
            history=[],
            settings={"base_url": "https://provider.example/v1", "api_key": "test", "model": "test-model"},
            completion=completion,
            on_activity=lambda event, agent, details: events.append((event, agent, details)),
        )

        self.assertTrue(result.delegated)
        self.assertEqual(result.agents_used, ["coding", "security"])
        self.assertEqual(result.answer, "Use a request model, service layer, and strict input validation.")
        self.assertEqual(len(calls), 4)
        self.assertEqual([event[0] for event in events].count("agent.started"), 2)
        self.assertEqual(events[-1][0], "synthesis.completed")

    async def test_explicit_agent_skips_planning(self):
        calls = []

        async def completion(*args):
            calls.append(args[3])
            return "Review complete."

        result = await run_orchestration(
            message="Check this design.", selected_agent="security", history=[],
            settings={"base_url": "https://provider.example/v1", "api_key": "test", "model": "test-model"},
            completion=completion, on_activity=lambda *_: None,
        )
        self.assertEqual(result.agents_used, ["security"])
        self.assertFalse(result.delegated)
        self.assertEqual(len(calls), 1)

    async def test_invalid_plan_falls_back_to_direct_answer(self):
        responses = iter(["not a JSON plan", "Direct coordinator answer."])

        async def completion(*args):
            return next(responses)

        events = []
        result = await run_orchestration(
            message="Explain a small concept.", selected_agent="coordinator", history=[],
            settings={"base_url": "https://provider.example/v1", "api_key": "test", "model": "test-model"},
            completion=completion, on_activity=lambda event, *_: events.append(event),
        )
        self.assertEqual(result.answer, "Direct coordinator answer.")
        self.assertFalse(result.delegated)
        self.assertIn("plan.fallback", events)

    async def test_unknown_agent_or_overlong_plan_is_never_executed(self):
        invalid_plans = [
            '{"tasks":[{"agent":"terminal","instruction":"Run a command."}]}',
            '{"tasks":[' + ','.join(
                '{"agent":"coding","instruction":"Subtask."}' for _ in range(4)
            ) + ']}',
        ]
        for invalid_plan in invalid_plans:
            with self.subTest(plan=invalid_plan):
                responses = iter([invalid_plan, "Direct response."])
                calls = []

                async def completion(*args):
                    calls.append(args[3])
                    return next(responses)

                result = await run_orchestration(
                    message="Do this task.", selected_agent="coordinator", history=[],
                    settings={"base_url": "https://provider.example/v1", "api_key": "test", "model": "test-model"},
                    completion=completion, on_activity=lambda *_: None,
                )
                self.assertFalse(result.delegated)
                self.assertEqual(result.answer, "Direct response.")
                self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
