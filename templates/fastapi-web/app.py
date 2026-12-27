import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI()


class Item(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=120)
    done: bool = False


def connect():
    db = sqlite3.connect("tasks.sqlite")
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, done INTEGER NOT NULL
    )""")
    return db


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/items")
def items():
    with closing(connect()) as db:
        return [
            {"id": row["id"], "title": row["title"], "done": bool(row["done"])}
            for row in db.execute("SELECT * FROM items ORDER BY id")
        ]


@app.post("/items", status_code=201)
def add(item: Item):
    with closing(connect()) as db, db:
        result = db.execute(
            "INSERT INTO items(title,done) VALUES (?,?)", (item.title, item.done)
        )
        return {"id": result.lastrowid, **item.model_dump()}


@app.put("/items/{item_id}")
def update(item_id: int, item: Item):
    with closing(connect()) as db, db:
        result = db.execute(
            "UPDATE items SET title=?, done=? WHERE id=?",
            (item.title, item.done, item_id),
        )
        if not result.rowcount:
            raise HTTPException(404, "Task missing")
        return {"id": item_id, **item.model_dump()}


@app.delete("/items/{item_id}", status_code=204)
def delete(item_id: int):
    with closing(connect()) as db, db:
        if not db.execute("DELETE FROM items WHERE id=?", (item_id,)).rowcount:
            raise HTTPException(404, "Task missing")
    return Response(status_code=204)
