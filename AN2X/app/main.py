from contextlib import asynccontextmanager
from pathlib import Path
import logging
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app.core.config import get_provider_api_key, get_settings, save_provider_settings
from app.agents.prompts import AGENTS, AGENT_DESCRIPTIONS
from app.agents.orchestrator import run_orchestration
from app.agents.multimodel import connected_profiles, collaborate
from app.providers.registry import PROVIDERS, complete, validate_provider_settings
from app.tools.research import search_research
from app.agents.coding import generate_proposal
from app.tools.workspace import apply_approved_edits, list_workspace_files, read_workspace_files
from app import database

BASE = Path(__file__).resolve().parent
logger = logging.getLogger("an2x")
SUPPORTED_LANGUAGES = {"en", "ar", "fr", "de", "pl"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.initialize()
    yield


app = FastAPI(title="AN2X", version="0.6.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


async def chat_completion(base_url: str, api_key: str, model: str, messages: list[dict]):
    """Keep the orchestration callback stable while dispatching to the active adapter."""
    settings = get_settings()
    return await complete(settings["provider"], base_url, api_key, model, messages)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    agent: str = Field(default="coordinator", max_length=32)
    language: str = Field(default="en", max_length=8)
    research_enabled: bool = False
    multi_model: bool = False

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must contain non-whitespace text.")
        return value

    @field_validator("language")
    @classmethod
    def language_must_be_supported(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in SUPPORTED_LANGUAGES:
            raise ValueError("Choose English, Arabic, French, German, or Polish.")
        return value


class SettingsRequest(BaseModel):
    provider: str = Field(default="openai", min_length=1, max_length=80)
    base_url: str = Field(min_length=8, max_length=500)
    api_key: str = Field(default="", max_length=500)
    web_search_api_key: str = Field(default="", max_length=500)
    model: str = Field(min_length=1, max_length=200)

    @field_validator("provider", "base_url", "api_key", "web_search_api_key", "model")
    @classmethod
    def reject_newlines(cls, value: str) -> str:
        if "\n" in value or "\r" in value:
            raise ValueError("Settings values cannot contain line breaks.")
        return value.strip()

    @field_validator("provider", "model")
    @classmethod
    def values_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Provider name and model ID cannot be blank.")
        return value.strip()

    @field_validator("provider")
    @classmethod
    def provider_must_be_supported(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in PROVIDERS:
            raise ValueError("Choose a supported AI provider.")
        return value


class ResearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=600)
    language: str = Field(default="en", max_length=8)

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Search query must contain text.")
        return value

    @field_validator("language")
    @classmethod
    def language_must_be_supported(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in SUPPORTED_LANGUAGES:
            raise ValueError("Choose English, Arabic, French, German, or Polish.")
        return value


class CodeProposalRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=4000)
    context_paths: list[str] = Field(default_factory=list, max_length=5)
    language: str = Field(default="en", max_length=8)

    @field_validator("instruction")
    @classmethod
    def instruction_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Coding goal must contain text.")
        return value

    @field_validator("language")
    @classmethod
    def language_must_be_supported(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in SUPPORTED_LANGUAGES:
            raise ValueError("Choose English, Arabic, French, German, or Polish.")
        return value


@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/service-worker.js")
def service_worker():
    return FileResponse(BASE / "static" / "service-worker.js", media_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/"})


@app.get("/api/status")
def status():
    settings = get_settings()
    provider_configured = bool(settings["api_key"]) or not PROVIDERS.get(settings["provider"], {}).get("key_required", True)
    return {"app": "AN2X", "version": app.version, "configured": provider_configured,
            "provider": settings["provider"], "model": settings["model"],
            "web_search_configured": bool(settings["web_search_api_key"])}


@app.get("/api/agents")
def agents():
    capabilities = {
        "coordinator": [],
        "coding": ["workspace.read", "code.propose", "code.apply (explicit user approval required)"],
        "research": ["wikipedia.search", "web.search (requires optional Brave API key)"],
    }
    return {"agents": [
        {"id": agent_id, "description": AGENT_DESCRIPTIONS[agent_id],
         "coordinator": agent_id == "coordinator", "tools": capabilities.get(agent_id, [])}
        for agent_id in AGENTS
    ]}


@app.post("/api/research")
async def research(body: ResearchRequest):
    settings = get_settings()
    return await search_research(body.query, settings["web_search_api_key"], body.language)


@app.get("/api/workspace/files")
def workspace_files():
    root = Path(get_settings()["workspace_root"]).expanduser()
    if not root.exists() or not root.is_dir():
        raise HTTPException(400, "Configured coding workspace is not available.")
    return {"workspace": root.name or "workspace", "files": list_workspace_files(root)}


@app.get("/api/workspace/files/{relative_path:path}")
def workspace_file(relative_path: str):
    root = Path(get_settings()["workspace_root"]).expanduser()
    normal_path = relative_path.replace("\\", "/")
    try:
        content = read_workspace_files(root, [normal_path])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"path": normal_path, "content": content[normal_path]}


@app.post("/api/code/proposals")
async def code_proposal(body: CodeProposalRequest):
    settings = get_settings()
    settings["response_language"] = body.language
    root = Path(settings["workspace_root"]).expanduser()
    try:
        proposal = await generate_proposal(
            root=root, instruction=body.instruction, context_paths=body.context_paths,
            settings=settings, completion=chat_completion,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    proposal_id = str(uuid.uuid4())
    database.create_code_proposal(proposal_id, proposal["summary"], proposal["context_paths"], proposal["edits"])
    return {
        "id": proposal_id,
        "summary": proposal["summary"],
        "status": "pending",
        "files": [{"path": edit["path"], "diff": edit["diff"]} for edit in proposal["edits"]],
    }


@app.post("/api/code/proposals/{proposal_id}/apply")
def apply_code_proposal(proposal_id: str):
    proposal = database.get_code_proposal(proposal_id)
    if proposal is None:
        raise HTTPException(404, "Code proposal not found.")
    if proposal["status"] != "pending":
        raise HTTPException(409, "This proposal has already been applied.")
    root = Path(get_settings()["workspace_root"]).expanduser()
    try:
        changed = apply_approved_edits(root, proposal["edits"], set(proposal["context_paths"]))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except OSError as exc:
        logger.error("Code proposal apply failed with %s", type(exc).__name__)
        raise HTTPException(500, "Could not apply the approved code proposal.") from exc
    database.mark_code_proposal_applied(proposal_id)
    return {"ok": True, "status": "applied", "files": changed}


@app.get("/api/settings")
def read_settings():
    settings = get_settings()
    return {"provider": settings["provider"], "base_url": settings["base_url"],
            "model": settings["model"], "has_api_key": bool(settings["api_key"]),
            "has_web_search_api_key": bool(settings["web_search_api_key"]),
            "providers": [{"id": provider_id, **metadata} for provider_id, metadata in PROVIDERS.items()]}


@app.get("/api/providers/connected")
def connected_providers():
    settings = get_settings()
    return {"providers": [
        {"id": item["id"], "label": item["label"], "model": item["model"], "base_url": item["base_url"]}
        for item in connected_profiles(settings)
    ]}


@app.post("/api/settings")
def update_settings(body: SettingsRequest):
    try:
        base_url = validate_provider_settings(body.provider, body.base_url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    save_provider_settings(body.provider, base_url, body.api_key, body.model, body.web_search_api_key)
    return {"ok": True, "message": "Settings saved locally."}


@app.post("/api/settings/test")
async def test_provider_connection(body: SettingsRequest):
    try:
        base_url = validate_provider_settings(body.provider, body.base_url)
        api_key = body.api_key or get_provider_api_key(body.provider)
        await complete(body.provider, base_url, api_key, body.model, [
            {"role": "system", "content": "Reply with exactly: AN2X connection successful."},
            {"role": "user", "content": "Connection test."},
        ])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"ok": True, "message": f"Connected to {PROVIDERS[body.provider]['label']} with model {body.model}."}


@app.get("/api/messages")
def messages():
    return {"messages": database.get_messages()}


@app.delete("/api/messages")
def delete_messages():
    database.clear_messages()
    return {"ok": True}


@app.get("/api/tasks")
def tasks():
    return {"tasks": database.get_tasks()}


@app.get("/api/tasks/{task_id}")
def task(task_id: str):
    result = database.get_task(task_id)
    if result is None:
        raise HTTPException(404, "Task not found.")
    return result


@app.post("/api/chat")
async def chat(body: ChatRequest):
    if body.agent not in AGENTS:
        raise HTTPException(422, "Unknown agent.")

    settings = get_settings()
    settings["response_language"] = body.language
    history = database.get_messages(limit=60)
    task_id = str(uuid.uuid4())
    database.create_task(task_id, body.agent)
    database.add_task_event(task_id, "task.started", body.agent, {"message_length": len(body.message)})
    database.add_message("user", body.message, body.agent, task_id)

    def record_activity(event: str, agent: str | None, details: dict):
        database.add_task_event(task_id, event, agent, details)

    try:
        if body.multi_model:
            from app.tools.research import evidence_prompt

            sources: list[dict[str, str]] = []
            research_context = ""
            if body.research_enabled:
                database.add_task_event(task_id, "research.started", "research", {"reason": "Parallel model request."})
                bundle = await search_research(body.message, settings["web_search_api_key"], body.language)
                sources = bundle.get("sources", [])
                research_context = "\n\n" + evidence_prompt(bundle)
                database.add_task_event(task_id, "research.completed", "research", {"source_count": len(sources)})

            def record_provider(provider_id: str, succeeded: bool):
                database.add_task_event(task_id, "model.completed" if succeeded else "model.failed",
                                        provider_id, {"provider": provider_id})

            multi_result = await collaborate(
                message=body.message, history=history, settings=settings,
                research_context=research_context, on_provider=record_provider,
            )
            answer = multi_result["answer"]
            agents_used = ["coordinator"]
            database.add_message("assistant", answer, body.agent, task_id, sources)
            database.set_task_status(task_id, "completed", agents_used)
            database.add_task_event(task_id, "task.completed", "coordinator", {
                "routing_mode": "parallel", "providers_used": multi_result["providers_used"],
                "providers_failed": multi_result["providers_failed"],
            })
            return {"answer": answer, "agent": body.agent, "model": settings["model"],
                    "task_id": task_id, "agents_used": agents_used, "delegated": True,
                    "sources": sources, "providers_used": multi_result["providers_used"],
                    "provider_models": multi_result["models"]}

        result = await run_orchestration(
            message=body.message, selected_agent=body.agent, history=history,
            settings=settings, completion=chat_completion, on_activity=record_activity,
            research=lambda query: search_research(query, settings["web_search_api_key"], body.language),
            research_enabled=body.research_enabled,
        )
        database.add_message("assistant", result.answer, body.agent, task_id, result.sources)
        database.set_task_status(task_id, "completed", result.agents_used)
        database.add_task_event(task_id, "task.completed", "coordinator" if result.delegated else body.agent,
                                {"agents_used": result.agents_used, "delegated": result.delegated})
        return {"answer": result.answer, "agent": body.agent, "model": settings["model"],
                "task_id": task_id, "agents_used": result.agents_used, "delegated": result.delegated,
                "sources": result.sources, "providers_used": [settings["provider"]]}
    except ValueError as exc:
        database.set_task_status(task_id, "failed", error="Configuration error")
        database.add_task_event(task_id, "task.failed", body.agent, {"error": "Configuration error"})
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        database.set_task_status(task_id, "failed", error=str(exc))
        database.add_task_event(task_id, "task.failed", body.agent, {"error": str(exc)})
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        logger.error("Task %s failed with %s", task_id, type(exc).__name__)
        database.set_task_status(task_id, "failed", error="Unexpected server error")
        database.add_task_event(task_id, "task.failed", body.agent, {"error": "Unexpected server error"})
        raise HTTPException(500, "Task failed due to an unexpected server error.") from exc
