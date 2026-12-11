"""Reindeer telemetry. Watch one reading per generation and carry forward alerts."""

from datetime import timedelta


NAME = "reindeer-telemetry-monitor"
READ_TELEMETRY = "read-telemetry"
INTERVAL = timedelta(seconds=2)
INPUT = {"reindeer": "Comet", "cycle": 1, "cycleBudget": 6, "alerts": []}

TELEMETRY = {
    "Comet": {
        1: {"heartRate": 62, "harnessTension": 310, "flightReady": False},
        2: {"heartRate": 91, "harnessTension": 320, "flightReady": False},
        3: {"heartRate": 70, "harnessTension": 455, "flightReady": False},
        4: {"heartRate": 66, "harnessTension": 300, "flightReady": True},
    },
}
THRESHOLDS = {"heartRate": 85, "harnessTension": 400}


def read_telemetry(_context, reading_request):
    return dict(TELEMETRY[reading_request["reindeer"]][reading_request["cycle"]])


def reindeer_telemetry_monitor(context, state):
    cycle = state["cycle"]
    reading = yield context.call_activity(
        READ_TELEMETRY, input={"reindeer": state["reindeer"], "cycle": cycle}
    )
    alerts = state["alerts"] + [
        {"cycle": cycle, "metric": metric, "value": reading[metric]}
        for metric, threshold in THRESHOLDS.items()
        if reading[metric] > threshold
    ]

    if reading["flightReady"]:
        status = "flight-ready"
    elif cycle == state["cycleBudget"]:
        status = "budget-exhausted"
    else:
        yield context.create_timer(INTERVAL)
        context.continue_as_new({**state, "cycle": cycle + 1, "alerts": alerts})
        return

    return {
        "cyclesRun": cycle,
        "alertCount": len(alerts),
        "alerts": alerts,
        "status": status,
    }


def register(runtime):
    runtime.workflow(name=NAME)(reindeer_telemetry_monitor)
    runtime.activity(name=READ_TELEMETRY)(read_telemetry)
