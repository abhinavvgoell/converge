"""Deterministic fixture responses for offline development."""

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Specification(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    goal: str = Field(min_length=1, max_length=2000)
    template: Literal["todo", "expense", "inventory"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


def parse_reply(text: str) -> dict:
    payload = text.strip()
    if payload.startswith("```") and payload.endswith("```"):
        payload = payload[3:-3].strip()
        if payload[:4].lower() == "json":
            payload = payload[4:].lstrip()
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    return value


class FixtureProvider:
    def plan(self, spec: Specification) -> dict:
        tasks = [
            {"id": "contract", "depends_on": []},
            {"id": "backend", "depends_on": ["contract"]},
            {"id": "frontend", "depends_on": ["contract"]},
            {"id": "verify", "depends_on": ["backend", "frontend"]},
        ]
        return parse_reply(json.dumps({"spec": spec.model_dump(), "tasks": tasks}))

    def calls(self, task: str) -> list[dict]:
        path = {"backend": "app.py", "frontend": "index.html"}[task]
        return [{"tool": "read_file", "path": path}, {"tool": "run_checks"}]
