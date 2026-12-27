"""Live browser in the offline application container. Return length-prefixed PNG only."""

import json
import sys

HOME = "http://127.0.0.1:8000/"


def preview():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path="/usr/bin/chromium-headless-shell",
            args=["--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            viewport={"width": 1024, "height": 640},
            service_workers="block",
            accept_downloads=False,
        )
        context.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith(HOME)
                else route.abort()
            ),
        )
        page = context.new_page()
        page.set_default_timeout(4500)
        page.on("popup", lambda popup: popup.close())
        try:
            response = page.goto(HOME, wait_until="domcontentloaded")
            if not response or response.status != 200:
                return 33
            while True:
                page.wait_for_timeout(180)
                if not page.url.startswith(HOME):
                    return 93
                frame = page.screenshot(type="png", animations="disabled")
                if len(frame) > 2_800_000:
                    return 93
                sys.stdout.buffer.write(len(frame).to_bytes(4, "big") + frame)
                sys.stdout.buffer.flush()
                line = sys.stdin.buffer.readline(4096)
                if not line:
                    return 0
                command = json.loads(line)
                action = command["action"]
                if action == "click":
                    page.mouse.click(command["x"], command["y"])
                elif action == "type":
                    page.keyboard.insert_text(command["text"])
                elif action == "key":
                    page.keyboard.press(command["key"])
                elif action == "scroll":
                    page.mouse.wheel(0, command["dy"])
                elif action == "reload":
                    page.reload(wait_until="domcontentloaded")
                elif action != "frame":
                    return 93
        finally:
            browser.close()
