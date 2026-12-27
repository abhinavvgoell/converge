"""Trusted interpreter for bounded plan checks. No generated functions or scripts."""

import http.client
import json
import re
from urllib.parse import urlencode


def lookup(value, selector):
    for key in selector.split("."):
        if isinstance(value, list):
            if key != "length" and not key.isdecimal():
                raise ValueError()
            value = len(value) if key == "length" else value[int(key)]
        elif isinstance(value, dict):
            value = value[key]
        else:
            raise TypeError()
    if type(value) not in (str, float, int, bool) or len(str(value)) > 256:
        raise ValueError()
    return value


def resolve_value(value, responses):
    if isinstance(value, str) and value.startswith("$"):
        number, path = value[1:].split(".", 1)
        return lookup(responses[int(number) - 1], path)
    return value


def request_step(step, responses):
    def resolve_dict(mapping):
        return {k: resolve_value(v, responses) for k, v in mapping.items()}

    parts = []
    for segment in step["path"].strip("/").split("/"):
        part = str(resolve_value(segment, responses))
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", part):
            raise ValueError()
        parts.append(part)
    path = "/" + "/".join(parts) + ("/" if step["path"].endswith("/") else "")
    if step["query"]:
        path += "?" + urlencode(resolve_dict(step["query"]))
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=3)
    try:
        body = None
        if step["body"] or step["method"] in ("POST", "PUT", "PATCH"):
            body = json.dumps(resolve_dict(step["body"]))
        conn.request(step["method"], path, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != step["status"]:
            raise ValueError()
        data = response.read(131073)
        if len(data) > 131072:
            raise ValueError()
        result = json.loads(data) if data else None
        for selector, example in step["expect"].items():
            actual = lookup(result, selector)
            expected = resolve_value(example, responses)
            if (type(actual) is bool) != (type(expected) is bool) or actual != expected:
                raise ValueError()
        return result
    finally:
        conn.close()


def plan_api(case):
    responses = []
    for index, step in enumerate(case["steps"]):
        try:
            responses.append(request_step(step, responses))
        except Exception:  # noqa: BLE001 - never relay project output
            return 60 + index
    # Only carry values in the trusted supervisor across the process restart.
    case["responses"] = responses
    return 0


def plan_browser(case):
    stage = 47
    try:
        last = case["steps"][-1]
        if last["method"] == "GET" and last["status"] == 200:
            stage = 76
            request_step(last, case["responses"][:-1])
        stage = 47
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path="/usr/bin/chromium-headless-shell",
                args=["--disable-dev-shm-usage"],
            )
            page = browser.new_page()
            page.set_default_timeout(3000)
            stage = 77
            home = page.goto("http://127.0.0.1:8000/")
            if not home or home.status != 200:
                return stage
            stage = 92
            check_visible(page, case)  # noqa: F821
            for i, step in enumerate(case["browser"]):
                stage = 80 + i
                action, target, text = step["action"], step["target"], step["text"]
                if action == "see":
                    page.get_by_text(
                        visible_pattern(text, re.IGNORECASE)  # noqa: F821 - supervisor
                    ).first.wait_for(state="visible")
                elif action == "reload":
                    page.reload()
                elif action == "click":
                    page.get_by_role("button", name=target, exact=True).first.click()
                elif action in {"fill", "select"}:
                    field = page.get_by_label(target, exact=True)
                    if not field.count() and re.fullmatch(r"[a-zA-Z0-9_-]+", target):
                        field = page.locator(
                            f'[name="{target}"]:visible, [id="{target}"]:visible'
                        )
                    # Keep exact label and identifier matches ahead of display punctuation.
                    if not field.count() and not target.endswith(":"):
                        field = page.get_by_label(target + ":", exact=True)
                    if action == "select":
                        field.select_option(label=text)
                    else:
                        field.fill(text)
                else:
                    return stage
            browser.close()
        return 0
    except Exception:  # noqa: BLE001 - expose only the failed step number
        return stage
