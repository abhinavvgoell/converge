"""Operator-declared capabilities, independent of credentials and request data."""

import os
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .adapters import ADAPTERS, Live, RunError

Tag = Literal["backend", "frontend", "general", "repair"]


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool = True
    tools: bool = True
    context_tokens: int = Field(default=4096, ge=1, le=10_000_000)
    strengths: dict[Tag, Annotated[int, Field(ge=0, le=100)]] = Field(
        default_factory=dict
    )
    latency_ms: int | None = Field(default=None, ge=0, le=600000)
    # Microdollars per thousand tokens. Both rates are required for priced routing.
    input_rate: int | None = Field(default=None, ge=0, le=10_000_000)
    output_rate: int | None = Field(default=None, ge=0, le=10_000_000)


def configured(name: str) -> tuple[Live, Profile]:
    adapter = ADAPTERS[name]()
    try:
        profile = Profile.model_validate_json(
            os.getenv(adapter.prefix + "PROFILE", "{}")
        )
    except ValidationError as exc:
        raise RunError(f"Invalid {adapter.prefix}PROFILE") from exc
    if not profile.enabled or not profile.tools:
        raise RunError("Provider disabled or lacks structured editing support")
    return adapter, profile


def catalog():
    result = []
    for name in ADAPTERS:
        try:
            adapter, profile = configured(name)
        except RunError as exc:
            result.append({"provider": name, "configured": False, "reason": str(exc)})
        else:
            result.append(
                {
                    "provider": name,
                    "configured": True,
                    "model": adapter.model,
                    "profile": profile.model_dump(),
                }
            )
    return result
