# AN2X development plan

## Project audit

The supplied v0.1 archive was a small FastAPI service with a static dashboard, one OpenAI-compatible adapter, agent prompts, and SQLite chat history. It did not have coordinator delegation, task activity, source research, workspace coding approvals, a provider registry, or mobile-installable web assets. Those existing features have been extended incrementally rather than replacing the application.

## Milestones

| Milestone | Scope | Status |
| --- | --- | --- |
| 1. Audit and stabilize | Input validation, safer provider failures, database migration, and regression coverage. | Complete in v0.2.0 |
| 2. Coordinator and specialist framework | Model-driven plans; up to three known specialist subtasks; task state and activity history. | Complete in v0.2.0 |
| 3. Multi-provider integrations | Native Anthropic and Gemini adapters; OpenAI-compatible provider registry; per-provider keys; connection tests and bounded retry. | Complete in v0.4.0 |
| 4. Research and coding tools | Live Wikipedia and optional web search; constrained workspace proposals with explicit apply approval. | Initial release in v0.3.0 |
| 5. Persistent memory | Project memory, retrieval/search, editing, deletion, and semantic search. | Planned |
| 6. Dashboard and live monitoring | Agent directory, activity monitor, research/coding screens, provider settings, logo, and responsive PWA shell. | Initial release in v0.4.0; richer controls planned |
| 7. Desktop and mobile integration | Installable web app uses the shared backend. Native Tauri build and signed installer. | PWA foundation complete; Tauri installer planned |
| 8. Release and hosting | Authentication, HTTPS, domain/DNS deployment, broader operational security, and packaged releases. | Planned; domain/host details required |

## Architecture decisions

- Use one selected provider and model for coordinator planning, specialist work, synthesis, and coding proposals.
- Keep providers behind one dispatch interface, but convert request formats for Anthropic and Gemini instead of treating their APIs as interchangeable.
- Store credentials in provider-specific `.env` variables. Keep compatibility with the original `AN2X_API_KEY` only for an existing OpenAI configuration.
- Restrict provider requests to validated HTTPS endpoints, except loopback model servers over HTTP. Do not follow redirects or return provider error bodies to the browser.
- Retry only once on HTTP 429 and temporary 5xx failures. Keep the retry delay short and bounded.
- Search Wikipedia directly; broader web search is optional and uses a Brave Search API key. Results are retrieved on demand and linked as citations.
- Allow the coding workflow to read selected workspace files and apply reviewed diffs only. Do not execute model-generated shell commands.
- Run coordinator specialist subtasks sequentially to limit memory and CPU use on the target 8 GB PC.
- Keep the service bound to localhost until login protection and HTTPS are installed. Do not expose the current app to a LAN or public host.

## Verification

Run `python -m unittest discover -s tests -v` from the project directory. Unit and API tests mock model requests and need no provider key. A real account should be checked with the **Test connection** control. A public PWA install requires a domain, DNS provider, hosting target, HTTPS, and authentication setup.
