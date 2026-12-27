"""Exercise the app in a separate process inside the network-disabled container."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

assert os.getuid() != 0
assert "HARNESS_API_KEY" not in os.environ
assert set(os.listdir("/sys/class/net")) == {"lo"}
files = json.load(sys.stdin)
summary = sys.argv[1] == "summary"


def check_total(client, expected):
    response = client.get("/summary")
    assert response.status_code == 200
    data = response.json()
    assert type(data["total"]) is int and data == {"total": expected}


for name in ("app.py", "index.html"):
    Path(name).write_text(files[name], encoding="utf-8")

# The parent owns the test verdict. Even a successful early app exit fails the check.
server = subprocess.Popen(
    [sys.executable, "-I", "-m", "uvicorn", "app:app", "--app-dir", "/tmp"],
    stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
stage = 10
try:
    with httpx.Client(
        base_url="http://127.0.0.1:8000", timeout=2, trust_env=False
    ) as client:
        while True:
            if server.poll() is not None:
                raise SystemExit(stage)
            try:
                page = client.get("/")
                break
            except httpx.ConnectError:
                time.sleep(0.05)
        stage = 11
        assert (
            page.status_code == 200 and page.text.strip() == files["index.html"].strip()
        )
        stage = 12
        assert client.get("/items").json() == []
        assert client.post("/items", json={"title": "  "}).status_code == 422
        stage = 13
        response = client.post("/items", json={"title": "Test"})
        assert response.status_code == 201
        item = response.json()
        assert item["title"] == "Test" and item["done"] is False
        path = f"/items/{item['id']}"
        if summary:
            stage = 16
            check_total(client, 1)
            stage = 17
            assert re.search(r"""(?:request|fetch)\(\s*['"]/summary['"]""", page.text)
            assert re.search(r"""<output\b[^>]*\bid=['"]total['"]""", page.text)
            assert ".total" in page.text
        stage = 14
        assert (
            client.put(path, json={"title": "Updated", "done": True}).status_code == 200
        )
        assert client.get("/items").json() == [
            {"id": item["id"], "title": "Updated", "done": True}
        ]
        stage = 15
        assert client.delete(path).status_code == 204
        assert client.get("/items").json() == []
        assert client.delete(path).status_code == 404
        if summary:
            stage = 16
            check_total(client, 0)
except (AssertionError, httpx.HTTPError, ValueError, KeyError, TypeError) as error:
    raise SystemExit(stage) from error
finally:
    if server.poll() is None:
        server.kill()
    server.wait()
