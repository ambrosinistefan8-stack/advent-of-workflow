# Challenge 07 · Sleigh Bay Rollback

When a pilot cannot fly, the dispatch team needs its stock, wrapping line and bay back.
Booking `BK-12` reserves 40 toy trains, line `WL-2` and bay `BAY-4`. Rudolph is unavailable.
The booking ends **compensated** after **3 releases**. Dapr reports **COMPLETED**.

[Challenge brief](https://github.com/diagrid-labs/advent-of-workflow/issues/14) · [Workflow](workflow.py) · [Dashboard screenshot](evidence/event-history.png) · [JSON output](evidence/workflow-output.json)

## Read the run

The local Dapr Dev Dashboard recorded 36 events for `sleigh-bk-12-2070084863cd` on 14 December 2026. The task IDs below are visible in the [original screenshot](evidence/event-history.png).

| Task IDs | Observed event | Consequence |
| --- | --- | --- |
| 1, 2, 3 | Stock, line and bay succeed in order. | Each receipt adds one release to the stack. |
| 4, 6, 8 | Pilot assignment fails three times. Timers 5 and 7 wait 1 s and 2 s. | All three reservations stay in place during retries. |
| 9, 10, 11 | Release bay, then line, then stock. | Each release finishes before the next starts. |
| 12 | Execution completes. | The result reports the failed step and three compensations. |

Each reservation declares an SDK retry policy at the scheduling call. A successful retry resumes the chain. Once the SDK raises `TaskFailedError`, the workflow walks only the stored receipts in reverse. A failed release propagates to the runtime so the result cannot claim a complete rollback. All seven activities operate on fictional input in memory. Dapr handles workflow persistence and timers.

## Verify the evidence offline

From this directory, run `python3 verify_run.py` with the Python standard library. It compares the [fixture](booking.json) and output against the [Dapr status response](evidence/dapr-state.json), then checks the activity and timer sequence in the [dashboard text](evidence/event-history.txt). The screenshot is the visual record. The check reads the corresponding text and JSON files.

## Reproduce with Dapr OSS

The recorded run used Python 3.12, the Dapr Workflow Python SDK 1.18.3, Dapr OSS 1.19.3 and Dev Dashboard 0.0.32. Use the [official setup guide](https://github.com/diagrid-labs/advent-of-workflow/blob/main/README.md) to install the Dapr CLI and Dev Dashboard. For a fresh Docker or Podman setup, run `dapr init --runtime-version 1.19.3` once.

Run the following commands in the first terminal from this directory.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
dapr run --app-id advent-challenge-07 --app-port 5107 \
  --dapr-http-port 3507 --dapr-grpc-port 50107 \
  --dapr-listen-addresses 127.0.0.1 \
  -- .venv/bin/python workflow.py worker
```

The worker serves a loopback health endpoint for Dapr. After it prints `Workflow worker ready`, start one instance from a second terminal in the same folder.

```sh
DAPR_HTTP_PORT=3507 DAPR_GRPC_PORT=50107 .venv/bin/python workflow.py run
diagrid-dev-dashboard
```

The runner prints the new instance ID to stderr and the JSON result to stdout. At http://localhost:9090 open **Workflows**, select **advent-challenge-07** and the printed instance, then inspect **Event History**. IDs and timing vary between runs.

For the captured run we used the local Redis state store, placement on port 50005 and the standalone Dapr scheduler on loopback. To reproduce that scheduler setup, start the matching `scheduler` binary separately on unused ports.

```sh
scheduler --id advent-07-scheduler --port 50017 --listen-address 127.0.0.1 \
  --override-broadcast-host-port 127.0.0.1:50017 --placement-enabled \
  --healthz-port 58087 --healthz-listen-address 127.0.0.1 --enable-metrics=false \
  --etcd-data-dir "$PWD/.local/scheduler-data" --etcd-client-port 12379 \
  --etcd-client-listen-address 127.0.0.1 \
  --etcd-initial-cluster 'advent-07-scheduler=http://localhost:12380'
```

Set `DAPR_HOST_IP=127.0.0.1` for the worker and add `--placement-host-address 127.0.0.1:50005 --scheduler-host-address 127.0.0.1:50017` before the `--` in the worker command.

## Tests and scope

[Four unit tests](test_workflow.py) cover success, exhaustion at each of the four positions, failure during release and the resource receipts. [Test log](evidence/tests.txt). The live run exercises the unavailable pilot and both SDK retry timers. The other failure positions are simulated in tests. The implementation and tests were prepared with AI assistance, reusing the worker setup from [challenge 06](../challenge-06/).
