"""Native request adapters for Anthropic Messages and Google Gemini."""

from urllib.parse import quote

from app.providers.openai_compatible import post_json


async def anthropic_completion(api_key: str, model: str, messages: list[dict]) -> str:
    if not api_key:
        raise ValueError("No Anthropic API key configured. Open Settings and add your provider API key.")
    system_text = "\n\n".join(
        item["content"] for item in messages
        if item.get("role") == "system" and isinstance(item.get("content"), str)
    )
    conversation = [
        {"role": item["role"], "content": item["content"]}
        for item in messages if item.get("role") in {"user", "assistant"}
        and isinstance(item.get("content"), str)
    ]
    if not conversation:
        raise ValueError("Anthropic requires at least one user or assistant message.")
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {"model": model, "max_tokens": 4096, "messages": conversation}
    if system_text:
        payload["system"] = system_text
    data = await post_json("https://api.anthropic.com/v1/messages", headers, payload)
    content = data.get("content")
    if not isinstance(content, list):
        raise RuntimeError("Anthropic response did not contain message content.")
    text = "\n".join(block["text"] for block in content
                     if isinstance(block, dict) and block.get("type") == "text"
                     and isinstance(block.get("text"), str))
    if not text:
        raise RuntimeError("Anthropic returned no text content.")
    return text


async def gemini_completion(api_key: str, model: str, messages: list[dict]) -> str:
    if not api_key:
        raise ValueError("No Google Gemini API key configured. Open Settings and add your provider API key.")
    system_parts = [
        {"text": item["content"]} for item in messages
        if item.get("role") == "system" and isinstance(item.get("content"), str)
    ]
    contents = []
    for item in messages:
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            continue
        contents.append({"role": "model" if role == "assistant" else "user",
                         "parts": [{"text": content}]})
    if not contents:
        raise ValueError("Gemini requires at least one user or assistant message.")
    payload = {"contents": contents, "generationConfig": {"temperature": 0.7}}
    if system_parts:
        payload["systemInstruction"] = {"parts": system_parts}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(model, safe='')}:generateContent"
    data = await post_json(url, {"x-goog-api-key": api_key, "content-type": "application/json"}, payload)
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("Gemini response did not contain generated content.")
    text = "\n".join(part["text"] for part in parts
                     if isinstance(part, dict) and isinstance(part.get("text"), str))
    if not text:
        raise RuntimeError("Gemini returned no text content.")
    return text
