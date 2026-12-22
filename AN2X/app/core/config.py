from pathlib import Path
from dotenv import load_dotenv
import os

from app.core.paths import DEFAULT_WORKSPACE, ENV_FILE, PROJECT_ROOT

ROOT = PROJECT_ROOT
load_dotenv(ENV_FILE)


def get_provider_api_key(provider: str) -> str:
    provider = provider.strip().lower()
    api_key = os.getenv(f"AN2X_{provider.upper()}_API_KEY", "")
    # Migrate the original shared key only for the original OpenAI provider.
    if provider == "openai" and not api_key:
        api_key = os.getenv("AN2X_API_KEY", "")
    return api_key


def get_provider_model(provider: str, fallback: str = "") -> str:
    provider = provider.strip().lower()
    return os.getenv(f"AN2X_{provider.upper()}_MODEL", "").strip() or fallback


def get_provider_base_url(provider: str, fallback: str = "") -> str:
    provider = provider.strip().lower()
    return os.getenv(f"AN2X_{provider.upper()}_BASE_URL", "").strip().rstrip("/") or fallback


def get_settings():
    provider = os.getenv("AN2X_PROVIDER", "openai").strip().lower()
    api_key = get_provider_api_key(provider)
    return {
        "provider": provider,
        "base_url": get_provider_base_url(provider, os.getenv("AN2X_BASE_URL", "https://api.openai.com/v1")),
        "api_key": api_key,
        "web_search_api_key": os.getenv("AN2X_WEB_SEARCH_API_KEY", ""),
        "model": get_provider_model(provider, os.getenv("AN2X_MODEL", "gpt-5.4-mini")),
        "workspace_root": os.getenv("AN2X_WORKSPACE", str(DEFAULT_WORKSPACE)),
        "host": os.getenv("AN2X_APP_HOST", "127.0.0.1"),
        "port": int(os.getenv("AN2X_APP_PORT", "8000")),
    }


def save_provider_settings(provider: str, base_url: str, api_key: str, model: str,
                           web_search_api_key: str = ""):
    """Persist nonempty credentials under provider-specific names in local .env."""
    provider = provider.strip().lower() or "openai"
    values = {
        "AN2X_PROVIDER": provider,
        "AN2X_BASE_URL": base_url.strip().rstrip("/"),
        "AN2X_MODEL": model.strip(),
        f"AN2X_{provider.upper()}_MODEL": model.strip(),
        f"AN2X_{provider.upper()}_BASE_URL": base_url.strip().rstrip("/"),
    }
    if api_key.strip():
        values[f"AN2X_{provider.upper()}_API_KEY"] = api_key.strip()
    if web_search_api_key.strip():
        values["AN2X_WEB_SEARCH_API_KEY"] = web_search_api_key.strip()

    fixed_keys = {
        "AN2X_PROVIDER", "AN2X_BASE_URL", "AN2X_API_KEY", "AN2X_WEB_SEARCH_API_KEY",
        "AN2X_MODEL", "AN2X_WORKSPACE", "AN2X_APP_HOST", "AN2X_APP_PORT",
    }
    existing: dict[str, str] = {}
    preserved_lines: list[str] = []
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                key = key.strip()
                if key in fixed_keys or (key.startswith("AN2X_") and
                                         (key.endswith("_API_KEY") or key.endswith("_MODEL") or key.endswith("_BASE_URL"))):
                    existing[key] = value.strip()
                else:
                    preserved_lines.append(line)
            else:
                preserved_lines.append(line)

    # Respect process-level overrides just as python-dotenv does at startup.
    for key, value in os.environ.items():
        if key in fixed_keys or (key.startswith("AN2X_") and
                                 (key.endswith("_API_KEY") or key.endswith("_MODEL") or key.endswith("_BASE_URL"))):
            existing[key] = value
    existing.update(values)

    lines = [
        "# Local AN2X configuration. Do not share this file.",
        f"AN2X_PROVIDER={existing.get('AN2X_PROVIDER', 'openai')}",
        f"AN2X_BASE_URL={existing.get('AN2X_BASE_URL', 'https://api.openai.com/v1')}",
        f"AN2X_API_KEY={existing.get('AN2X_API_KEY', '')}",
        f"AN2X_WEB_SEARCH_API_KEY={existing.get('AN2X_WEB_SEARCH_API_KEY', '')}",
        f"AN2X_MODEL={existing.get('AN2X_MODEL', 'gpt-5.4-mini')}",
        f"AN2X_WORKSPACE={existing.get('AN2X_WORKSPACE', str(DEFAULT_WORKSPACE))}",
        f"AN2X_APP_HOST={existing.get('AN2X_APP_HOST', '127.0.0.1')}",
        f"AN2X_APP_PORT={existing.get('AN2X_APP_PORT', '8000')}",
    ]
    lines.extend(f"{key}={value}" for key, value in sorted(existing.items())
                 if key.startswith("AN2X_") and key.endswith("_API_KEY")
                 and key not in fixed_keys)
    lines.extend(f"{key}={value}" for key, value in sorted(existing.items())
                 if key.startswith("AN2X_") and key.endswith("_MODEL")
                 and key not in fixed_keys)
    lines.extend(f"{key}={value}" for key, value in sorted(existing.items())
                 if key.startswith("AN2X_") and key.endswith("_BASE_URL")
                 and key not in fixed_keys)
    lines.extend(preserved_lines)
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    load_dotenv(ENV_FILE, override=True)
