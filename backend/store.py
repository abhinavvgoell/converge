"""Persist run state and its ordered activity in one transaction."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

ACTIVE = ("queued", "running", "verifying")
TRANSITIONS = {
    "interrupted": {"queued"},
    "queued": {"running", "cancelled", "interrupted", "failed"},
    "running": {"verifying", "cancelled", "interrupted", "failed"},
    "verifying": {"succeeded", "cancelled", "interrupted", "failed"},
}


class Conflict(ValueError):
    """A worker lost its claim or a lifecycle action is invalid."""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS ideas (
                    id TEXT PRIMARY KEY, snapshot TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS drafts (
                    id TEXT PRIMARY KEY, idea_id TEXT NOT NULL REFERENCES ideas(id),
                    state TEXT NOT NULL, source TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS verifications (
                    id TEXT PRIMARY KEY, draft_id TEXT NOT NULL REFERENCES drafts(id),
                    report TEXT NOT NULL, archive BLOB,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS release_heads (
                    draft_id TEXT PRIMARY KEY REFERENCES drafts(id),
                    attempt TEXT NOT NULL REFERENCES verifications(id)
                );
                CREATE TABLE IF NOT EXISTS release_cases (
                    attempt TEXT PRIMARY KEY REFERENCES verifications(id),
                    scenario TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS draft_startup (
                    draft_id TEXT PRIMARY KEY REFERENCES drafts(id),
                    report TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS draft_snapshots (
                    draft_id TEXT PRIMARY KEY REFERENCES drafts(id),
                    contents TEXT NOT NULL, digest TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY, spec TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    run_id TEXT PRIMARY KEY, project_id TEXT, config TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bundles (
                    run_id TEXT PRIMARY KEY, contents BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS checkpoints (
                    run_id TEXT NOT NULL REFERENCES runs(id), task TEXT NOT NULL,
                    fingerprint TEXT NOT NULL, digest TEXT NOT NULL, contents TEXT NOT NULL,
                    PRIMARY KEY(run_id, task)
                );
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, spec TEXT NOT NULL, status TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    run_id TEXT NOT NULL REFERENCES runs(id),
                    sequence INTEGER NOT NULL, status TEXT NOT NULL,
                    data TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (run_id, sequence)
                );
            """)

    def ideas(self) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT id,created_at,json_extract(snapshot,'$.plan.title'),
                json_extract(snapshot,'$.parent'),json_extract(snapshot,'$.model')
                FROM ideas ORDER BY rowid DESC""")
            return [
                {
                    "id": key,
                    "created_at": created,
                    "title": title,
                    "parent": parent,
                    "model": model,
                }
                for key, created, title, parent, model in rows
            ]

    def idea(self, idea_id: str) -> dict:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT created_at,snapshot FROM ideas WHERE id=?", (idea_id,)
            ).fetchone()
        if not row:
            raise KeyError(idea_id)
        return {"id": idea_id, "created_at": row[0], **json.loads(row[1])}

    def add_idea(self, snapshot: dict) -> dict:
        key = uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO ideas (id,snapshot) VALUES (?,?)",
                (key, json.dumps(snapshot)),
            )
        return self.idea(key)

    def create_draft(self, idea_id: str, state: dict) -> str:
        key = uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO drafts (id,idea_id,state) VALUES (?,?,?)",
                (key, idea_id, json.dumps(state)),
            )
        return key

    def create_verification(self, draft_id: str, report: dict) -> str:
        key = uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO verifications(id,draft_id,report) VALUES(?,?,?)",
                (key, draft_id, json.dumps(report)),
            )
        return key

    def verifications(self, draft_id: str) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            return [
                {"id": key, "created_at": created, **json.loads(report)}
                for key, created, report in db.execute(
                    "SELECT id,created_at,report FROM verifications WHERE draft_id=? ORDER BY rowid DESC",
                    (draft_id,),
                )
            ]

    def save_verification(
        self,
        key: str,
        report: dict,
        archive: bytes | None = None,
        *,
        scenario: dict | None = None,
    ):
        if (report["status"] == "verified") != (archive is not None):
            raise Conflict("A verified report and archive must be committed together")
        with closing(sqlite3.connect(self.path)) as db, db:
            result = db.execute(
                """UPDATE verifications SET report=?,archive=?
                WHERE id=? AND json_extract(report,'$.status')='running'""",
                (json.dumps(report), archive, key),
            )
            if not result.rowcount:
                raise Conflict("Verification is no longer active")

            if archive is not None:
                db.execute(
                    """INSERT OR REPLACE INTO release_heads(draft_id, attempt)
                    SELECT draft_id,id FROM verifications WHERE id=?""",
                    (key,),
                )
                if scenario is not None:
                    db.execute(
                        "INSERT INTO release_cases VALUES(?,?)",
                        (key, json.dumps(scenario)),
                    )

    def current_release(self, draft_id: str):
        with closing(sqlite3.connect(self.path)) as db:
            # Pre-M14 drafts have no explicit selection.
            row = db.execute(
                """SELECT v.id FROM verifications v
                LEFT JOIN release_heads h ON h.draft_id=v.draft_id
                WHERE v.draft_id=? AND json_extract(v.report,'$.status')='verified'
                ORDER BY (v.id=h.attempt) DESC, v.rowid DESC LIMIT 1""",
                (draft_id,),
            ).fetchone()
            return row[0] if row else None

    def release_case(self, attempt: str):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT scenario FROM release_cases WHERE attempt=?", (attempt,)
            ).fetchone()
            return json.loads(row[0]) if row else None

    def select_release(self, draft_id: str, attempt: str):
        with closing(sqlite3.connect(self.path)) as db, db:
            changed = db.execute(
                """INSERT OR REPLACE INTO release_heads(draft_id,attempt)
                SELECT draft_id,id FROM verifications WHERE draft_id=? AND id=?
                AND json_extract(report,'$.status')='verified' AND archive IS NOT NULL""",
                (draft_id, attempt),
            )
            if not changed.rowcount:
                raise Conflict("Choose a verified release on this draft")

    def interrupt_verifications(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE verifications
                SET report=json_set(report,'$.status','interrupted','$.stage','Interrupted')
                WHERE json_extract(report,'$.status')='running'""")

    def verification_archive(self, draft_id: str, key: str):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                """SELECT archive, json_extract(report,'$.sha256')
                FROM verifications WHERE draft_id=? AND id=? AND json_extract(report,'$.status')='verified'""",
                (draft_id, key),
            ).fetchone()
        return row

    def save_startup(self, key: str, report: dict):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO draft_startup VALUES (?,?)",
                (key, json.dumps(report)),
            )

    def startup(self, key: str) -> dict | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT report FROM draft_startup WHERE draft_id=?", (key,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def draft_snapshot(self, key: str):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(
                "SELECT contents,digest FROM draft_snapshots WHERE draft_id=?", (key,)
            ).fetchone()

    def save_draft(
        self,
        key: str,
        state: dict,
        source: dict[str, str] | None = None,
        *,
        snapshot: tuple[str, str] | None = None,
        resume: bool = False,
    ):
        if resume and (state["status"] != "generating" or snapshot is None):
            raise Conflict("Invalid resume state")
        if (state["status"] == "generated") != (source is not None):
            raise Conflict("Only generated drafts can have source")
        with closing(sqlite3.connect(self.path)) as db, db:
            result = db.execute(
                """UPDATE drafts SET state=?,source=? WHERE id=?
                AND json_extract(state,'$.status')=?""",
                (
                    json.dumps(state),
                    json.dumps(source) if source is not None else None,
                    key,
                    "interrupted" if resume else "generating",
                ),
            )
            if not result.rowcount:
                raise Conflict("Draft is no longer active")
            if state["status"] in {"generated", "failed", "cancelled"}:
                db.execute("DELETE FROM draft_snapshots WHERE draft_id=?", (key,))
            elif snapshot:
                db.execute(
                    "INSERT OR REPLACE INTO draft_snapshots VALUES (?,?,?)",
                    (key, *snapshot),
                )

    def interrupt_drafts(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE drafts SET state=json_set(state,'$.status','interrupted','$.current',NULL,'$.active',json('{}'))
                WHERE json_extract(state,'$.status')='generating'""")

    def drafts(self, idea_id: str) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT id,created_at,state FROM drafts WHERE idea_id=? ORDER BY rowid DESC",
                (idea_id,),
            )
            return [
                {"id": key, "created_at": created, **json.loads(state)}
                for key, created, state in rows
            ]

    def draft(self, key: str) -> dict:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT idea_id,created_at,state,source FROM drafts WHERE id=?", (key,)
            ).fetchone()
        if not row:
            raise KeyError(key)
        return {
            "id": key,
            "idea_id": row[0],
            "created_at": row[1],
            **json.loads(row[2]),
            "source": json.loads(row[3]) if row[3] else None,
        }

    def projects(self) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT id,spec FROM projects ORDER BY rowid DESC")
            return [{"id": key, "spec": json.loads(spec)} for key, spec in rows]

    def runs(self) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""
                SELECT r.id,r.spec,r.status,s.project_id,e.created_at
                FROM runs r JOIN settings s ON r.id=s.run_id
                JOIN events e ON r.id=e.run_id AND e.sequence=1
                WHERE s.project_id IS NOT NULL ORDER BY r.rowid DESC
            """)
            return [
                {
                    "id": key,
                    "spec": json.loads(spec),
                    "status": status,
                    "project_id": project,
                    "created_at": created,
                }
                for key, spec, status, project, created in rows
            ]

    def project(self, project_id: str) -> dict:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT spec FROM projects WHERE id=?", (project_id,)
            ).fetchone()
        if not row:
            raise KeyError(project_id)
        return {"id": project_id, "spec": json.loads(row[0])}

    def add_project(self, spec: dict) -> dict:
        project_id = uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO projects VALUES (?,?)", (project_id, json.dumps(spec))
            )
        return self.project(project_id)

    def create(self, spec: dict, project_id=None, config=None) -> str:
        run_id = uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO runs VALUES (?, ?, 'queued')", (run_id, json.dumps(spec))
            )
            db.execute(
                "INSERT INTO settings VALUES (?,?,?)",
                (run_id, project_id, json.dumps(config or {})),
            )
            self._append(db, run_id, "queued", {})
        return run_id

    def run(self, run_id: str) -> dict:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                """
                SELECT spec,status,project_id,config,
                    (SELECT data FROM events WHERE run_id=r.id ORDER BY sequence DESC LIMIT 1)
                FROM runs r LEFT JOIN settings ON settings.run_id=r.id WHERE r.id=?
            """,
                (run_id,),
            ).fetchone()
        if not row:
            raise KeyError(run_id)
        return {
            "id": run_id,
            "spec": json.loads(row[0]),
            "status": row[1],
            "project_id": row[2],
            "config": json.loads(row[3] or "{}"),
            "latest": json.loads(row[4] or "{}"),
        }

    def bundle(self, run_id: str) -> bytes:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT contents FROM bundles WHERE run_id=?", (run_id,)
            ).fetchone()
        if not row:
            raise KeyError(run_id)
        return row[0]

    def interrupt_pending(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT id FROM runs WHERE status IN (?,?,?)", ACTIVE
            ).fetchall()
            for (run_id,) in rows:
                db.execute("UPDATE runs SET status='interrupted' WHERE id=?", (run_id,))
                self._append(db, run_id, "interrupted", {"reason": "server_restart"})

    @staticmethod
    def _append(db, run_id, status, data):
        db.execute(
            """
            INSERT INTO events(run_id, sequence, status, data)
            SELECT ?, COALESCE(MAX(sequence), 0) + 1, ?, ? FROM events WHERE run_id = ?
        """,
            (run_id, status, json.dumps(data), run_id),
        )

    def transition(
        self,
        run_id: str,
        expected: str,
        status: str,
        data: dict,
        *,
        bundle: bytes | None = None,
    ):
        if status not in TRANSITIONS.get(expected, set()):
            raise Conflict("Invalid transition")
        if (status == "succeeded") != bool(bundle):
            raise Conflict("Only successful runs must include a bundle")
        self._record(run_id, expected, status, data, bundle)

    def record(self, run_id: str, data: dict, *, stage="running"):
        if stage not in {"running", "verifying"}:
            raise Conflict("Inactive run")
        self._record(run_id, stage, stage, data)

    def checkpoints(self, run_id: str):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(
                "SELECT task,fingerprint,digest,contents FROM checkpoints WHERE run_id=? ORDER BY task",
                (run_id,),
            ).fetchall()

    def save_checkpoint(self, run_id, stage, data, contents):
        if stage not in {"running", "verifying"}:
            raise Conflict("Inactive run")
        self._record(run_id, stage, stage, data, contents=contents)

    def discard_checkpoints(self, run_id, data):
        self._record(run_id, "running", "running", data, discard=True)

    def _record(
        self,
        run_id,
        expected,
        status,
        data,
        bundle=None,
        *,
        contents=None,
        discard=False,
    ):
        with closing(sqlite3.connect(self.path)) as db, db:
            change = db.execute(
                "UPDATE runs SET status=? WHERE id=? AND status=?",
                (status, run_id, expected),
            )
            if change.rowcount != 1:
                raise Conflict("Unknown run or stale status")
            if bundle:
                db.execute("INSERT INTO bundles VALUES (?,?)", (run_id, bundle))
            if discard or status in {"succeeded", "failed", "cancelled"}:
                db.execute("DELETE FROM checkpoints WHERE run_id=?", (run_id,))
            if contents is not None:
                db.execute(
                    "INSERT OR REPLACE INTO checkpoints VALUES (?,?,?,?,?)",
                    (
                        run_id,
                        data["node"],
                        data["fingerprint"],
                        data["sha256"],
                        contents,
                    ),
                )
            self._append(db, run_id, status, data)

    def events(self, run_id: str, after: int = 0):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                """
                SELECT sequence, status, data, created_at FROM events
                WHERE run_id=? AND sequence>? ORDER BY sequence
            """,
                (run_id, after),
            )
            return [
                {"sequence": n, "status": s, "data": json.loads(d), "created_at": t}
                for n, s, d, t in rows
            ]
