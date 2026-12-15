# Mission Control · Challenge 08

A rehearsal takes a minute. The operator gets a tracking URL in **20.1 ms** in the recorded run, pauses during the first hold, resumes and gives clearance. Both the original and the rerun finish **launched**. Three preparation stages plus the final child workflow give **4 stages completed**.

[Challenge](https://github.com/diagrid-labs/advent-of-workflow/issues/15) · [Original Dapr history](evidence/original.png) · [Rerun Dapr history](evidence/rerun.png) · [JSON result](evidence/workflow-output.json) · [Recorded requests](evidence/calls.jsonl)

![The local operator console waiting for the decision](evidence/ui-awaiting.png)

The console image is from a separate browser test. [Its request log](evidence/ui-history.txt) shows the controls in reverse chronological order. The [browser run](evidence/ui-status.json) and its [rerun](evidence/ui-rerun.json) also completed with four stages. The two links above are the required Dapr dashboard screenshots for the scored sequence.

## Read the evidence

| Dapr event ID | Event | What to check |
|---|---|---|
| 1 | First child, fuel | The parent waits for this receipt before starting timer 2. |
| 2 | 30 s hold | ExecutionSuspended and ExecutionResumed occur before TimerFired. |
| 3, 4, 5 | Align gyros, hold, warm engines | Each child finishes before the next stage. |
| 6 | Wait for go-no-go | The SDK displays the external wait as a timer without a timeout. The operator sends go. |
| 7 | Final child, ignite | The rerun keeps the earlier history but creates a new child ID at this step. |
| 8 | ExecutionCompleted | Each output has four receipts with status complete. |

The [original status](evidence/original.json) and [rerun status](evidence/rerun.json) include the eligible rerun points. The two unmodified Dapr Dev Dashboard screenshots were taken before cleanup. The final two DELETE/GET pairs in the request log show the purges and the resulting 404 responses. The checks in [verify_run.py](verify_run.py) compare JSON, requests and dashboard text offline. Inspect the images directly to verify the rendered histories.

## Run with Dapr OSS

Use Python 3.12 and the [official Dapr and dashboard setup](https://github.com/diagrid-labs/advent-of-workflow/blob/main/README.md). The captured launch used Dapr CLI 1.19.1, runtime 1.19.3, Redis actor state, the standalone scheduler, Dev Dashboard 0.0.32 and the Python Workflow SDK 1.18.3. Run the commands here from this folder. On a fresh machine, install the CLI and initialise Dapr once with Docker or Podman using `dapr init --runtime-version 1.19.3`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python verify_run.py
dapr run --app-id advent-challenge-08 --app-port 5108 \
  --dapr-http-port 3508 --dapr-grpc-port 50108 \
  --dapr-listen-addresses 127.0.0.1 -- .venv/bin/python server.py
```

In a second terminal launch `diagrid-dev-dashboard`. In a third terminal run the first two commands below. The exercise uses [mission.json](mission.json) and waits for both completions. At http://localhost:9090 open Workflows, select advent-challenge-08, then capture Event History for the two printed IDs. Save those images in `.local/run` as `original.png` and `rerun.png`. Only then run cleanup.

```sh
.venv/bin/python exercise.py controls .local/control
.venv/bin/python exercise.py exercise .local/run
# After saving both Dapr Dev Dashboard images
.venv/bin/python exercise.py cleanup .local/run
```

For manual trials visit [the local control panel](http://127.0.0.1:5108/) in your browser. The screen reads the HTTP API. The event histories come from the separate Dapr dashboard.

## Operator API

[server.py](server.py) listens on 127.0.0.1 for a single trusted operator. The API has no authentication or TLS. Keep it local. POST /launches accepts the challenge input and returns 202 with an instance ID, relative status URL and Location header as soon as Dapr accepts scheduling. In the table below, **URL** is that status URL.

| Method | Route | Action |
|---|---|---|
| GET | URL | Read runtime status, progress and output. On completion also list eligible event IDs. |
| POST | URL/pause | Suspend the running instance. |
| POST | URL/resume | Resume a suspended instance. |
| POST | URL/go-no-go | Send `{"decision":"go"}` or `{"decision":"no-go"}` when requested. |
| POST | URL/terminate | Terminate an active launch and its children. |
| POST | URL/rerun | Supply an eligible event, e.g. `{"eventId":7}` for this run. Returns a new status URL. |
| DELETE | URL | Recursively purge the finished instance. |

[workflow.py](workflow.py) schedules only child workflows, durable timers and an external event. The fictional stages return receipts without doing any external work. A no-go decision skips the final child. The generated workflow service client bundled with the pinned Python SDK provides GetInstanceHistory and RerunWorkflowFromEvent over gRPC. These low-level bindings live in the SDK’s internal namespace. Check them when updating the pinned version. The API rejects a rerun of an unfinished instance with 409 and unsupported event IDs with 404.

The [separate controls](evidence/controls.jsonl) exercise termination during a hold and a one-stage no-go path. They also cover premature purging, a premature rerun, a bad decision and an unknown event. [Unit tests](test_workflow.py) check the generator and API contract in isolation. [Results](evidence/tests.txt). Prepared with AI assistance. All run evidence comes from local Dapr OSS.

### Standalone scheduler for the recorded setup

The local test environment provided Redis and placement at 127.0.0.1:50005. For a matching standalone scheduler, use the scheduler binary for runtime 1.19.3 in a separate terminal on unused ports.

```sh
scheduler --id advent-08-scheduler --port 50018 --listen-address 127.0.0.1 \
  --override-broadcast-host-port 127.0.0.1:50018 --placement-enabled \
  --healthz-port 58088 --healthz-listen-address 127.0.0.1 --enable-metrics=false \
  --etcd-data-dir "$PWD/.local/scheduler-data" --etcd-client-port 12379 \
  --etcd-client-listen-address 127.0.0.1 \
  --etcd-initial-cluster 'advent-08-scheduler=http://localhost:12380'
```

Set `DAPR_HOST_IP=127.0.0.1` and pass `--placement-host-address 127.0.0.1:50005 --scheduler-host-address 127.0.0.1:50018` before the separator in the Dapr run command.
