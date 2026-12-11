# Challenge 06 · Vacuum Tube Failure

The Dapr Workflow SDK runs a bank test for six fictional vacuum tubes. The workflow schedules all six `test-tube` activities before waiting for the group. Each activity uses an SDK retry policy with three attempts, a one-second starting interval, a backoff factor of two and a four-second maximum interval. The activity saves its attempt count to the Dapr `statestore` under a key containing the workflow instance ID and tube ID before reporting a failure.

After all tests finish, `vacuum-tube-bank` calls `order-replacement` once, with no retry policy. The closed supplier raises the SDK's `NonRetryableError`. The workflow reports that expected failure and surfaces unexpected failures. The output preserves the input order for both the tube results and the worn-tube list. [Official challenge](https://github.com/diagrid-labs/advent-of-workflow/issues/13)

## Run it with Dapr OSS

Use Dapr CLI and runtime 1.19 or newer, Docker or Podman for the local Dapr services, and Python 3.11 or newer. Run the following in `challenge-06` from a shell that has the `dapr` executable on its path. If your Dapr services are already initialized, skip `dapr init`.

```sh
dapr init --runtime-version 1.19.3
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v

dapr run --app-id advent-challenge-06 --app-port 5106 \
  --dapr-http-port 3506 --dapr-grpc-port 50061 \
  --dapr-listen-addresses 127.0.0.1 \
  -- .venv/bin/python workflow.py worker
```

The worker binds a loopback health endpoint on port 5106 so the Dapr sidecar can establish its app channel. Wait for `Workflow worker ready`. Then use a second terminal in the same folder to submit the fixture with a new instance ID and read the final result from Dapr.

```sh
DAPR_GRPC_PORT=50061 DAPR_HTTP_PORT=3506 .venv/bin/python workflow.py run
```

The report should list attempts `3, 1, 2, 1, 3, 1` for `T1` through `T6`, with `totalAttempts: 11` and `wornCount: 3`. `T1`, `T3` and `T5` appear in that order. The replacement failure has reason `supplier closed`, and the workflow status is `COMPLETED`.

## Capture the required evidence

Start the free Dapr Dev Dashboard with the same Dapr CLI on `PATH`. Select **Workflows**, open the instance ID printed by the runner, and capture its **Event History** table. The six initial schedules show the parallel dispatch. The final workflow state is Completed. The output printed by `workflow.py run` is the text to paste into the challenge submission alongside that screenshot. [Dashboard setup and evidence rules](https://github.com/diagrid-labs/advent-of-workflow/blob/main/README.md)

## Local scheduler alternative

If the containerized scheduler never responds to `WatchHosts`, a standalone Scheduler binary from the same Dapr release can run on loopback with an isolated embedded etcd. Keep the Redis `statestore` from your existing local Dapr setup. With the official `scheduler` binary on your path, run the following in a separate terminal.

```sh
scheduler --id advent-06-scheduler --port 50016 --listen-address 127.0.0.1 \
  --override-broadcast-host-port 127.0.0.1:50016 --placement-enabled \
  --healthz-port 58086 --healthz-listen-address 127.0.0.1 --enable-metrics=false \
  --etcd-data-dir "$PWD/.local/scheduler-data" \
  --etcd-client-port 12379 --etcd-client-listen-address 127.0.0.1 \
  --etcd-initial-cluster 'advent-06-scheduler=http://localhost:12380'
```

Start the same app with `DAPR_HOST_IP=127.0.0.1` and add `--scheduler-host-address 127.0.0.1:50016` before the `--` separator in the `dapr run` command. If you installed Dapr in an isolated directory, pass the same `--runtime-path` to `dapr run` and use the installed components directory with `--resources-path`.

## Evidence from 11 December 2026

All six tests start together. The Dapr state store tracks attempts by instance and tube. The SDK schedules five retries, giving 11 attempts and three worn tubes. One replacement order fails with supplier closed. The workflow records the failure and completes.

- `bank-b3-e4f5e35f4bf8` · [Dashboard history](evidence/event-history.png) · [JSON output](evidence/workflow-output.json)

[Unit tests](evidence/tests.txt) · 3 passed. The implementation and tests were prepared with AI assistance. All screenshots show local Dapr OSS runs using the supplied fictional inputs.
