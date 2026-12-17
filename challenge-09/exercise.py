"""Run 'before' on the v1 release, restart the worker, then run 'after'."""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import grpc
from dapr.clients import DaprClient
from dapr.ext.workflow import DaprWorkflowClient, WorkflowStatus
from dapr.ext.workflow._durabletask.internal.orchestrator_service_pb2 import GetInstanceHistoryRequest
from dapr.ext.workflow._durabletask.internal.orchestrator_service_pb2_grpc import TaskHubSidecarServiceStub

from routes import V1, V2, STORE, attempt_key

ROOT = Path(__file__).resolve().parent
ROUTE = json.loads((ROOT / "route.json").read_text())


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def record(path, data):
    with path.open("x", encoding="utf-8") as out:
        print(json.dumps(data, indent=2), file=out)
    print(path.name, json.dumps(data), flush=True)


def history(instance):
    # In SDK 1.18.3 the generated RPC exposes structured event names.
    with grpc.insecure_channel("127.0.0.1:" + os.getenv("DAPR_GRPC_PORT", "50001")) as channel:
        events = TaskHubSidecarServiceStub(channel).GetInstanceHistory(
            GetInstanceHistoryRequest(instanceId=instance), timeout=10).events
    rows = []
    for event in events:
        kind = event.WhichOneof("eventType")
        info = getattr(event, kind)
        row = {"at": event.timestamp.ToJsonString(), "event": kind}
        if getattr(info, "name", None):
            row["name"] = info.name
        if kind == "timerCreated" and info.HasField("externalEvent"):
            row["waitFor"] = info.externalEvent.name
        rows.append(row)
    return rows


def confirm_wait(client, instance, name):
    for _ in range(120):
        state = client.get_workflow_state(instance)
        if state and state.runtime_status == WorkflowStatus.RUNNING and (
                state.serialized_custom_status or "").strip('"') == "awaiting dispatch":
            events = history(instance)
            if (state.name != name or not any(e.get("name") == name and
                    e["event"] == "executionStarted" for e in events)):
                raise RuntimeError(f"Incorrect workflow name: {events}")
            if any(e.get("waitFor") == "dispatch" for e in events):
                return {"at": now(), "instanceId": instance, "workflow": name,
                        "status": "awaiting dispatch", "history": events}
        time.sleep(0.25)
    raise TimeoutError(f"No verified dispatch wait for {instance}: {state}")


def start(client, name):
    instance = name + "-" + uuid4().hex[:12]
    print("Scheduling", instance, flush=True)
    client.schedule_new_workflow(name, instance_id=instance, input=ROUTE)
    return confirm_wait(client, instance, name)


def run(phase, folder):
    client = DaprWorkflowClient()
    if phase == "before":
        folder.mkdir(parents=True, exist_ok=False)
        record(folder / "before.json", start(client, V1))
        return
    old = json.loads((folder / "before.json").read_text())["instanceId"]
    record(folder / "resumed.json", confirm_wait(client, old, V1))
    new = start(client, V2)
    record(folder / "new.json", new)
    instances = {"v1": old, "v2": new["instanceId"]}
    for version, instance in instances.items():
        sent = now()
        client.raise_workflow_event(instance, "dispatch", data={})
        record(folder / f"{version}-dispatch.json",
               {"at": sent, "instanceId": instance, "event": "dispatch", "data": {}})
    for version, instance in instances.items():
        state = client.wait_for_workflow_completion(instance, timeout_in_seconds=60)
        if not state or state.runtime_status != WorkflowStatus.COMPLETED:
            raise RuntimeError(f"Workflow failed: {state}")
        output = json.loads(state.serialized_output)
        record(folder / f"{version}-output.json", output)
        with DaprClient() as db:
            count = db.get_state(store_name=STORE, key=attempt_key(instance)).data
        record(folder / f"{version}-history.json",
               {"instanceId": instance, "workflow": state.name, "status": "COMPLETED",
                "airspaceAttempts": int(count or b"0"), "history": history(instance)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["before", "after"])
    parser.add_argument("folder", type=Path)
    options = parser.parse_args()
    run(options.phase, options.folder)
