# AN2X — local AI research and coding workspace

 Demo
Live Demo: [https://app-0d7de67ef14a303b.up.railway.app/](https://app-0d7de67ef14a303b.up.railway.app/)

AN2X is a FastAPI application with a responsive web interface and installable PWA shell. Its coordinator can delegate bounded work to specialist agents. Research uses live Wikipedia results and optional Brave web search. Coding changes are shown as diffs and are written only after the user approves them.

## Included in v0.6.0

- **AI providers:** OpenAI, Anthropic Claude, Google Gemini, OpenRouter, Groq, Ollama, and custom OpenAI-compatible endpoints. Anthropic and Gemini use their native request formats; the other listed providers use chat completions.
- **Provider controls:** Per-provider local credentials, editable model IDs, endpoint validation, connection test, request timeout, one bounded retry for rate limits and temporary server errors, and sanitized provider failures.
- **Multi-model collaboration:** Explicitly ask every connected provider in parallel, then synthesize successful answers. The current request and recent conversation context go to each connected provider and may use more API quota. The mode is off by default and needs at least two configured providers.
- **Research:** Wikipedia search and article extracts work without a key. Optional Brave Search API access provides broader live web results. Search results include source links and excerpts; the web is searched on demand rather than downloaded in full.
- **Coding workspace:** Read selected project files, generate proposed edits, inspect diffs, and apply only after explicit approval. There is no shell command execution.
- **Agent activity and SQLite chat history.**
- **Responsive web dashboard, logo, manifest, and service worker** for installable browser apps on supported phones and computers.
- **Multilingual chat:** choose English, Arabic, French, German, or Polish. AN2X adds a reply-language and evidence-quality instruction to every agent call.
- **Voice:** optional microphone input and local device speech synthesis for assistant replies. Browser/WebView support and installed language voices affect availability.
- **Chat research:** enable **Search web** for a message to attach current Wikipedia and configured Brave sources to that turn.
- **Safe source links:** URLs in answers and citations are HTTPS links; the desktop app opens them in your default browser after your click.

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

## Windows desktop EXE

The source package includes a PyInstaller build. To build `AN2X.exe` on Windows with Python 3.12+:

```powershell
py -3.12 -m venv .venv-desktop
.\.venv-desktop\Scripts\Activate.ps1
python -m pip install -r requirements-desktop.txt
./build_windows.ps1
```

The EXE opens AN2X in its own Windows WebView2 window and starts the same local FastAPI backend on a loopback-only port. It copies an existing project `.env` and SQLite database to `%LOCALAPPDATA%\AN2X` on first launch; secrets are not embedded in the executable. Provider settings and conversation history then live under that user profile. The coding workspace defaults to `Documents\AN2X-Workspace` for the desktop build. Windows 11 includes WebView2; most Windows 10 devices have it, and Microsoft provides an Evergreen Runtime installer for machines without it.

Run `AN2X.exe` to use the app. `package_release.py` builds a ZIP with the executable and source while leaving out `.env`, local chat history, and build caches.

The EXE is unsigned. Windows SmartScreen may ask you to confirm that you trust the file. Run a release build only from source you trust.

## Phone, PC, and domain access

The dashboard is responsive and includes a PWA manifest and service worker. On a public domain with HTTPS, open the site from a phone or PC browser and choose **Install AN2X** (or the browser's add-to-home-screen option). The PWA uses the same server and SQLite data across devices.

This build has **not** been deployed to a public domain. The backend defaults to `127.0.0.1` and has no user login, so it is not ready for public exposure. Domain access needs a domain, DNS provider, and hosting target; HTTPS and authentication must be configured before deployment. The PWA can serve phones and PCs once hosted securely. The Windows EXE is available but unsigned; there is no separate installer in this release.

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
- Semantic/long-term memory retrieval, terminal/Python tools, Git operations, automated website interaction, communications integrations, a signed installer, and a hosted deployment are not in this release. Chat is persisted locally and up to 24 prior messages are sent as model context.
- Provider credentials remain in the local per-user `.env` file and are not encrypted at rest yet. Cloud accounts, GitHub OAuth/write actions, installable skills/plugins, unattended code execution, and full game-engine automation remain planned. DeepSeek can be configured with the custom OpenAI-compatible endpoint.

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
