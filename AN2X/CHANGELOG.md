# Changelog

## 0.6.0 — 2026-12-22

- Added explicit parallel consultation across configured providers, synthesis of successful responses, and fallback to a responding provider when the active provider fails.
- Added a connected-provider endpoint that returns labels and model IDs without credentials.
- Added a disabled-by-default chat control with a data-sharing and API-quota notice.
- Added unit coverage for parallel failures, fallback synthesis, and credential-free provider metadata.

## 0.5.0 — 2026-12-19

- Added a Windows desktop WebView2 shell and isolated per-user settings, SQLite history, and coding workspace paths.
- Applied the user's supplied silver-and-purple AN2X logo to the desktop, dashboard, browser icon, and installable app icons.
- Added English, Arabic, French, German, and Polish reply-language selection, localized dashboard controls, and matching Wikipedia/web search language.
- Added voice input, voice replies, an in-conversation web-search toggle, and safe HTTPS source links that open in the user's default browser.
- Expanded the model context to 24 prior messages while keeping the full conversation in SQLite.
- Added a Windows one-file EXE build script.

## 0.4.1 — 2026-12-19

- Replaced the initial lettermark with the original AN2X Prism Signal mark: a crimson A monogram, geometric frame, and bright signal core.
- Applied consistent vector and raster icons to the sidebar, welcome screen, browser tab, and installable app.

## 0.4.0 — 2026-12-19

- Added native Anthropic Messages and Google Gemini GenerateContent adapters.
- Added OpenAI, OpenRouter, Groq, Ollama, and custom OpenAI-compatible provider selection.
- Added per-provider API key storage, endpoint validation, a live connection test, bounded retry behavior, and sanitized provider errors.
- Added phone/desktop-responsive PWA setup guidance and refreshed the service worker cache.
- Added adapter, retry, and provider-key separation coverage.

## 0.3.0 — 2026-12-19

- Added live Wikipedia search and extracts, with optional Brave Search API web results and cited sources.
- Added workspace browsing and code proposals with explicit diff review and approval before writes.
- Added responsive research and coding screens, AN2X logo assets, and PWA manifest/service worker.

## 0.2.0 — 2026-12-19

- Added model-driven coordinator planning with validated, bounded specialist delegation and final synthesis.
- Added the Memory Agent profile and a structured agent catalog endpoint.
- Added persisted task state, event history, task APIs, and a polling Activity Monitor.
- Added a SQLite migration that retains existing v0.1 chat messages.
- Tightened chat and settings input validation and provider URL parsing.
- Stopped following provider redirects and stopped forwarding provider response bodies to clients.
- Added regression tests, a development plan, and updated setup/API/security documentation.
