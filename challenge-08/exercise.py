"""Reproduce challenge 08 against server.py. Capture both screens before cleanup."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:5108"
MISSION = json.loads(Path(__file__).with_name("mission.json").read_text())


def call(method, path, body=None, expect=200):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    started = monotonic()
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        code = response.status
        result = json.load(response)
        item = {"utc": datetime.now(timezone.utc).isoformat(), "method": method, "path": path,
                "request": body, "status": code, "elapsedMs": round((monotonic()-started)*1000, 1),
                "response": result}
        with (out / "calls.jsonl").open("a") as log:
            print(json.dumps(item), file=log)
        if code != expect:
            raise RuntimeError(f"{method} {path}: expected {expect}, received {code}: {result}")
        if code == 202 and response.headers["Location"] != result["statusUrl"]:
            raise RuntimeError("Missing or inconsistent Location header")
        return result


def wait(path, status, progress=None):
    deadline = monotonic() + 90
    while monotonic() < deadline:
        state = call("GET", path)
        if state["runtimeStatus"] == status and (not progress or state["progress"] == progress):
            print(path, status, state["progress"], flush=True)
            return state
        if state["runtimeStatus"] in ("COMPLETED", "TERMINATED", "FAILED"):
            raise RuntimeError(state)
        sleep(1)
    raise TimeoutError(path)


def write(name, value):
    (out / name).write_text(json.dumps(value, indent=2) + "\n")


def exercise():
    if (out / "calls.jsonl").exists():
        raise FileExistsError("Choose a fresh directory for a new run")
    original = call("POST", "/launches", MISSION, 202)["statusUrl"]
    print("Accepted", original, flush=True)
    wait(original, "RUNNING", "hold before align-gyros")
    call("POST", original + "/pause", expect=202)
    wait(original, "SUSPENDED")
    sleep(2)
    call("POST", original + "/resume", expect=202)
    wait(original, "RUNNING")
    wait(original, "RUNNING", "awaiting go-no-go")
    call("POST", original + "/go-no-go", {"decision": "go"}, 202)
    first = wait(original, "COMPLETED")
    write("original.json", first)
    write("workflow-output.json", first["output"])
    point = next(p for p in first["rerunPoints"] if p.get("stage") == "ignite")
    repeat = call("POST", original + "/rerun", {"eventId": point["eventId"]}, 202)["statusUrl"]
    second = wait(repeat, "COMPLETED")
    write("rerun.json", second)
    if (original == repeat or first["output"] != second["output"]
            or first["output"]["status"] != "launched"
            or first["output"]["stagesCompleted"] != len(MISSION["stages"]) + 1):
        raise RuntimeError("Unexpected launch output or identifier")
    print("Inspect both Event History tables now. Save original.png and rerun.png before cleanup.")


def controls():
    """Terminate must be demonstrated separately so the scored run can finish."""
    short = dict(MISSION, stages=["fuel"], holdSeconds=1)
    path = call("POST", "/launches", short, 202)["statusUrl"]
    wait(path, "RUNNING", "awaiting go-no-go")
    call("POST", path + "/rerun", {"eventId": 1}, 409)
    call("DELETE", path, expect=409)
    call("POST", path + "/go-no-go", {"decision": "maybe"}, 400)
    call("POST", path + "/go-no-go", {"decision": "no-go"}, 202)
    outcome = wait(path, "COMPLETED")["output"]
    if outcome["status"] != "scrubbed" or outcome["stagesCompleted"] != 1:
        raise RuntimeError(outcome)
    call("POST", path + "/rerun", {"eventId": 9999}, 404)
    purge(path)
    path = call("POST", "/launches", MISSION, 202)["statusUrl"]
    wait(path, "RUNNING", "hold before align-gyros")
    call("POST", path + "/terminate", expect=202)
    wait(path, "TERMINATED")
    purge(path)


def purge(path):
    call("DELETE", path)
    call("GET", path, expect=404)
    print("Confirmed absent", path)


def cleanup():
    paths = []
    for name in ("rerun", "original"):
        state = json.loads((out / (name + ".json")).read_text())
        if not (out / (name + ".png")).read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Capture both screenshots first")
        paths.append("/launches/" + state["instanceId"])
    for path in paths:
        purge(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["exercise", "controls", "cleanup"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    out = args.directory
    out.mkdir(parents=True, exist_ok=True)
    {"exercise": exercise, "controls": controls, "cleanup": cleanup}[args.command]()
