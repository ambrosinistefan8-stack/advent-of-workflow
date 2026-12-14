"""Cross-check the BK-12 evidence using the Python standard library."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"


def check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def verify(history, state, booking, result):
    check(state["workflowName"], "sleigh-bay-rollback", "workflow")
    check(state["runtimeStatus"], "COMPLETED", "runtime")
    props = state["properties"]
    check(json.loads(props["dapr.workflow.input"]), booking, "workflow input")
    check(json.loads(props["dapr.workflow.output"]), result, "workflow output")
    completed = ["reserve-stock", "reserve-wrapping-line", "reserve-sleigh-bay"]
    releases = ["release-sleigh-bay", "release-wrapping-line", "release-stock"]
    check(result, {
        "bookingId": "BK-12", "status": "compensated", "failedStep": "assign-pilot",
        "completedSteps": completed, "compensations": releases, "compensationsRun": 3,
    }, "booking outcome")

    # Compare the whole sequence of activity and timer events, ignoring timestamps
    # and orchestration replay markers that vary with the local runtime.
    lines = history.splitlines()
    events = []
    for i, line in enumerate(lines):
        if line in ("ExecutionStarted", "TaskScheduled", "TimerCreated"):
            events.append((line, lines[i + 1]))
        elif line in ("TaskFailed", "TaskCompleted", "TimerFired", "ExecutionCompleted"):
            events.append(line)
    expected = [("ExecutionStarted", "sleigh-bay-rollback")]
    for step in completed:
        expected.extend([("TaskScheduled", step), "TaskCompleted"])
    for attempt in range(3):
        if attempt:
            expected.extend([("TimerCreated", "retry assign-pilot"), "TimerFired"])
        expected.extend([("TaskScheduled", "assign-pilot"), "TaskFailed"])
    for step in releases:
        expected.extend([("TaskScheduled", step), "TaskCompleted"])
    expected.append("ExecutionCompleted")
    check(events, expected, "dashboard event sequence")


if __name__ == "__main__":
    state = json.loads((EVIDENCE / "dapr-state.json").read_text(encoding="utf-8"))
    verify(
        (EVIDENCE / "event-history.txt").read_text(encoding="utf-8"), state,
        json.loads((ROOT / "booking.json").read_text(encoding="utf-8")),
        json.loads((EVIDENCE / "workflow-output.json").read_text(encoding="utf-8")),
    )
    print(f"{state['instanceID']} verified: 3 reservations, 3 failed pilot attempts, "
          "2 retry timers, 3 reverse releases, COMPLETED.")
