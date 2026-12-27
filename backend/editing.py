"""Scoped source retrieval and per-edit model selection for verified releases."""

import sqlite3
from collections.abc import Callable
from time import monotonic

from fastapi import Request
from pydantic import Field, model_validator

from .adapters import RunError
from .connections import choices
from .context import ContextMode, source_context
from .orchestration import ModelChoice
from .profiles import Tag, configured
from .routing import NoRoute, Router, reservation
from .source_tree import Tree
from .store import Conflict


class EditOptions(ModelChoice):
    context_mode: ContextMode = "standard"
    retrieval_budget: int = Field(default=1024, ge=64, le=4096)
    max_cost_microusd: int | None = Field(default=None, ge=0, le=10**10)
    candidates: list[ModelChoice] = Field(default_factory=list, max_length=7)

    @model_validator(mode="after")
    def validate_choices(self):
        if self.provider == "auto":
            if self.model != "auto" or not self.candidates:
                raise ValueError("Approve specific automatic candidates")
            if len({c.provider for c in self.candidates}) != len(self.candidates):
                raise ValueError("Duplicate automatic candidate")
        elif self.candidates:
            raise ValueError("A fixed edit accepts only the selected model")
        return self


def edit_pool(request: Request, options: EditOptions):
    session = choices(request)
    pool = {}
    for choice in options.candidates or [options]:
        name = choice.provider
        if name in ("live", "messages"):
            adapter, profile = configured(name)
        elif name in session:
            selection = session[name]
            if options.provider == "auto" and not selection.auto:
                raise RunError("Session model has not opted into automatic routing")
            adapter, profile = selection.adapter, selection.profile()
        else:
            raise RunError(
                "Model unavailable. Reconnect or refresh the approved selection."
            )
        if adapter.model != choice.model:
            raise Conflict("Model selection changed. Review and try again.")
        pool[name] = (adapter, profile)
    return Router(pool, include_configured=False)


def related_source(
    tree: Tree, files: dict[str, str], change: dict, history: list[dict], record: dict
):
    target = change["target"]
    mode = change["context_mode"]
    record.update(
        mode=mode,
        target=target,
        target_bytes=len(files[target].encode()),
        parent=change["parent"],
    )
    if mode == "standard":
        excerpts = tree.context(target)
        record.update(
            source_bytes=sum(len(text.encode()) for text in excerpts.values()),
            ranges=[
                {"path": name, "start": 1, "end": len(text.splitlines())}
                for name, text in excerpts.items()
            ],
        )
        return excerpts
    eligible = set(tree.owners) - {target}
    query = " ".join(
        [
            change["instruction"],
            *(turn["instruction"] for turn in reversed(history)),
        ]
    )
    try:
        return source_context(
            files,
            query,
            mode,
            change["retrieval_budget"],
            record.update,
            eligible=eligible,
        )
    except (ValueError, sqlite3.Error) as exc:
        raise RunError(
            "Could not build the selected context. Check SQLite FTS5 or reduce the source size."
        ) from exc


class EditDispatcher:
    """Reserve before dispatch. Never persist prompts, credentials or arbitrary provider metadata."""

    def __init__(
        self,
        router: Router,
        options: EditOptions,
        role: str,
        log: list[dict],
        save: Callable[[], None],
    ):
        self.router = router
        self.remaining = options.max_cost_microusd
        self.enforce = (
            options.provider == "auto"
            or options.context_mode != "standard"
            or self.remaining is not None
        )
        self.role: Tag = {
            "frontend": "frontend",
            "backend": "backend",
            "database": "backend",
        }.get(role, "general")
        self.log = log
        self.save = save

    async def request(self, prompt: str, message: str, history: list[dict], **kwargs):
        source = kwargs.get("source", False)
        limit = kwargs.get("limit", 2048)
        entry = {
            "phase": "edit" if source else "design",
            "tag": self.role if source else "general",
            "output_limit": limit,
            "remaining_before": self.remaining,
            "prompt_tokens": None,
            "completion_tokens": None,
            "estimated_microusd": None,
        }
        self.log.append(entry)
        try:
            adapter, route = self.router.select(
                entry["tag"],
                prompt,
                message,
                history,
                self.remaining,
                output_limit=limit,
                enforce_context=self.enforce,
            )
        except NoRoute:
            entry["status"] = "blocked"
            raise
        profile = self.router.pool[route["provider"]][1]
        entry.update(
            {
                k: route[k]
                for k in (
                    "provider",
                    "model",
                    "strength",
                    "input_allowance",
                    "reserved_microusd",
                )
            }
        )
        if self.remaining is not None:
            self.remaining -= route["reserved_microusd"]
        entry.update(status="dispatched", remaining_after=self.remaining)
        self.save()
        start = monotonic()
        try:
            reply, usage = await adapter.request(prompt, message, history, **kwargs)
            for key in ("prompt_tokens", "completion_tokens"):
                value = (usage or {}).get(key)
                if type(value) is int and value >= 0:
                    entry[key] = value
            if (
                entry["prompt_tokens"] is not None
                and entry["completion_tokens"] is not None
            ):
                entry["estimated_microusd"] = reservation(
                    profile, entry["prompt_tokens"], entry["completion_tokens"]
                )
            entry["status"] = "returned"
            return reply, usage
        finally:
            entry["elapsed_ms"] = round((monotonic() - start) * 1000)
            if entry["status"] == "dispatched":
                entry["status"] = "failed"
