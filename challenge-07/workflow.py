"""Sleigh Bay Rollback • Dapr Workflow, challenge 07."""

import argparse
import json
import signal
import sys
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

from dapr.ext.workflow import (
    DaprWorkflowClient, RetryPolicy, TaskFailedError, WorkflowRuntime, WorkflowStatus,
)

WORKFLOW = "sleigh-bay-rollback"


# Pure activities. Receipts identify the specific resources to give back.
def reserve_stock(_ctx, booking):
    return {"bookingId": booking["bookingId"], "toy": booking["toy"], "quantity": booking["quantity"]}


def reserve_wrapping_line(_ctx, booking):
    return {"bookingId": booking["bookingId"], "wrappingLine": booking["wrappingLine"]}


def reserve_sleigh_bay(_ctx, booking):
    return {"bookingId": booking["bookingId"], "sleighBay": booking["sleighBay"]}


def assign_pilot(_ctx, booking):
    if not booking["pilotAvailable"]:
        raise ValueError(f"Pilot {booking['pilot']} is unavailable")
    return {"bookingId": booking["bookingId"], "pilot": booking["pilot"]}


def release_sleigh_bay(_ctx, receipt):
    return {"bookingId": receipt["bookingId"], "releasedBay": receipt["sleighBay"]}


def release_wrapping_line(_ctx, receipt):
    return {"bookingId": receipt["bookingId"], "releasedLine": receipt["wrappingLine"]}


def release_stock(_ctx, receipt):
    return {"bookingId": receipt["bookingId"], "toy": receipt["toy"], "returned": receipt["quantity"]}


ACTIVITIES = {
    "reserve-stock": reserve_stock,
    "reserve-wrapping-line": reserve_wrapping_line,
    "reserve-sleigh-bay": reserve_sleigh_bay,
    "assign-pilot": assign_pilot,
    "release-sleigh-bay": release_sleigh_bay,
    "release-wrapping-line": release_wrapping_line,
    "release-stock": release_stock,
}

# Pilot assignment is the last step. Once it succeeds the booking is complete.
STEPS = (
    ("reserve-stock", "release-stock"),
    ("reserve-wrapping-line", "release-wrapping-line"),
    ("reserve-sleigh-bay", "release-sleigh-bay"),
    ("assign-pilot", None),
)


def sleigh_bay_rollback(context, booking):
    completed = []
    undo = []
    released = []
    failed_step = None
    for reserve, release in STEPS:
        try:
            receipt = yield context.call_activity(
                reserve,
                input=booking,
                retry_policy=RetryPolicy(
                    max_number_of_attempts=3,
                    first_retry_interval=timedelta(seconds=1),
                    backoff_coefficient=2,
                ),
            )
        except TaskFailedError:
            # The SDK resolves retries before delivering this exception.
            failed_step = reserve
            break
        completed.append(reserve)
        if release is not None:
            undo.append((release, receipt))

    if failed_step is not None:
        for release, receipt in reversed(undo):
            # A failed release must never be reported as a successful rollback.
            yield context.call_activity(release, input=receipt)
            released.append(release)

    return {
        "bookingId": booking["bookingId"],
        "status": "compensated" if failed_step else "booked",
        "failedStep": failed_step,
        "completedSteps": completed,
        "compensations": released,
        "compensationsRun": len(released),
    }


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(204 if self.path == "/healthz" else 404)
        self.end_headers()

    def log_message(self, _format, *args):
        pass


def serve(health_port):
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    runtime = WorkflowRuntime()
    runtime.workflow(name=WORKFLOW)(sleigh_bay_rollback)
    for name, activity in ACTIVITIES.items():
        runtime.activity(name=name)(activity)
    # Local app channel for the Dapr scheduler. No activity uses this endpoint.
    with ThreadingHTTPServer(("127.0.0.1", health_port), HealthHandler) as health:
        server = Thread(target=health.serve_forever, daemon=True)
        server.start()
        try:
            runtime.start()
            try:
                print("Workflow worker ready", flush=True)
                stop.wait()
            finally:
                runtime.shutdown()
        finally:
            health.shutdown()
            server.join()


def run():
    booking = json.loads(Path(__file__).with_name("booking.json").read_text(encoding="utf-8"))
    client = DaprWorkflowClient()
    instance = f"sleigh-{booking['bookingId'].lower()}-{uuid4().hex[:12]}"
    print(f"Workflow instance {instance}", file=sys.stderr, flush=True)
    client.schedule_new_workflow(WORKFLOW, instance_id=instance, input=booking)
    state = client.wait_for_workflow_completion(instance, timeout_in_seconds=60)
    if state is None or state.runtime_status != WorkflowStatus.COMPLETED:
        raise RuntimeError(f"Workflow did not complete successfully: {state}")
    print(json.dumps(json.loads(state.serialized_output), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("worker", "run"))
    parser.add_argument("--health-port", type=int, default=5107)
    args = parser.parse_args()
    if args.command == "worker":
        serve(args.health_port)
    else:
        run()
