"""Challenge 06. Test six tubes in parallel and report one failed order."""

import argparse
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import signal
import sys
from threading import Event, Thread
from uuid import uuid4

from dapr.clients import DaprClient
from dapr.ext.workflow import DaprWorkflowClient, RetryPolicy, TaskFailedError, WorkflowRuntime, WorkflowStatus, when_all
from dapr.ext.workflow._durabletask.task import NonRetryableError


WORKFLOW = "vacuum-tube-bank"
TEST_TUBE = "test-tube"
ORDER_REPLACEMENT = "order-replacement"
STORE = "statestore"


class FlickeringTubeError(Exception):
    pass


def test_tube(_context, tube):
    tube_id = tube["tubeId"]
    key = f"challenge-06:{tube['instanceId']}:{tube_id}"
    with DaprClient() as state:
        previous = state.get_state(store_name=STORE, key=key).data
        attempts = int(previous or b"0") + 1
        state.save_state(store_name=STORE, key=key, value=str(attempts).encode())
    if attempts <= tube["failFirst"]:
        raise FlickeringTubeError(f"{tube_id} flickered on attempt {attempts}")
    return {"tubeId": tube_id, "attempts": attempts}


def order_replacement(_context, order):
    if order["supplier"] == "closed":
        raise NonRetryableError("supplier closed")
    return {"status": "placed", "tubes": order["tubes"]}


def vacuum_tube_bank(context, bank):
    retry = RetryPolicy(
        max_number_of_attempts=3,
        first_retry_interval=timedelta(seconds=1),
        backoff_coefficient=2,
        max_retry_interval=timedelta(seconds=4),
    )
    pending = [
        context.call_activity(TEST_TUBE, input={**tube, "instanceId": context.instance_id}, retry_policy=retry)
        for tube in bank["tubes"]
    ]
    results = yield when_all(pending)
    # Preserve the input order even though the activities finish at different times.
    by_tube = {result["tubeId"]: result for result in results}
    tubes = [by_tube[tube["tubeId"]] for tube in bank["tubes"]]
    worn = [tube["tubeId"] for tube in tubes if tube["attempts"] > 1]

    try:
        replacement = yield context.call_activity(
            ORDER_REPLACEMENT, input={"tubes": worn, "supplier": bank["supplier"]}
        )
    except TaskFailedError as error:
        if error.details.error_type != NonRetryableError.__name__ or error.details.message != "supplier closed":
            raise
        replacement = {"status": "failed", "reason": error.details.message, "tubes": worn}

    return {
        "bankId": bank["bankId"],
        "tubes": tubes,
        "totalAttempts": sum(tube["attempts"] for tube in tubes),
        "wornCount": len(worn),
        "wornTubes": worn,
        "replacementOrder": replacement,
    }


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(204 if self.path == "/healthz" else 404)
        self.end_headers()

    def log_message(self, _format, *args):
        pass


def serve(health_port):
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_args: stop.set())
    signal.signal(signal.SIGTERM, lambda *_args: stop.set())
    runtime = WorkflowRuntime(maximum_concurrent_activity_work_items=6)
    runtime.workflow(name=WORKFLOW)(vacuum_tube_bank)
    runtime.activity(name=TEST_TUBE)(test_tube)
    runtime.activity(name=ORDER_REPLACEMENT)(order_replacement)
    # Dapr 1.19 uses the app channel to attach the scheduler job stream.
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
    bank = json.loads(Path(__file__).with_name("bank.json").read_text(encoding="utf-8"))
    client = DaprWorkflowClient()
    instance = f"bank-b3-{uuid4().hex[:12]}"
    print(f"Workflow instance {instance}", file=sys.stderr, flush=True)
    client.schedule_new_workflow(WORKFLOW, instance_id=instance, input=bank)
    state = client.wait_for_workflow_completion(instance, timeout_in_seconds=45)
    if state is None or state.runtime_status != WorkflowStatus.COMPLETED:
        raise RuntimeError(f"The workflow did not complete successfully: {state}")
    print(json.dumps(json.loads(state.serialized_output), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("worker", "run"))
    parser.add_argument("--health-port", type=int, default=5106)
    options = parser.parse_args()
    if options.command == "worker":
        serve(options.health_port)
    else:
        run()
