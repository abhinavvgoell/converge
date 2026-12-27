"""Compile a bounded task-app specification into a validated dependency graph."""

import asyncio
import hashlib
from graphlib import TopologicalSorter
from html import escape
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from .provider import Specification
from .reference import BLUEPRINTS

Role = Literal["contract", "backend", "frontend", "integration"]
OWNERS = {"backend": "app.py", "frontend": "index.html"}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    spec: Specification
    entity: str = "Item(id:int,title:str,done:bool)"
    endpoints: tuple[str, ...] = (
        "GET /",
        "GET /items",
        "POST /items",
        "PUT /items/{id}",
        "DELETE /items/{id}",
        "GET /summary -> {total:int}",
    )

    @property
    def revision(self):
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: Role
    depends_on: tuple[Role, ...]
    path: str | None
    instruction: str


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    contract: Contract
    tasks: tuple[Task, ...]

    def graph(self):
        return {task.id: task.depends_on for task in self.tasks}

    @model_validator(mode="after")
    def validate_graph(self):
        graph = self.graph()
        roles = {"contract", "integration", *OWNERS}
        if set(graph) != roles or len(graph) != len(self.tasks):
            raise ValueError("Expected one node per role")
        tuple(TopologicalSorter(graph).static_order())
        for task in self.tasks:
            required = set(OWNERS) if task.id == "integration" else set()
            if task.id in OWNERS:
                required.add("contract")
            if set(task.depends_on) != required or len(task.depends_on) != len(
                required
            ):
                raise ValueError("Invalid dependencies")
            if task.path != OWNERS.get(task.id):
                raise ValueError("Invalid file ownership")
        return self


def plan_for(spec: Specification) -> Plan:
    blueprint = BLUEPRINTS.get(spec.template)
    contract = (
        Contract(spec=spec, entity=blueprint.entity)
        if blueprint
        else Contract(spec=spec)
    )
    return Plan(
        contract=contract,
        tasks=(
            Task(
                id="contract",
                depends_on=(),
                path=None,
                instruction="Freeze the API and starter revision.",
            ),
            Task(
                id="backend",
                depends_on=("contract",),
                path="app.py",
                instruction=blueprint.task("backend")
                if blueprint
                else "Preserve CRUD. Use append_file to add a GET /summary endpoint in app.py returning a JSON object with total equal to len(items()).",
            ),
            Task(
                id="frontend",
                depends_on=("contract",),
                path="index.html",
                instruction=blueprint.task("frontend")
                if blueprint
                else f"Use edit_file to change the heading in index.html from <h1>Tasks</h1> to <h1>{escape(spec.title)}</h1><p>Task count: <output id='total'></output></p> in one edit. Set final true. A shared script updates the output.",
            ),
            Task(
                id="integration",
                depends_on=("backend", "frontend"),
                path=None,
                instruction="Merge both commits and verify the integrated app.",
            ),
        ),
    )


async def schedule(plan: Plan, perform):
    graph = TopologicalSorter(plan.graph())
    graph.prepare()
    tasks = {task.id: task for task in plan.tasks}
    while graph.is_active():
        ready = graph.get_ready()
        jobs = [asyncio.create_task(perform(tasks[key])) for key in ready]
        try:
            await asyncio.gather(*jobs)
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
        graph.done(*ready)
