"""Adapter for providers that expose the OpenAI chat-completions format."""

import asyncio
import json
from urllib.parse import urlsplit

import httpx


def validate_base_url(base_url: str) -> str:
    value = base_url.strip().rstrip("/")
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        _ = parsed.port  # Accessing port also validates malformed port syntax.
    except ValueError as exc:
        raise ValueError("Provider URL is invalid.") from exc
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if not hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Provider URL must include a host and cannot include credentials, a query, or a fragment.")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and hostname.lower() in local_hosts):
        raise ValueError("Use an HTTPS provider URL (HTTP is allowed only for localhost model servers).")
    return value


async def chat_completion(base_url: str, api_key: str, model: str, messages: list[dict]):
    return await chat_completion_for_provider("openai", base_url, api_key, model, messages)


async def chat_completion_for_provider(provider: str, base_url: str, api_key: str, model: str,
                                       messages: list[dict]):
    if provider in {"openai", "openrouter", "groq"} and not api_key:
        raise ValueError("No API key configured. Open Settings and add your provider API key.")
    url = validate_base_url(base_url) + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {"model": model, "messages": messages}
    data = await post_json(url, headers, payload)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("Provider response did not contain a chat completion.")
    if not isinstance(content, str):
        raise RuntimeError("Provider returned an unsupported chat completion format.")
    return content


async def post_json(url: str, headers: dict[str, str], payload: dict):
    """POST JSON with short bounded retries for rate limits and temporary failures."""
    timeout = httpx.Timeout(90.0, connect=15.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            for attempt in range(2):
                response = await client.post(url, headers=headers, json=payload)
                if attempt == 0 and response.status_code in {429, 500, 502, 503, 504}:
                    retry_after = response.headers.get("Retry-After", "")
                    try:
                        delay = min(max(float(retry_after), 0.0), 2.0)
                    except ValueError:
                        delay = 0.25
                    await asyncio.sleep(delay)
                    continue
                response.raise_for_status()
                try:
                    return response.json()
                except (json.JSONDecodeError, ValueError) as exc:
                    raise RuntimeError("Provider returned invalid JSON.") from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError("Provider request timed out.") from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise RuntimeError("Provider rate limited the request. Try again shortly.") from exc
        if exc.response.status_code in {401, 403}:
            raise RuntimeError("Provider rejected the credentials or access to this model.") from exc
        raise RuntimeError(f"Provider returned HTTP {exc.response.status_code}.") from exc
    except httpx.RequestError as exc:
        raise RuntimeError("Could not connect to the configured provider.") from exc
    raise RuntimeError("Provider request failed.")
