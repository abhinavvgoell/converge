import asyncio

import pytest
from pydantic import ValidationError

from backend.planning import Plan, plan_for, schedule
from backend.provider import Specification

PLAN = plan_for(Specification(title="Tasks", goal="Count tasks"))


@pytest.mark.parametrize("deps", [["frontend"], ["missing"], ["backend"], []])
def test_invalid_graph(deps):
    data = PLAN.model_dump()
    data["tasks"][1]["depends_on"] = deps
    with pytest.raises(ValidationError):
        Plan.model_validate(data)


@pytest.mark.parametrize("fail", [True, False])
def test_barrier(fail):
    started = []
    both = asyncio.Event()

    async def worker(task):
        started.append(task.id)
        if task.id == "frontend":
            both.set()
        if task.id == "backend":
            await asyncio.wait_for(both.wait(), 1)
            if fail:
                raise ValueError("stop")

    if fail:
        with pytest.raises(ValueError, match="stop"):
            asyncio.run(schedule(PLAN, worker))
    else:
        asyncio.run(schedule(PLAN, worker))
    assert started == ["contract", "backend", "frontend"] + (
        [] if fail else ["integration"]
    )
