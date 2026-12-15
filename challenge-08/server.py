"""Loopback HTTP API for the Dapr OSS challenge 08 worker. No external integrations."""

import json
import os
import re
import signal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

import grpc
from dapr.ext.workflow import DaprWorkflowClient, WorkflowRuntime, WorkflowStatus
from dapr.ext.workflow._durabletask.internal.orchestrator_service_pb2 import (
    GetInstanceHistoryRequest, RerunWorkflowFromEventRequest,
)
from dapr.ext.workflow._durabletask.internal.orchestrator_service_pb2_grpc import (
    TaskHubSidecarServiceStub,
)

from workflow import EVENT, LAUNCH, register

MAX_BYTES = 8192
ROUTE = re.compile(r"/launches/(flight-[0-9a-f]{12})(?:/([a-z-]+))?")
ACTIVE = (WorkflowStatus.RUNNING, WorkflowStatus.SUSPENDED, WorkflowStatus.PENDING)


class Problem(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def validate(mission):
    def name(value):
        return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value)

    stages = mission.get("stages")
    hold = mission.get("holdSeconds")
    if not name(mission.get("missionId")):
        raise Problem(400, "Invalid missionId")
    if (not isinstance(stages, list) or not 1 <= len(stages) <= 50
            or not all(name(s) and s != "ignite" for s in stages)):
        raise Problem(400, "Expected 1 to 50 stage names, excluding ignite")
    if type(hold) is not int or not 1 <= hold <= 3600:
        raise Problem(400, "holdSeconds must be an integer from 1 through 3600")


def new_id():
    return "flight-" + uuid4().hex[:12]


class MissionClient(DaprWorkflowClient):
    @staticmethod
    def channel():
        addr = "127.0.0.1:" + os.getenv("DAPR_GRPC_PORT", "50001")
        return grpc.insecure_channel(addr)

    def rerun_points(self, source):
        with self.channel() as channel:
            service = TaskHubSidecarServiceStub(channel)
            history = service.GetInstanceHistory(GetInstanceHistoryRequest(instanceId=source), timeout=10)
        points = []
        for event in history.events:
            kind = event.WhichOneof("eventType")
            if kind in ("taskScheduled", "timerCreated", "childWorkflowInstanceCreated"):
                point = {"eventId": event.eventId, "kind": kind}
                if kind == "childWorkflowInstanceCreated":
                    point["stage"] = json.loads(event.childWorkflowInstanceCreated.input.value)
                elif kind == "timerCreated" and event.timerCreated.HasField("externalEvent"):
                    point["waitFor"] = event.timerCreated.externalEvent.name
                points.append(point)
        return points

    def rerun(self, source, event_id):
        # SDK 1.18.3 includes the generated Workflow RPC client but lacks a
        # high-level rerun wrapper. Keep the version-specific call in one place.
        with self.channel() as channel:
            workflow_client = TaskHubSidecarServiceStub(channel)
            req = RerunWorkflowFromEventRequest(
                sourceInstanceID=source, eventID=event_id, newInstanceID=new_id()
            )
            return workflow_client.RerunWorkflowFromEvent(req, timeout=10).newInstanceID


def accepted(instance):
    return 202, {"instanceId": instance, "statusUrl": "/launches/" + instance}


