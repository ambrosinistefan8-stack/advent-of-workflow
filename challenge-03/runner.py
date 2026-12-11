"""Run a local Dapr worker or submit a fresh instance. Only stdout carries JSON."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import signal
import sys
from threading import Event, Thread
from uuid import uuid4

from dapr.ext.workflow import DaprWorkflowClient, WorkflowRuntime, WorkflowStatus
from workflow import NAME, INPUT, register


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(204 if self.path == "/healthz" else 404)
        self.end_headers()

    def log_message(self, _format, *args):
        pass


def serve(port):
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    runtime = WorkflowRuntime(maximum_concurrent_activity_work_items=8)
    register(runtime)
    with ThreadingHTTPServer(("127.0.0.1", port), HealthHandler) as health:
        server = Thread(target=health.serve_forever, daemon=True)
        server.start()
        try:
            runtime.start()
            try:
                print(f"Worker ready for {NAME}", flush=True)
                stop.wait()
            finally:
                runtime.shutdown()
        finally:
            health.shutdown()
            server.join()


def run(send_verdict):
    client = DaprWorkflowClient()
    instance = f"{NAME}-{uuid4().hex[:10]}"
    print(f"Workflow instance {instance}", file=sys.stderr, flush=True)
    client.schedule_new_workflow(NAME, input=INPUT, instance_id=instance)
    if send_verdict:
        # Event timing is controlled by the external caller, outside the workflow.
        from time import sleep
        sleep(2)
        client.raise_workflow_event(instance, "verdict", data={"verdict": "naughty"})
    state = client.wait_for_workflow_completion(instance, timeout_in_seconds=90)
    if state is None or state.runtime_status != WorkflowStatus.COMPLETED:
        raise RuntimeError(f"{instance} did not complete successfully: {state}")
    print(json.dumps(json.loads(state.serialized_output), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("worker", "run"))
    parser.add_argument("--health-port", type=int, default=5103)
    parser.add_argument("--verdict", action="store_true", help="Send the operator verdict for run A")
    args = parser.parse_args()
    if args.command == "worker":
        serve(args.health_port)
    else:
        run(args.verdict)
