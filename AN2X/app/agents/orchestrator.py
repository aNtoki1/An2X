"""Bounded, auditable multi-agent orchestration without tool execution."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, Field, ValidationError

from app.agents.prompts import AGENTS, COORDINATOR_PLAN_PROMPT

logger = logging.getLogger(__name__)
MAX_SPECIALIST_TASKS = 3
MAX_CONTEXT_MESSAGES = 24
MAX_CONTEXT_CHARS = 2000
MAX_TASK_INSTRUCTION = 2000


class SpecialistTask(BaseModel):
    agent: str = Field(min_length=1, max_length=32)
    instruction: str = Field(min_length=1, max_length=MAX_TASK_INSTRUCTION)


class TaskPlan(BaseModel):
    reason: str = Field(default="", max_length=500)
    tasks: list[SpecialistTask] = Field(default_factory=list, max_length=MAX_SPECIALIST_TASKS)


@dataclass
class OrchestrationResult:
    answer: str
    agents_used: list[str]
    delegated: bool
    sources: list[dict[str, str]] = field(default_factory=list)


Completion = Callable[[str, str, str, list[dict[str, str]]], Any]
ActivityCallback = Callable[[str, str | None, dict[str, Any]], None]
ResearchCallback = Callable[[str], Awaitable[dict[str, Any]]]
LANGUAGE_NAMES = {"en": "English", "ar": "Arabic", "fr": "French", "de": "German", "pl": "Polish"}


def _emit(on_activity: ActivityCallback, event: str, agent: str | None = None, **details: Any) -> None:
    on_activity(event, agent, details)


def _context_messages(history: list[dict[str, str]]) -> list[dict[str, str]]:
    messages = []
    for item in history[-MAX_CONTEXT_MESSAGES:]:
        content = item.get("content")
        if item.get("role") not in {"user", "assistant"} or not isinstance(content, str):
            continue
        if len(content) > MAX_CONTEXT_CHARS:
            content = content[:MAX_CONTEXT_CHARS] + "\n[Earlier message truncated for context size.]"
        messages.append({"role": item["role"], "content": content})
    return messages


def _append_research_sources(target: list[dict[str, str]], new_sources: list[dict[str, str]]) -> list[dict[str, str]]:
    added = []
    for source in new_sources:
        item = dict(source)
        item["id"] = f"S{len(target) + 1}"
        target.append(item)
        added.append(item)
    return added


def _read_plan(raw: str) -> TaskPlan:
    """Parse and strictly validate the coordinator's untrusted JSON output."""
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Coordinator did not return a JSON plan")
    plan = TaskPlan.model_validate(json.loads(raw[start : end + 1]))
    allowed = set(AGENTS) - {"coordinator"}
    if any(task.agent not in allowed for task in plan.tasks):
        raise ValueError("Coordinator returned an unknown specialist")
    return plan


async def _complete(
    completion: Completion,
    settings: dict[str, str],
    messages: list[dict[str, str]],
) -> str:
    language = settings.get("response_language", "en")
    language_name = LANGUAGE_NAMES.get(language, "English")
    policy = (
        f"Reply in {language_name}. Preserve code syntax and quoted material in its original language. "
        "Prioritize accuracy over agreement. Check claims against available evidence and source quality, distinguish "
        "fact from inference, and state uncertainty plainly. Correct false premises respectfully. Do not create false "
        "equivalence when evidence weighs strongly in one direction. Describe credible disagreement and evidence limits "
        "where relevant. No answer can guarantee freedom from bias. Never invent sources, tool results, or actions."
    )
    request_messages = [dict(item) for item in messages]
    if request_messages and request_messages[0].get("role") == "system":
        request_messages[0]["content"] += "\n\n" + policy
    else:
        request_messages.insert(0, {"role": "system", "content": policy})
    result = await completion(settings["base_url"], settings["api_key"], settings["model"], request_messages)
    if not isinstance(result, str) or not result.strip():
        raise RuntimeError("The provider returned an empty response.")
    return result.strip()


