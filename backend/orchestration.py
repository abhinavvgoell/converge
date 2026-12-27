"""Partition a validated design, merge isolated assignments and restore private snapshots."""

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .adapters import RunError
from .checkpoints import digest
from .ideas import Assignment, Design, Role, StrictModel
from .source_tree import EXTRA_CALLS, Tree
from .store import Conflict, Store


class ModelChoice(StrictModel):
    provider: str = Field(min_length=1, max_length=32)
    model: str = Field(min_length=1, max_length=160)


class Approval(ModelChoice):
    approved: Literal[True]
    mode: Literal["single", "parallel"] = "single"
    roles: dict[Role, ModelChoice] = Field(default_factory=dict)

    @field_validator("approved", mode="before")
    @classmethod
    def explicit_approval(cls, value):
        if value is not True:
            raise ValueError("Explicit approval is required")
        return value

    def choice(self, role: Role) -> ModelChoice:
        return self.roles.get(
            role, ModelChoice(provider=self.provider, model=self.model)
        )


class Contribution(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    task: str
    base: str
    files: dict[str, str]


def fingerprint(value) -> str:
    return digest(json.dumps(value, sort_keys=True))


def waves(plan: Design, width: int) -> list[list[Assignment]]:
    done = set()
    result = []
    while len(done) < len(plan.tasks):
        ready = [
            t for t in plan.tasks if t.id not in done and set(t.depends_on) <= done
        ]
        if not ready:
            raise RunError("Unsatisfied dependencies")
        batch = ready[:width]
        result.append(batch)
        done.update(t.id for t in batch)
    return result


class Schedule:
    def __init__(self, idea: dict, approval: Approval, origins: dict[str, str]):
        self.plan = Design.model_validate(idea["plan"])
        if approval.roles.keys() - {t.role for t in self.plan.tasks}:
            raise RunError("Choose models only for roles in this plan")
        self.paths = list(Tree(self.plan).owners)
        self.batches = waves(self.plan, 2 if approval.mode == "parallel" else 1)
        self.workers = [
            {
                "id": task.id,
                "role": task.role,
                "files": task.files,
                "wave": number,
                **approval.choice(task.role).model_dump(),
            }
            for number, batch in enumerate(self.batches, 1)
            for task in batch
        ]
        self.contract = fingerprint(
            [
                "draft-v2",
                idea["id"],
                idea["brief"],
                self.plan.model_dump(),
                self.workers,
                approval.model_dump(),
                origins,
            ]
        )
        self.files: dict[str, str] = {}

    def initial(self, approval: Approval):
        return {
            **approval.model_dump(exclude={"approved"}),
            "status": "generating",
            "contract": self.contract,
            "workers": self.workers,
            "calls": 0,
            "limit": len(self.paths) + EXTRA_CALLS,
            "files": self.paths,
            "current": None,
            "active": {},
            "completed": [],
            "tools": [],
            "resumes": 0,
        }

    def base(self, batch: list[Assignment]):
        # On recovery, hide already finished siblings just as on the original dispatch.
        siblings = {name for task in batch for name in task.files}
        files = {
            name: self.files[name]
            for name in self.paths
            if name in self.files and name not in siblings
        }
        return files, fingerprint([self.contract, files])

    def merge(self, task: Assignment, base: str, result: Contribution):
        if (
            result.task != task.id
            or result.base != base
            or set(result.files) != set(task.files)
            or result.files.keys() & self.files.keys()
        ):
            raise RunError("Conflicting worker result")
        tree = Tree(self.plan)
        tree.load(self.files)
        tree.load(result.files)
        self.files.update(result.files)

    def snapshot(self, key: str, state: dict) -> tuple[str, str]:
        contents = json.dumps(self.files)
        return contents, fingerprint([key, self.contract, state["calls"], contents])

    def save(self, store: Store, key: str, state: dict, *, resume=False):
        state["completed"] = [p for p in self.paths if p in self.files]
        state["current"] = next(iter(state["active"].values()), None)
        store.save_draft(key, state, snapshot=self.snapshot(key, state), resume=resume)

    def recover(self, store: Store, key: str, previous: dict, state: dict):
        if previous.get("contract") != self.contract:
            raise Conflict("Plan or model selection changed. Start a new draft.")
        saved = store.draft_snapshot(key)
        calls = previous["calls"]
        if type(calls) is not int or not 0 <= calls <= state["limit"]:
            raise Conflict("Invalid draft call count")
        if saved is None:
            # A restart between row creation and the first dispatch costs no calls.
            if calls or previous["completed"]:
                raise Conflict("Missing draft snapshot")
        else:
            contents, checksum = saved
            if fingerprint([key, self.contract, calls, contents]) != checksum:
                raise Conflict("Draft snapshot failed integrity check")
            try:
                files = json.loads(contents)
                if not isinstance(files, dict) or set(files) != set(
                    previous["completed"]
                ):
                    raise ValueError()
                for batch in self.batches:
                    _, base = self.base(batch)
                    for task in batch:
                        if not files.keys().isdisjoint(task.files):
                            self.merge(
                                task,
                                base,
                                Contribution(
                                    task=task.id,
                                    base=base,
                                    files={p: files[p] for p in task.files},
                                ),
                            )
                    if any(p not in self.files for t in batch for p in t.files):
                        break
                if files != self.files:
                    raise ValueError()
            except (
                RunError,
                ValidationError,
                KeyError,
                ValueError,
                TypeError,
                RecursionError,
            ):
                raise Conflict("Invalid draft snapshot") from None
        if calls + len(self.paths) - len(self.files) > state["limit"]:
            raise Conflict("Insufficient calls left. Start a new draft.")
        state.update(
            calls=calls, tools=previous["tools"], resumes=previous["resumes"] + 1
        )
        self.save(store, key, state, resume=True)
