# AN2X — local AI research and coding workspace

## Live Demo
- Hosted instance: https://app-b63a7070d43e4c46.up.railway.app/
- Note: v0.4.1 does not include login protection; avoid storing high-limit billing keys on the public instance.

AN2X is a FastAPI application with a responsive web interface and installable PWA shell. Its coordinator can delegate bounded work to specialist agents. Research uses live Wikipedia results and optional Brave web search. Coding changes are shown as diffs and are written only after the user approves them.

## Included in v0.4.1

- **AI providers:** OpenAI, Anthropic Claude, Google Gemini, OpenRouter, Groq, Ollama, and custom OpenAI-compatible endpoints. Anthropic and Gemini use their native request formats; the other listed providers use chat completions.
- **Provider controls:** Per-provider local credentials, editable model IDs, endpoint validation, connection test, request timeout, one bounded retry for rate limits and temporary server errors, and sanitized provider failures.
- **Research:** Wikipedia search and article extracts work without a key. Optional Brave Search API access provides broader live web results. Search results include source links and excerpts; the web is searched on demand rather than downloaded in full.
- **Coding workspace:** Read selected project files, generate proposed edits, inspect diffs, and apply only after explicit approval. There is no shell command execution.
- **Agent activity and SQLite chat history.**
- **Responsive web dashboard, logo, manifest, and service worker** for installable browser apps on supported phones and computers.

Provider model names are examples. Enter a model ID available to your account or local server. Check each provider's current model catalog because availability changes.

## Windows setup

From this project folder, run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000), then open **Provider Settings**, choose a provider, enter its API key and model ID, and use **Test connection** before saving. Ollama should be installed and running on the same computer; pull a model it supports first. The default Ollama model is sized for a modest PC and must be present locally.

You can set broader web search by adding a Brave Search API key in Provider Settings. Wikipedia lookup does not need a key.

## Phone, PC, and domain access

The dashboard is responsive and includes a PWA manifest and service worker. On a public domain with HTTPS, open the site from a phone or PC browser and choose **Install AN2X** (or the browser's add-to-home-screen option). The PWA uses the same server and SQLite data across devices.

This build has **not** been deployed to a public domain. It defaults to `127.0.0.1`, has no user login, and must not be exposed to a LAN or public internet as-is. To finish domain access, deployment needs the domain name, DNS provider, and hosting target; HTTPS and authentication must be configured before public exposure. The web/PWA works across devices when hosted securely; a signed native Windows/Tauri installer is not included in this release.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The suite uses fake provider responses and does not require provider keys. To verify a real account, use **Test connection** in Settings.

## API routes

- `GET /api/status` — app and active provider state.
- `GET /api/agents` — agent catalog and declared capabilities.
- `GET /api/settings` / `POST /api/settings` — provider configuration; secrets are not returned.
- `POST /api/settings/test` — sends a small test request to the selected model.
- `POST /api/research` — search Wikipedia and configured live web sources.
- `GET /api/workspace/files` — list supported files in the configured workspace.
- `POST /api/code/proposals` and `POST /api/code/proposals/{id}/apply` — generate and approve code changes.
- `POST /api/chat` — run an agent or the coordinator workflow.
- `GET /api/tasks` and `GET /api/tasks/{task_id}` — task state and activity events.
- `GET /api/docs` — FastAPI's interactive API documentation.

## Security and boundaries

- Keep `.env` private. Credentials are stored under provider-specific environment names; the original `AN2X_API_KEY` is read only as an OpenAI migration fallback.
- AN2X starts on localhost. Keep it there until login protection and HTTPS deployment are configured.
- Provider URLs require HTTPS except local loopback model servers over HTTP. Redirects are disabled and provider response bodies are not exposed to the browser.
- Research excerpts are untrusted input. Coding proposals cannot delete files or run commands, and approved changes are checked against their original file snapshots before writing.
- Persistent semantic memory, terminal/Python tools, Git operations, native Tauri packaging, and a hosted deployment are not in this release.

## Project structure

```text
AN2X/
├── app/agents/       # agent prompts and coordinator orchestration
├── app/core/         # local configuration and provider credential selection
├── app/providers/    # provider registry and native/OpenAI-compatible adapters
├── app/tools/        # live research and approval-gated workspace operations
├── app/static/       # responsive dashboard and PWA assets
├── app/database.py   # SQLite chat, proposal, and task activity storage
├── app/main.py       # FastAPI application and routes
└── tests/            # API, provider, orchestration, database, and workspace tests
```
