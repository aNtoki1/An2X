"""Provider catalog and dispatch for native and OpenAI-compatible APIs."""

from app.providers.native import anthropic_completion, gemini_completion
from app.providers.openai_compatible import chat_completion_for_provider, validate_base_url

PROVIDERS = {
    "openai": {"label": "OpenAI", "base_url": "https://api.openai.com/v1", "model": "gpt-5.4-mini", "key_required": True},
    "anthropic": {"label": "Anthropic Claude", "base_url": "https://api.anthropic.com", "model": "claude-sonnet-5-5", "key_required": True},
    "gemini": {"label": "Google Gemini", "base_url": "https://generativelanguage.googleapis.com", "model": "gemini-4-carbon", "key_required": True},
    "openrouter": {"label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "model": "openrouter/auto", "key_required": True},
    "groq": {"label": "Groq", "base_url": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile", "key_required": True},
    "ollama": {"label": "Ollama", "base_url": "http://localhost:11434/v1", "model": "qwen2.5-coder:7b", "key_required": False},
    "custom": {"label": "Custom OpenAI-compatible", "base_url": "https://api.openai.com/v1", "model": "your-model-id", "key_required": False},
}


def validate_provider_settings(provider: str, base_url: str) -> str:
    if provider not in PROVIDERS:
        raise ValueError("Choose one of the supported providers.")
    if provider in {"anthropic", "gemini"}:
        # The native adapters use official fixed API endpoints; accepting a user URL
        # here would imply custom endpoint support they do not implement.
        return PROVIDERS[provider]["base_url"]
    validated = validate_base_url(base_url)
    return validated


async def complete(provider: str, base_url: str, api_key: str, model: str,
                   messages: list[dict]) -> str:
    if provider not in PROVIDERS:
        raise ValueError("Choose one of the supported providers.")
    if PROVIDERS[provider]["key_required"] and not api_key:
        raise ValueError(f"No {PROVIDERS[provider]['label']} API key configured. Open Settings to add it.")
    if provider == "anthropic":
        return await anthropic_completion(api_key, model, messages)
    if provider == "gemini":
        return await gemini_completion(api_key, model, messages)
    return await chat_completion_for_provider(provider, base_url, api_key, model, messages)