async def run_orchestration(
    *,
    message: str,
    selected_agent: str,
    history: list[dict[str, str]],
    settings: dict[str, str],
    completion: Completion,
    on_activity: ActivityCallback,
    research: ResearchCallback | None = None,
    research_enabled: bool = False,
) -> OrchestrationResult:
    """Answer directly with a selected specialist, or plan and delegate a request.

    The coordinator is allowed to choose only from the registered specialist prompts.
    Tool execution is deliberately outside this milestone.
    """
    context = _context_messages(history)
    sources: list[dict[str, str]] = []
    research_evidence = ""
    if research_enabled and research:
        from app.tools.research import evidence_prompt

        _emit(on_activity, "research.started", "research", reason="User enabled web search.")
        bundle = await research(message)
        bundle = {**bundle, "sources": _append_research_sources(sources, bundle.get("sources", []))}
        research_evidence = "\n\n" + evidence_prompt(bundle)
        _emit(on_activity, "research.completed", "research", source_count=len(sources))
    model_message = message + research_evidence
    if selected_agent != "coordinator":
        _emit(on_activity, "agent.started", selected_agent)
        user_content = model_message
        if selected_agent == "research" and research and not research_enabled:
            from app.tools.research import evidence_prompt

            _emit(on_activity, "research.started", selected_agent)
            bundle = await research(message)
            bundle = {**bundle, "sources": _append_research_sources(sources, bundle.get("sources", []))}
            user_content += "\n\n" + evidence_prompt(bundle)
            _emit(on_activity, "research.completed", selected_agent, source_count=len(sources))
        messages = [{"role": "system", "content": AGENTS[selected_agent]}, *context,
                    {"role": "user", "content": user_content}]
        answer = await _complete(completion, settings, messages)
        _emit(on_activity, "agent.completed", selected_agent)
        return OrchestrationResult(answer, [selected_agent], False, sources)

    _emit(on_activity, "plan.started", "coordinator")
    plan_messages = [{"role": "system", "content": COORDINATOR_PLAN_PROMPT}, *context,
                     {"role": "user", "content": model_message}]
    raw_plan = await _complete(completion, settings, plan_messages)
    try:
        plan = _read_plan(raw_plan)
    except (ValueError, ValidationError, json.JSONDecodeError) as exc:
        logger.warning("Coordinator plan invalid; answering without delegation (%s)", type(exc).__name__)
        _emit(on_activity, "plan.fallback", "coordinator", reason="Invalid plan; handled directly.")
        answer = await _complete(
            completion,
            settings,
            [{"role": "system", "content": AGENTS["coordinator"]}, *context,
             {"role": "user", "content": model_message}],
        )
        _emit(on_activity, "agent.completed", "coordinator")
        return OrchestrationResult(answer, ["coordinator"], False, sources)

    _emit(on_activity, "plan.created", "coordinator", reason=plan.reason,
          tasks=[task.model_dump() for task in plan.tasks])
    if not plan.tasks:
        _emit(on_activity, "agent.started", "coordinator")
        answer = await _complete(
            completion,
            settings,
            [{"role": "system", "content": AGENTS["coordinator"]}, *context,
             {"role": "user", "content": model_message}],
        )
        _emit(on_activity, "agent.completed", "coordinator")
        return OrchestrationResult(answer, ["coordinator"], False, sources)

    from app.tools.research import evidence_prompt

    results: list[tuple[str, str]] = []
    agents_used: list[str] = []
    for index, task in enumerate(plan.tasks, start=1):
        _emit(on_activity, "agent.started", task.agent, task_number=index,
              instruction=task.instruction)
        assigned_work = f"Original user request:\n{model_message}\n\nYour assigned subtask:\n{task.instruction}"
        if task.agent == "research" and research and not research_enabled:
            _emit(on_activity, "research.started", task.agent, task_number=index)
            bundle = await research(task.instruction)
            bundle = {**bundle, "sources": _append_research_sources(sources, bundle.get("sources", []))}
            assigned_work += "\n\n" + evidence_prompt(bundle)
            _emit(on_activity, "research.completed", task.agent, task_number=index,
                  source_count=len(bundle.get("sources", [])))
        specialist_messages = [
            {"role": "system", "content": AGENTS[task.agent]},
            *context,
            {"role": "user", "content": assigned_work},
        ]
        result = await _complete(completion, settings, specialist_messages)
        results.append((task.agent, result))
        agents_used.append(task.agent)
        _emit(on_activity, "agent.completed", task.agent, task_number=index)

    synthesis = "\n\n".join(
        f"[{agent} specialist result]\n{result}" for agent, result in results
    )
    _emit(on_activity, "synthesis.started", "coordinator")
    answer = await _complete(
        completion,
        settings,
        [
            {"role": "system", "content": AGENTS["coordinator"]},
            *context,
            {"role": "user", "content": (
                f"Original user request:\n{message}\n\n"
                f"Specialist work completed by AN2X:\n{synthesis}\n\n"
                "Synthesize a clear answer. State any gaps. Do not claim actions beyond the work above. "
                "Preserve source references such as [S1] for factual claims based on research.\n\n"
                + (evidence_prompt({"sources": sources, "notices": []}) if sources else "")
            )},
        ],
    )
    _emit(on_activity, "synthesis.completed", "coordinator")
    return OrchestrationResult(answer, agents_used, True, sources)
