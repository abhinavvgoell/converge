"""Build bounded source context from the current worker snapshot only."""

import re
import sqlite3
from contextlib import closing
from typing import Literal

from pydantic import BaseModel

from .sandbox import FILES

ContextMode = Literal["standard", "full", "retrieval"]
SYMBOL = re.compile(
    r"^[ \t]*(?:async\s+)?(?:def|class|function|const|let)\s+(\w+)", re.MULTILINE
)
STOP = frozenset(
    [
        "the",
        "is",
        "in",
        "if",
        "to",
        "it",
        "on",
        "for",
        "and",
        "or",
        "each",
        "of",
        "from",
        "by",
        "with",
        "as",
        "true",
        "return",
        "not",
    ]
)
CHUNK_LINES = 6
FULL_LIMIT = 32 * 1024


class Snippet(BaseModel):
    path: str
    start: int
    end: int
    text: str

    def render(self) -> str:
        return f"\n[{self.path} lines {self.start}-{self.end}]\n{self.text}\n"


def search(
    files: dict[str, str], query: str, *, eligible: set[str] = FILES
) -> list[Snippet]:
    # Literal terms only. Never interpret user text as FTS operators.
    terms = dict.fromkeys(
        word
        for word in re.findall(r"[a-z0-9_]{2,64}", query.lower())
        if word not in STOP
    )
    match = " OR ".join(f'"{word}"' for word in list(terms)[:32])
    if not match:
        return []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("""CREATE VIRTUAL TABLE code USING fts5(
            path, symbol, body, first_line UNINDEXED, last_line UNINDEXED,
            tokenize = "unicode61 tokenchars '_'"
        )""")
        for path in sorted(eligible.intersection(files)):
            lines = files[path].splitlines()
            for i in range(0, len(lines), CHUNK_LINES):
                chunk = lines[i : i + CHUNK_LINES]
                body = "\n".join(chunk)
                db.execute(
                    "INSERT INTO code VALUES (?,?,?,?,?)",
                    (path, " ".join(SYMBOL.findall(body)), body, i + 1, i + len(chunk)),
                )
        return [
            Snippet(path=path, start=start, end=end, text=text)
            for path, start, end, text in db.execute(
                """SELECT path, first_line, last_line, body FROM code
                   WHERE code MATCH ? ORDER BY bm25(code, 0.2, 3, 1), rowid LIMIT 32""",
                (match,),
            )
        ]


def source_context(
    files: dict[str, str],
    query: str,
    mode: ContextMode,
    budget: int,
    record,
    *,
    eligible: set[str] = FILES,
) -> str:
    if mode == "standard":
        return ""
    if mode == "full":
        snippets = [
            Snippet(
                path=path, start=1, end=len(files[path].splitlines()), text=files[path]
            )
            for path in sorted(eligible.intersection(files))
            if files[path]
        ]
        budget = FULL_LIMIT
    else:
        snippets = search(files, query, eligible=eligible)
    text = ""
    selected = []
    for snippet in snippets:
        candidate = text + snippet.render()
        # Conservative cap for byte-level tokenizers, including path/line headers.
        if len(candidate.encode()) > budget:
            if mode == "full":
                raise ValueError("Full context exceeds source limit")
            continue
        text = candidate
        selected.append(snippet.model_dump(exclude={"text"}))
    record(
        {
            "type": "context",
            "mode": mode,
            "ranges": selected,
            "source_bytes": len(text.encode()),
            "estimated_source_tokens": (len(text) + 3) // 4,
            "byte_limit": budget,
        }
    )
    return text
