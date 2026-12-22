import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from app import database, main
from app.providers.openai_compatible import validate_base_url


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_connection_test_uses_saved_key_without_returning_it(self):
        completion = AsyncMock(return_value="Connection successful.")
        with patch.object(main, "get_provider_api_key", return_value="stored-secret"), \
             patch.object(main, "complete", completion):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as client:
                response = await client.post("/api/settings/test", json={
                    "provider": "anthropic", "base_url": "https://api.anthropic.com",
                    "model": "claude-test", "api_key": "", "web_search_api_key": "",
                })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("stored-secret", response.text)
        completion.assert_awaited_once()
        self.assertEqual(completion.await_args.args[:4], (
            "anthropic", "https://api.anthropic.com", "stored-secret", "claude-test"
        ))

    async def test_agent_catalog_and_coordinator_task_flow(self):
        asyncio.get_running_loop().slow_callback_duration = 1.0

        async def fake_completion(base_url, api_key, model, messages):
            system_prompt = messages[0]["content"]
            if "Decide whether the user's request benefits" in system_prompt:
                return '{"reason":"Implementation task","tasks":[{"agent":"coding","instruction":"Outline the design."}]}'
            if "senior software engineering agent" in system_prompt:
                return "Use a small service and schema."
            return "Use a small service with an explicit request schema."

        settings = {
            "provider": "mock", "base_url": "https://provider.example/v1", "api_key": "secret",
            "web_search_api_key": "search-secret", "model": "mock-model",
            "workspace_root": tempfile.gettempdir(), "host": "127.0.0.1", "port": 8000,
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(database, "DB_PATH", Path(tmp) / "test.sqlite3"), \
             patch.object(main, "get_settings", return_value=settings), patch.object(main, "chat_completion", fake_completion):
            async with main.app.router.lifespan_context(main.app):
                transport = httpx.ASGITransport(app=main.app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    catalog_response = await client.get("/api/agents")
                    catalog = catalog_response.json()["agents"]
                    self.assertEqual({agent["id"] for agent in catalog}, {"coordinator", "coding", "research", "analysis", "security", "memory"})
                    settings_response = await client.get("/api/settings")
                    self.assertEqual(settings_response.json().get("api_key"), None)
                    self.assertEqual(settings_response.json().get("web_search_api_key"), None)
                    self.assertEqual({item["id"] for item in settings_response.json()["providers"]}, {
                        "openai", "anthropic", "gemini", "openrouter", "groq", "ollama", "custom"
                    })
                    response = await client.post("/api/chat", json={"message": "Design a small API", "agent": "coordinator"})
                    self.assertEqual(response.status_code, 200, response.text)
                    payload = response.json()
                    self.assertTrue(payload["delegated"])
                    self.assertEqual(payload["agents_used"], ["coding"])
                    task = (await client.get("/api/tasks/" + payload["task_id"])).json()
                    self.assertEqual(task["status"], "completed")
                    self.assertIn("synthesis.completed", [event["event"] for event in task["events"]])

    async def test_search_sources_and_approval_gated_code_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "project"
            source = workspace / "src" / "hello.py"
            source.parent.mkdir(parents=True)
            source.write_text("print('before')\n", encoding="utf-8")

            async def fake_completion(*args):
                return json.dumps({"summary": "Update greeting", "files": [
                    {"path": "src/hello.py", "content": "print('after')\n"}
                ]})

            async def fake_search(query, api_key, language="en"):
                return {"sources": [{"id": "S1", "kind": "wikipedia", "title": "Example", "url": "https://en.wikipedia.org/wiki/Example", "snippet": "Example excerpt"}], "notices": []}

            settings = {
                "provider": "mock", "base_url": "https://provider.example/v1", "api_key": "secret",
                "web_search_api_key": "search-secret", "model": "mock-model", "workspace_root": str(workspace),
                "host": "127.0.0.1", "port": 8000,
            }
            with patch.object(database, "DB_PATH", Path(tmp) / "database.sqlite3"), \
                 patch.object(main, "get_settings", return_value=settings), \
                 patch.object(main, "chat_completion", fake_completion), \
                 patch.object(main, "search_research", fake_search):
                async with main.app.router.lifespan_context(main.app):
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as client:
                        search_response = await client.post("/api/research", json={"query": "example"})
                        self.assertEqual(search_response.json()["sources"][0]["id"], "S1")
                        proposal_response = await client.post("/api/code/proposals", json={
                            "instruction": "Change the greeting", "context_paths": ["src/hello.py"]
                        })
                        self.assertEqual(proposal_response.status_code, 200, proposal_response.text)
                        proposal = proposal_response.json()
                        self.assertEqual(source.read_bytes().decode("utf-8"), "print('before')\r\n")
                        applied = await client.post("/api/code/proposals/" + proposal["id"] + "/apply")
                        self.assertEqual(applied.status_code, 200, applied.text)
                        self.assertEqual(source.read_bytes().decode("utf-8"), "print('after')\n")
                        replay = await client.post("/api/code/proposals/" + proposal["id"] + "/apply")
                        self.assertEqual(replay.status_code, 409)
                        worker = await client.get("/service-worker.js")
                        self.assertEqual(worker.status_code, 200)
                        self.assertEqual(worker.headers.get("service-worker-allowed"), "/")

    async def test_provider_url_rejects_plain_http_and_url_credentials(self):
        self.assertEqual(validate_base_url("http://localhost:11434/v1"), "http://localhost:11434/v1")
        for url in ("http://example.com/v1", "https://name:password@example.com/v1", "https://example.com/v1?key=x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_base_url(url)


if __name__ == "__main__":
    unittest.main()