def parse_value(value):
    if not value:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def handle(client, method, path, data):
    if method == "GET" and path == "/healthz":
        return 200, {"status": "ready"}
    if method == "POST" and path == "/launches":
        validate(data)
        instance = client.schedule_new_workflow(LAUNCH, instance_id=new_id(), input=data)
        return accepted(instance)

    route = ROUTE.fullmatch(path)
    if not route:
        raise Problem(404, "Unknown endpoint")
    instance, action = route.groups()
    state = client.get_workflow_state(instance)
    if state is None or state.name != LAUNCH:
        raise Problem(404, "Unknown launch")
    status = state.runtime_status
    progress = parse_value(state.serialized_custom_status)
    # On a rerun directly from the event-wait timer, Dapr initially has no
    # custom status. Recognise the pending wait from that instance's history.
    if status == WorkflowStatus.RUNNING and progress is None:
        points = client.rerun_points(instance)
        if points and points[-1].get("waitFor") == EVENT:
            progress = "awaiting go-no-go"
    if method == "GET" and not action:
        result = {
            "instanceId": instance, "runtimeStatus": status.name, "progress": progress,
            "output": parse_value(state.serialized_output),
        }
        if status == WorkflowStatus.COMPLETED:
            result["rerunPoints"] = client.rerun_points(instance)
        return 200, result
    if method == "DELETE" and not action:
        if status in ACTIVE:
            raise Problem(409, "Stop the active launch before purging")
        client.purge_workflow(instance, recursive=True)
        return 200, {"purged": instance}
    if method != "POST":
        raise Problem(405, "Method not allowed")

    if action == "rerun":
        if status != WorkflowStatus.COMPLETED:
            raise Problem(409, "Rerun requires a completed launch")
        event_id = data.get("eventId")
        if type(event_id) is not int or not 0 <= event_id < 2**31:
            raise Problem(400, "Expected a non-negative numeric eventId")
        if not any(event_id == p["eventId"] for p in client.rerun_points(instance)):
            raise Problem(404, "No rerunnable event with that ID")
        return accepted(client.rerun(instance, event_id))
    if action == "pause":
        if status != WorkflowStatus.RUNNING:
            raise Problem(409, "Launch is not running")
        client.pause_workflow(instance)
    elif action == "resume":
        if status != WorkflowStatus.SUSPENDED:
            raise Problem(409, "Launch is not suspended")
        client.resume_workflow(instance)
    elif action == "terminate":
        if status not in ACTIVE:
            raise Problem(409, "Launch is no longer active")
        client.terminate_workflow(instance, recursive=True)
    elif action == EVENT:
        if data.get("decision") not in ("go", "no-go"):
            raise Problem(400, "Expected go or no-go")
        if status != WorkflowStatus.RUNNING or progress != "awaiting go-no-go":
            raise Problem(409, "Launch is not waiting for a decision")
        client.raise_workflow_event(instance, EVENT, data={"decision": data["decision"]})
    else:
        raise Problem(404, "Unknown operation")
    return accepted(instance)


class Handler(BaseHTTPRequestHandler):
    def dispatch(self):
        try:
            host = "127.0.0.1:5108"
            if self.headers.get("Host") != host or self.headers.get("Origin") not in (None, "http://" + host):
                raise Problem(403, "Use the local loopback API")
            if self.command == "GET" and self.path == "/":
                page = Path(__file__).with_name("dashboard.html")
                if not page.is_file():
                    raise Problem(404, "Dashboard file is missing")
                body = page.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= MAX_BYTES:
                raise Problem(413, "Request body too large")
            data = json.loads(self.rfile.read(length)) if length else {}
            if not isinstance(data, dict):
                raise Problem(400, "Expected a JSON object")
            code, result = handle(self.server.client, self.command, self.path, data)
        except Problem as error:
            code, result = error.code, {"error": str(error)}
        except (UnicodeDecodeError, ValueError):
            code, result = 400, {"error": "Invalid request"}
        except grpc.RpcError as error:
            code = {grpc.StatusCode.NOT_FOUND: 404, grpc.StatusCode.INVALID_ARGUMENT: 400,
                    grpc.StatusCode.FAILED_PRECONDITION: 409}.get(error.code(), 502)
            result = {"error": error.details()}
        body = json.dumps(result).encode()
        self.send_response(code)
        if code == 202:
            self.send_header("Location", result["statusUrl"])
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_DELETE = dispatch


def serve():
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    runtime = WorkflowRuntime()
    register(runtime)
    with ThreadingHTTPServer(("127.0.0.1", 5108), Handler) as server:
        server.client = MissionClient()
        runtime.start()
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print("Mission Control ready on http://127.0.0.1:5108", flush=True)
            stop.wait()
        finally:
            server.shutdown()
            thread.join()
            server.client.close()
            runtime.shutdown()


if __name__ == "__main__":
    serve()
