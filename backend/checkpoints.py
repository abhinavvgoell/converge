"""Private source snapshots for one run. Never execute stored content on the host."""

import hashlib
import json

from .planning import OWNERS, Plan
from .store import Store


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Checkpoints:
    def __init__(
        self, store: Store, run_id: str, plan: Plan, starter: dict[str, str], model: str
    ):
        self.store = store
        self.run_id = run_id
        self.revision = plan.contract.revision
        self.fingerprint = digest(
            json.dumps([plan.model_dump(), starter, model], sort_keys=True)
        )
        self.saved: dict[str, dict[str, str]] = {}
        rows = store.checkpoints(run_id)
        for node, key, sha, contents in rows:
            if key != self.fingerprint:
                self.invalidate(rows, "inputs_changed")
                break
            if digest(contents) != sha:
                self.invalidate(rows, "digest_mismatch")
                break
            files = json.loads(contents)
            expected = (
                set(OWNERS.values()) if node == "integration" else {OWNERS.get(node)}
            )
            if (
                not isinstance(files, dict)
                or set(files) != expected
                or any(
                    not isinstance(v, str) or len(v.encode()) > 128 * 1024
                    for v in files.values()
                )
            ):
                self.invalidate(rows, "invalid_sources")
                break
            self.saved[node] = files

    def invalidate(self, rows, reason: str):
        self.saved.clear()
        self.store.discard_checkpoints(
            self.run_id,
            {
                "type": "invalidated",
                "reason": reason,
                "nodes": [row[0] for row in rows],
                "revision": self.revision,
            },
        )

    def restore(self, node: str) -> dict[str, str] | None:
        files = self.saved.get(node)
        if files is not None:
            self.store.record(
                self.run_id,
                {"type": "restored", "node": node, "revision": self.revision},
            )
        return files

    def save(self, node: str, files: dict[str, str], *, stage="running"):
        contents = json.dumps(files, sort_keys=True)
        self.store.save_checkpoint(
            self.run_id,
            stage,
            {
                "type": "checkpoint",
                "node": node,
                "revision": self.revision,
                "fingerprint": self.fingerprint,
                "sha256": digest(contents),
            },
            contents,
        )
