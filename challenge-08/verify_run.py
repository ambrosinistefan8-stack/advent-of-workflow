"""Offline consistency check for the committed API, status, and dashboard evidence."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return json.loads((EVIDENCE / name).read_text())


def calls(name):
    return [json.loads(line) for line in (EVIDENCE / name).read_text().splitlines()]


def verify():
    mission = json.loads((ROOT / "mission.json").read_text())
    report = read("workflow-output.json")
    original, rerun = read("original.json"), read("rerun.json")
    a, b = original["instanceId"], rerun["instanceId"]
    require(a != b, "same execution ID")
    expected = [{"stage": name, "status": "complete"} for name in mission["stages"] + ["ignite"]]
    require(report == {"missionId": mission["missionId"], "status": "launched",
                       "stagesCompleted": len(expected), "stages": expected}, "wrong result")
    for label, state in (("original", original), ("rerun", rerun)):
        require(state["output"] == report and state["runtimeStatus"] == "COMPLETED", label)
        events = (EVIDENCE / (label + ".txt")).read_text().splitlines()
        require(events.count("SubOrchestrationCreated") == events.count("SubOrchestrationCompleted")
                == events.count("mission-stage") == 4, "child workflows")
        require(events.count("TimerFired") == 2 and "go-no-go" in events, "timers and event")
        require(events.index("ExecutionSuspended") < events.index("ExecutionResumed")
                < events.index("TimerFired") < events.index("EventRaised")
                < events.index(state["instanceId"] + ":0007") < events.index("ExecutionCompleted"),
                "unexpected execution order")
        for task in (1, 3, 5):
            require(f"{a}:{task:04d}" in events, "replayed history prefix")
        require((EVIDENCE / (label + ".png")).read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),
                "missing dashboard capture")

    log = calls("calls.jsonl")
    require(log[0]["request"] == mission, "input mismatch")
    first, second = "/launches/" + a, "/launches/" + b
    changes = [c for c in log if c["method"] != "GET"]
    require([(c["method"], c["path"], c["status"]) for c in changes] == [
        ("POST", "/launches", 202), ("POST", first + "/pause", 202),
        ("POST", first + "/resume", 202), ("POST", first + "/go-no-go", 202),
        ("POST", first + "/rerun", 202), ("DELETE", second, 200), ("DELETE", first, 200),
    ], "management sequence")
    require(changes[0]["response"]["statusUrl"] == first, "Location")
    require(changes[3]["request"] == {"decision": "go"}, "go")
    require(changes[4]["request"] == {"eventId": 7}, "rerun point")
    require(changes[4]["response"]["statusUrl"] == second, "rerun Location")
    require(any(c["response"].get("runtimeStatus") == "SUSPENDED" for c in log), "suspension")
    for path, status in ((first, original), (second, rerun)):
        checks = [c for c in log if c["path"] == path and c["method"] == "GET"]
        require(checks[-2]["response"] == status and checks[-1]["status"] == 404, "purge")
    extra = calls("controls.jsonl")
    require(any(c["response"].get("runtimeStatus") == "TERMINATED" for c in extra), "termination")
    require(any(c["response"].get("progress") == "scrubbed" for c in extra), "no-go")
    print(f"{a} and {b} agree on all four stages. Two purges verified. Control cases passed.")


if __name__ == "__main__":
    verify()
