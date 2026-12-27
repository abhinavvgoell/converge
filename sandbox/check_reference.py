"""Independent acceptance suite executed only inside the disposable browser image."""

import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
from playwright.sync_api import Error as BrowserError
from playwright.sync_api import expect, sync_playwright

ORIGIN = "http://127.0.0.1:8000"
KIND = sys.argv[1]
CASES = {
    "todo": (
        {"title": "Review notes", "done": False},
        {"title": "Draft report", "done": False},
        {"title": "Draft report", "done": True},
        {"title": "  "},
        "NOTES",
        (1, 2, 1, 0),
    ),
    "expense": (
        {"title": "Notebook", "category": "Supplies", "amount_cents": 1025},
        {"title": "Bus", "category": "Travel", "amount_cents": 230},
        {"title": "Bus", "category": "Travel", "amount_cents": 375},
        {"title": "Bus", "category": "Travel", "amount_cents": -1},
        "SUPP",
        (1025, 1255, 1400, 375),
    ),
    "inventory": (
        {"name": "Bolts", "quantity": 5, "threshold": 5},
        {"name": "Washers", "quantity": 9, "threshold": 2},
        {"name": "Washers", "quantity": 1, "threshold": 2},
        {"name": "Bolts", "quantity": -1, "threshold": 5},
        "BOLT",
        (1, 1, 2, 1),
    ),
}
first, second, updated, invalid, query, totals = CASES[KIND]


@contextmanager
def running_app():
    with subprocess.Popen(
        [sys.executable, "-I", "-m", "uvicorn", "app:app", "--app-dir", "/tmp"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            with httpx.Client(base_url=ORIGIN, timeout=3, trust_env=False) as client:
                while server.poll() is None:
                    try:
                        response = client.get("/")
                        break
                    except httpx.ConnectError:
                        time.sleep(0.05)
                else:
                    raise SystemExit(10)
                if (
                    response.status_code != 200
                    or response.text.strip() != files["index.html"].strip()
                ):
                    raise SystemExit(11)
                yield client
        finally:
            if server.poll() is None:
                server.kill()


def check_summary(client, expected):
    response = client.get("/summary")
    try:
        data = response.json()
        assert response.status_code == 200 and type(data["total"]) is int
        assert data == {"total": expected}
    except (ValueError, AssertionError, TypeError, KeyError) as error:
        raise SystemExit(19) from error


def check_api():
    with running_app() as client:
        assert client.get("/items").json() == []
        assert client.post("/items", json=invalid).status_code == 422
        check_summary(client, 0)
        response = client.post("/items", json=first)
        assert response.status_code == 201
        saved = response.json()
        assert saved == {"id": saved["id"], **first}
        check_summary(client, totals[0])
    with running_app() as client:
        assert client.get("/items").json() == [saved]
        key = client.post("/items", json=second).json()["id"]
        check_summary(client, totals[1])
        assert client.put(f"/items/{key}", json=updated).status_code == 200
        assert client.get("/items").json() == [saved, {"id": key, **updated}]
        check_summary(client, totals[2])
        assert client.delete(f"/items/{saved['id']}").status_code == 204
        check_summary(client, totals[3])
        assert client.delete(f"/items/{key}").status_code == 204
        assert client.delete(f"/items/{key}").status_code == 404
        check_summary(client, 0)
        check_page()


def display(total):
    return f"{total / 100:.2f}" if KIND == "expense" else str(total)


def fill(page, record):
    for name, value in record.items():
        control = page.locator(f'input[name="{name}"]')
        if isinstance(value, bool):
            control.set_checked(value)
        else:
            control.fill(display(value) if name == "amount_cents" else str(value))
    page.locator('button[type="submit"]').click()


def check_page():
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(
                executable_path="/usr/bin/chromium-headless-shell",
                args=["--disable-dev-shm-usage"],
            )
        except BrowserError as error:
            raise SystemExit(21) from error
        try:
            page = browser.new_page(viewport={"width": 1000, "height": 700})
            page.set_default_timeout(3500)
            page.goto(ORIGIN)
            rows = page.locator("li")
            total = page.locator("#total")
            expect(total).to_have_text(display(0))
            for index, record in enumerate((first, second)):
                fill(page, record)
                expect(rows).to_have_count(index + 1)
                expect(total).to_have_text(display(totals[index]))
            if KIND == "inventory":
                expect(rows.first).to_contain_text("Low stock")
                expect(rows.last).not_to_contain_text("Low stock")
            page.reload()
            expect(rows).to_have_count(2)
            if len(sys.argv) > 2 and sys.argv[2] == "capture":
                image = page.screenshot()
                assert len(image) < 500000
                sys.stdout.buffer.write(image)
            search = page.get_by_role("searchbox")
            search.fill(query)
            expect(rows).to_have_count(1)
            expect(rows.first).to_contain_text(next(iter(first.values())))
            search.fill("")
            rows.last.get_by_text("Edit").click()
            fill(page, updated)
            expect(total).to_have_text(display(totals[2]))
            rows.first.get_by_text("Delete").click()
            expect(rows).to_have_count(1)
            expect(total).to_have_text(display(totals[3]))
            expect(page.get_by_role("alert")).to_be_empty()
        except (BrowserError, AssertionError) as error:
            raise SystemExit(20) from error
        finally:
            browser.close()


assert os.getuid() != 0 and set(os.listdir("/sys/class/net")) == {"lo"}
files = json.load(sys.stdin)
for name in ("app.py", "index.html"):
    Path(name).write_text(files[name], encoding="utf-8")
try:
    check_api()
except (AssertionError, httpx.HTTPError, ValueError, KeyError, TypeError) as error:
    raise SystemExit(18) from error
