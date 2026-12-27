import asyncio
import base64
import time

import pytest

from backend import preview
from backend.main import app
from backend.sandbox import container_command
from backend.tests.test_acceptance import BROWSER, GOOD
from backend.tests.test_releases import TARGET, seed

HTML = """<!doctype html><style>input{width:250px;height:46px}</style>
<input aria-label="Example" oninput="document.querySelector('output').textContent=this.value">
<output></output><h1>Starting</h1>
<script>
Promise.all([fetch('/health').then(r=>r.status),
 fetch('http://host.docker.internal:8000/health').then(()=>true,()=>false)])
.then(([local,external])=>{
 if(local===404 && !external) document.querySelector('h1').textContent='Isolated';
});
</script>"""


def test_invalid_frames():
    async def check():
        for size in [0, preview.MAX_FRAME + 1, 33]:
            stream = asyncio.StreamReader()
            stream.feed_data(size.to_bytes(4, "big") + b"x" * 33)
            with pytest.raises(ValueError):
                await preview.read_frame(stream)

    asyncio.run(check())


def test_isolated_command_and_requests(client):
    command = container_command(
        "unit",
        preview.SCRIPT,
        True,
        preview.SCRIPT.with_name("preview.py"),
        ("preview",),
    )
    assert {
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--user=65534:65534",
        "--pull=never",
    } <= set(command)
    assert not any(
        x.startswith(("--publish", "--mount", "--volume", "--env")) for x in command
    )
    path, attempt = seed(app.state.store)
    url = path + "/preview"
    config = {"attempt": attempt, "approved": True}
    assert (
        client.post(
            url, json=config, headers={"Origin": "https://elsewhere.example"}
        ).status_code
        == 403
    )
    assert client.post(url, json={**config, "approved": False}).status_code == 422
    assert client.post(url, json={**config, "attempt": "a" * 32}).status_code == 409
    for event in [
        {"action": "eval"},
        {"action": "click", "x": 1024, "y": 0},
        {"action": "key", "key": "F12"},
        {"action": "type", "text": "x" * 201},
        {"action": "frame", "url": "/health"},
    ]:
        assert (
            client.post(
                url + "/input", json={"token": attempt, "event": event}
            ).status_code
            == 422
        )
    assert not app.state.tasks


def open_preview(client, page):
    path, attempt = seed(app.state.store, files={**GOOD, TARGET: page})
    url = path + "/preview"
    options = {"approved": True, "attempt": attempt}
    r = client.post(url, json=options)
    assert r.status_code == 200, r.text[:180]
    data = r.json()
    assert set(data) == {"token", "image"}
    assert base64.b64decode(data["image"]).startswith(b"\x89PNG")
    assert client.post(url, json=options).status_code == 409

    def send(action, **fields):
        return client.post(
            url + "/input",
            json={"token": data["token"], "event": {"action": action, **fields}},
        )

    assert (
        client.post(
            url + "/input", json={"token": attempt, "event": {"action": "stop"}}
        ).status_code
        == 409
    )
    return data["image"], send


@BROWSER
def test_real_interaction_and_control_plane(client):
    first, send = open_preview(client, HTML)
    send("click", x=30, y=28).raise_for_status()
    typed = send("type", text="Preview example").raise_for_status().json()["image"]
    assert typed != first
    assert send("reload").raise_for_status().json()["image"] == first
    assert send("stop").json() == {"closed": True}
    assert send("frame").status_code == 409
    clean, stop = open_preview(
        client, HTML.split("<script>")[0].replace("Starting", "Isolated")
    )
    assert first == clean
    stop("stop").raise_for_status()
    assert not app.state.tasks


@BROWSER
def test_idle_cleanup(client, monkeypatch):
    monkeypatch.setattr(preview, "IDLE", 0.3)
    _, send = open_preview(client, HTML)
    for _ in range(100):
        if not app.state.tasks:
            break
        time.sleep(0.1)
    assert not app.state.tasks
    assert send("frame").status_code == 409
