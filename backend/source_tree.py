"""A virtual tree of regular text files. No host filesystem operations."""

import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from .adapters import RunError
from .ideas import Assignment, Design, SourcePath

MAX_FILES = 12
FILE_LIMIT = 64 * 1024
TREE_LIMIT = 256 * 1024
EXTRA_CALLS = 4


class UnwrittenFile(RunError):
    """An approved file is absent from this worker's snapshot."""


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ListFiles(Action):
    tool: Literal["list"]


class Read(Action):
    tool: Literal["read"]
    path: SourcePath
    offset: int = Field(default=0, ge=0, le=FILE_LIMIT)


class Search(Action):
    tool: Literal["search"]
    query: str = Field(min_length=1, max_length=100)


class Create(Action):
    tool: Literal["create"]
    path: SourcePath
    content: str = Field(min_length=1, max_length=FILE_LIMIT)


class Edit(Action):
    tool: Literal["edit"]
    path: SourcePath
    before: str = Field(min_length=1, max_length=8192)
    after: str = Field(max_length=FILE_LIMIT)


Tool = Annotated[ListFiles | Read | Search | Create | Edit, Field(discriminator="tool")]
TOOLS = TypeAdapter(Tool)


def decode(reply: str, target: str) -> Tool:
    text = reply.strip()
    fenced = text.startswith("```")
    if fenced:
        match = re.fullmatch(r"```[\w.+-]*[ \t]*\r?\n([\s\S]*?)\r?\n```", text)
        if not match or "```" in match[1]:
            raise RunError("Expected one complete source block")
        text = match[1]
    try:
        if not fenced or (
            not target.endswith(".json") and text.lstrip().startswith("{")
        ):
            data = json.loads(text)
            if isinstance(data, dict) and "tool" in data:
                return TOOLS.validate_python(data)
            if not target.endswith(".json"):
                raise RunError("Expected fenced source or a supported tool")
        return Create(tool="create", path=target, content=text.rstrip() + "\n")
    except (ValidationError, ValueError, RecursionError) as exc:
        raise RunError("Invalid source or tool request") from exc


def entrypoint(paths: list[str]) -> str:
    return next(
        (p for p in paths if p in {"app.py", "main.py"}),
        next(p for p in paths if p.endswith(".py")),
    )


def ordered_files(plan: Design) -> dict[str, Assignment]:
    # Design validation guarantees acyclicity. Break ties by plan order.
    tasks = {}
    while len(tasks) < len(plan.tasks):
        task = next(
            t
            for t in plan.tasks
            if t.id not in tasks and set(t.depends_on) <= tasks.keys()
        )
        tasks[task.id] = task
    files = {path: t for t in tasks.values() for path in t.files}
    if len(files) > MAX_FILES:
        raise RunError(f"Revise the plan to use at most {MAX_FILES} files")
    return files


class Tree:
    def __init__(self, plan: Design):
        self.owners = ordered_files(plan)
        self._files: dict[str, str] = {}

    def load(self, files: dict[str, str]):
        # Reuse the same path, text and aggregate bounds on merge and restore.
        for name, content in files.items():
            self.apply(Create(tool="create", path=name, content=content), name)

    def written(self, task: Assignment) -> dict[str, str]:
        return {path: self._files[path] for path in task.files}

    def snapshot(self):
        if self._files.keys() != self.owners.keys():
            raise RunError("Source tree is incomplete")
        return self._files.copy()

    def apply(self, action: Tool, target: str) -> str:
        if target not in self.owners or target in self._files:
            raise RunError("Invalid target")
        if isinstance(action, ListFiles):
            return json.dumps(list(self._files))
        if isinstance(action, Search):
            hits = []
            for name, content in self._files.items():
                for n, line in enumerate(content.splitlines(), 1):
                    if action.query in line:
                        hits.append(f"{name}:{n} {line[:160]}")
                        if len(hits) == 10:
                            return "\n".join(hits)
            return "\n".join(hits)
        path = action.path
        if path not in self.owners:
            raise RunError("Unapproved path")
        if isinstance(action, Create):
            if path != target:
                raise RunError("Create only the requested file")
            content = action.content
        else:
            if path not in self._files:
                if (
                    isinstance(action, Edit)
                    and self.owners[path].id != self.owners[target].id
                ):
                    raise RunError("Edit outside assignment")
                raise UnwrittenFile("Requested file does not exist")
            current = self._files[path]
            if isinstance(action, Read):
                return current[action.offset : action.offset + 2400]
            if self.owners[path].id != self.owners[target].id:
                raise RunError("Edit outside assignment")
            if current.count(action.before) != 1:
                raise RunError("Edit target must occur exactly once")
            content = current.replace(action.before, action.after, 1)
        if not content.strip() or "\x00" in content:
            raise RunError("Expected nonempty text")
        size = len(content.encode())
        if (
            size > FILE_LIMIT
            or size + sum(len(s.encode()) for p, s in self._files.items() if p != path)
            > TREE_LIMIT
        ):
            raise RunError("Source size limit exceeded")
        self._files[path] = content
        return "Saved " + path

    def context(self, target: str) -> dict[str, str]:
        # Prioritize interfaces over styling when the context fills.
        result = {}
        remaining = 6500
        order = {"sql": 0, "py": 1, "html": 2, "js": 3}
        for name in sorted(
            self._files, key=lambda p: order.get(p.rsplit(".", 1)[-1], 4)
        ):
            if remaining <= 0:
                break
            part = self.apply(Read(tool="read", path=name), target)
            if name.endswith(".py") and len(part) == 2400:
                part += self.apply(Read(tool="read", path=name, offset=2400), target)[
                    :1300
                ]
            part = part[:remaining]
            result[name] = part
            remaining -= len(part)
        return result
