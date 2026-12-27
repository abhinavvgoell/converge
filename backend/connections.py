"""Short-lived operator credentials. Only opaque handles leave the server."""

import asyncio
import secrets
import time
from dataclasses import dataclass, field
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from .adapters import Live, Messages, Ollama, RunError
from .profiles import Profile, configured
from .provider import parse_reply

router = APIRouter()
ENDPOINTS = {
    "openai": (Live, Live.default_url),
    "anthropic": (Messages, Messages.default_url),
    "deepseek": (Live, "https://api.deepseek.com"),
    "gemini": (Live, "https://generativelanguage.googleapis.com/v1beta/openai"),
    "ollama": (Ollama, "http://127.0.0.1:11434"),
}
TTL = 3600


class Connection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: Literal["openai", "anthropic", "deepseek", "gemini", "ollama"]
    model: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,119}$")
    api_key: SecretStr = SecretStr("")
    auto: bool = False

    @model_validator(mode="after")
    def valid_key(self):
        key = self.api_key.get_secret_value()
        if self.provider == "ollama":
            if key or "cloud" in self.model.lower():
                raise ValueError("Choose a local model without credentials")
        elif not (
            8 <= len(key) <= 1024
            and key.isascii()
            and key.isprintable()
            and " " not in key
            and key not in self.model
        ):
            raise ValueError("Check the provider key")
        return self


@dataclass
class Selection:
    adapter: Live
    auto: bool

    def profile(self):
        rates = {"input_rate": 0, "output_rate": 0} if self.adapter.local else {}
        return Profile(context_tokens=8192, **rates)

    def summary(self):
        return {
            "provider": self.adapter.name,
            "model": self.adapter.model,
            "auto": self.auto,
            "configured": True,
            "session": True,
        }


@dataclass
class Session:
    models: dict[str, Selection] = field(default_factory=dict)
    expires: float = 0


class Sessions:
    def __init__(self):
        self.items: dict[str, Session] = {}

    def expire(self):
        now = time.monotonic()
        for handle in list(self.items):
            if self.items[handle].expires <= now:
                del self.items[handle]

    async def cleanup(self):
        while True:
            await asyncio.sleep(60)
            self.expire()

    def get(self, handle):
        self.expire()
        session = self.items.get(handle)
        if session:
            session.expires = time.monotonic() + TTL
            return session.models
        return {}

    def save(self, handle, selection: Selection):
        self.expire()
        if handle not in self.items:
            if len(self.items) >= 32:
                raise HTTPException(429, "Too many active model sessions")
            handle = secrets.token_urlsafe(32)
            self.items[handle] = Session(expires=time.monotonic() + TTL)
        self.get(handle)[selection.adapter.name] = selection
        return handle


def handle(request: Request):
    return request.headers.get("x-converge-session", "")


def choices(request: Request) -> dict[str, Selection]:
    return request.app.state.sessions.get(handle(request))


def resolve(request: Request, name: str):
    if name in ENDPOINTS:
        selection = choices(request).get(name)
        if not selection:
            raise RunError("Session expired or disconnected. Reconnect in Models.")
        return selection.adapter
    if name in ("live", "messages"):
        return configured(name)[0]
    raise RunError("Choose a configured model")


@router.post("/connections")
async def connect(config: Connection, request: Request, response: Response):
    cls, base = ENDPOINTS[config.provider]
    adapter = cls(
        connection=(
            config.provider,
            config.model,
            config.api_key.get_secret_value(),
            base,
        )
    )
    try:
        async with asyncio.timeout(240 if adapter.local else 90):
            reply, _ = await adapter.request(
                "Return only a JSON object.",
                'Return exactly {"ok":true}',
                [],
                limit=512,
            )
        if parse_reply(reply).get("ok") is not True:
            raise ValueError()
    except RunError as exc:
        if adapter.local and str(exc) == "Model HTTP 404":
            raise HTTPException(
                502, "Model missing. Install that exact ID in Ollama first."
            ) from None
        raise HTTPException(502, str(exc)) from None
    except (httpx.HTTPError, TimeoutError):
        raise HTTPException(
            502, "Cannot reach model. Check the service and try again."
        ) from None
    except (ValueError, TypeError, RecursionError):
        raise HTTPException(502, "Model did not pass the JSON response check") from None
    item = Selection(adapter, config.auto)
    token = request.app.state.sessions.save(handle(request), item)
    response.headers["Cache-Control"] = "no-store"
    return {"session": token, "connection": item.summary()}


@router.post("/connections/{provider}/remove")
async def remove(provider: str, request: Request):
    current = choices(request)
    if not current.pop(provider, None):
        raise HTTPException(404, "Connection not found")
    if not current:
        request.app.state.sessions.items.pop(handle(request), None)
    return {"removed": True}
