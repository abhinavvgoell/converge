"""Select an eligible adapter per call using operator-declared profiles."""

import hashlib
import json

from .adapters import ADAPTERS, PROMPT, Live, RunError
from .profiles import Profile, Tag, configured

OUTPUT_LIMIT = 2048


class NoRoute(RunError):
    """No new dispatch was made. Configuration can be updated before resume."""


def reservation(
    profile: Profile, inputs: int, output_limit: int = OUTPUT_LIMIT
) -> int | None:
    if profile.input_rate is None or profile.output_rate is None:
        return None
    return (
        inputs * profile.input_rate + output_limit * profile.output_rate + 999
    ) // 1000


class Router:
    prompt = PROMPT

    def __init__(self, extra=None, *, include_configured: bool = True):
        self.pool = dict(extra or {})
        for name in ADAPTERS if include_configured else ():
            try:
                self.pool[name] = configured(name)
            except RunError:
                continue
        if not self.pool:
            raise RunError("No configured editing providers")
        settings = [
            (name, adapter.model, profile.model_dump())
            for name, (adapter, profile) in self.pool.items()
        ]
        self.model = (
            "auto-"
            + hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[
                :16
            ]
        )

    def select(
        self,
        tag: Tag,
        prompt: str,
        message: str,
        history: list[dict],
        remaining: int | None,
        *,
        output_limit: int = OUTPUT_LIMIT,
        enforce_context: bool = True,
    ) -> tuple[Live, dict]:
        # Conservative estimate for byte-level tokenizers including chat framing.
        texts = [prompt, message, *(turn["content"] for turn in history)]
        inputs = 64 + sum(len(text.encode()) + 16 for text in texts)
        candidates = []
        reasons = []
        for name, (adapter, profile) in self.pool.items():
            cost = reservation(profile, inputs, output_limit)
            if enforce_context and inputs + output_limit > profile.context_tokens:
                reasons.append(f"{name} context too small")
                continue
            if remaining is not None and (cost is None or cost > remaining):
                reasons.append(
                    f"{name} missing rates"
                    if cost is None
                    else f"{name} exceeds budget"
                )
                continue
            fit = profile.strengths.get(tag, 0)
            rank = (
                -fit,
                cost is None,
                cost,
                profile.latency_ms is None,
                profile.latency_ms,
                name,
            )
            candidates.append(
                (
                    rank,
                    adapter,
                    {
                        "provider": name,
                        "model": adapter.model,
                        "tag": tag,
                        "strength": fit,
                        "reserved_microusd": cost,
                        "input_allowance": inputs,
                        "profile": profile.model_dump(),
                    },
                )
            )
        if not candidates:
            raise NoRoute("No eligible model. " + ", ".join(reasons))
        _, adapter, details = min(candidates, key=lambda candidate: candidate[0])
        return adapter, details
