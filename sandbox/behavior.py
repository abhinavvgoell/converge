"""Fixed behavior checks appended to the startup supervisor for browser runs only."""

import http.client
import json
import re
import time


def request_data(case, body=None, *, shape=False):
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=3)
    try:
        if body is None:
            conn.request("GET", case["get"])
        else:
            conn.request(
                "POST",
                case["post"],
                json.dumps(body),
                {"Content-Type": "application/json"},
            )
        response = conn.getresponse()
        if body is not None:
            return response.status
        if response.status != 200:
            raise ValueError()
        data = response.read(131073)
        if len(data) > 131072:
            raise ValueError()
        rows = json.loads(data)
        wrapped = isinstance(rows, dict)
        if wrapped:
            (rows,) = [v for v in rows.values() if isinstance(v, list)]
        if not isinstance(rows, list) or any(
            not isinstance(r, (dict, list)) for r in rows
        ):
            raise ValueError()
        return (rows, wrapped) if shape else rows
    finally:
        conn.close()


def matches(row, record):
    def equal(a, b):
        return type(a) is not bool and a == b

    if isinstance(row, dict):
        return all(equal(row.get(k), v) for k, v in record.items())
    return all(any(equal(item, v) for item in row) for v in record.values())


def api_checks(case):
    stage = 40
    try:
        original = request_data(case)
        stage = 41
        for invalid in case["invalid"]:
            if (
                request_data(case, invalid) not in (400, 409, 422)
                or request_data(case) != original
            ):
                return stage
        stage = 42
        record = case["first"]
        if request_data(case, record) not in (200, 201):
            return stage
        rows = request_data(case)
        if len(rows) != len(original) + 1 or sum(matches(r, record) for r in rows) != 1:
            return stage
        return 0
    except Exception:  # noqa: BLE001 - expose only the bounded stage code
        return stage


def browser_checks(case):
    stage = 43
    try:
        rows, wrapped = request_data(case, shape=True)
        saved = next((r for r in rows if matches(r, case["first"])), None)
        if saved is None:
            return stage
        # Only a fixed code identifying the response shape crosses the sandbox boundary.
        render_code = (
            (48 if isinstance(saved, list) else 49)
            if wrapped
            else (50 if isinstance(saved, list) else 44)
        )
        stage = 47
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path="/usr/bin/chromium-headless-shell",
                args=["--disable-dev-shm-usage"],
            )
            page = browser.new_page()
            page.set_default_timeout(3500)
            stage = render_code
            page.goto("http://127.0.0.1:8000/")

            stage = 92
            check_visible(page, case)  # noqa: F821
            stage = render_code

            def visible(record):
                text = str(record[case["display"]])
                match = page.get_by_text(visible_pattern(text)).first  # noqa: F821 - supervisor
                match.wait_for(state="visible")
                # Include adjacent units and labels when the number sits in a child span.
                row = match.locator(
                    "xpath=ancestor-or-self::*[self::li or self::tr or self::article or @role='row' or @role='listitem'][1]"
                )
                return " ".join((row if row.count() else match).inner_text().split())

            visible(case["first"])
            stage = 45
            form = page.locator("form:visible").first
            inputs = form.locator(
                'input:visible:not([type="submit"]):not([type="button"]),textarea:visible'
            )
            second = case["second"]
            if inputs.count() != len(second):
                return stage
            for i, (key, value) in enumerate(second.items()):
                by_name = form.locator(f'[name="{key}"]:visible, [id="{key}"]:visible')
                field = by_name if by_name.count() == 1 else inputs.nth(i)
                field.fill(str(value))
            form.locator(
                'button:not([type]):visible, [type="submit"]:visible'
            ).first.click()
            before = visible(second)
            page.reload()
            after = visible(second)
            if not before or before != after:
                return 51
            current = request_data(case)
            if len(current) != len(rows) + 1 or not all(
                any(matches(r, item) for r in current)
                for item in [case["first"], second]
            ):
                return stage
            stage = 46
            delete = page.get_by_role(
                "button", name=re.compile(r"^delete\b", re.IGNORECASE)
            )
            if delete.count():
                page.on("dialog", lambda dialog: dialog.accept())
                delete.first.click()
                deadline = time.monotonic() + 3
                while len(request_data(case)) != len(current) - 1:
                    if time.monotonic() > deadline:
                        return stage
                    page.wait_for_timeout(100)
                page.reload()
                if len(request_data(case)) != len(current) - 1:
                    return stage
            browser.close()
        return 0
    except Exception:  # noqa: BLE001 - expose only the bounded stage code
        return stage
