import sys
import time

import httpx

url = "https://converge-harness.vercel.app"


def check(c, path, data=None):
    r = (
        c.get(url + path)
        if data is None
        else c.post(url + path, json=data, headers={"Origin": url})
    )
    print(
        path,
        r.status_code,
        r.text[:180] if "zip" not in path else len(r.content),
        flush=True,
    )
    r.raise_for_status()
    return r.json() if "json" in r.headers.get("content-type", "") else r


def client():
    c = httpx.Client(timeout=100, follow_redirects=True)
    check(c, "/workspace")
    check(c, "/health")
    return c


a = client()
p = check(
    a, "/projects", {"title": "Test Todo", "goal": "Track tasks", "template": "todo"}
)["id"]
run = check(a, "/projects/" + p + "/runs", {})

key = run.get("run_id") or run["id"]
b = client()
assert not check(b, "/projects")
assert b.get(url + "/projects/" + p).status_code == 404
for i in range(40):
    r = check(a, "/runs/" + key)
    if r["status"] == "succeeded":
        break
    if r["status"] == "failed":
        print(str(r)[-800:])
        sys.exit(1)
    time.sleep(3)
assert check(a, "/runs/" + key + "/artifacts/source.zip").content.startswith(b"PK")
