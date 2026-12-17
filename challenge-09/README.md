# Route planner · Challenge 09

The old flight finished on **v1** after the worker restarted with **v2**. Each planned **7 legs**, four in the north and three in the east. Only the new flight needed airspace clearance. The first check failed, a durable timer fired and the second check returned **clear**.

[Challenge](https://github.com/diagrid-labs/advent-of-workflow/issues/16) · [Workflow source](routes.py) · [Rollout driver](exercise.py) · [Tests](test_routes.py)

| Recorded Dapr OSS flight | Event history | Output | Attempts in statestore |
|---|---|---|---|
| route-v1-f62e1d7e6dd7 | [Dashboard · 12 events](evidence/v1.jpg) · [JSON](evidence/v1-history.json) | [v1 · 7](evidence/v1-output.json) | 0 |
| route-v2-52970ce44b83 | [Dashboard · 21 events](evidence/v2.jpg) · [JSON](evidence/v2-history.json) | [v2 · 7](evidence/v2-output.json) | 2 |

## The deployment on 17 December 2026

1. The first Python process registered only `route-v1` and `plan-region`. At [20:53:51.621 UTC](evidence/before.json) the first instance was durably waiting for dispatch. I stopped that worker, keeping the Dapr sidecar, scheduler and state store running.
2. A new Python process started at 20:53:56 UTC. It registered the original v1 implementation alongside `route-v2`, `region-flight` and `check-airspace`. The [old wait](evidence/resumed.json) still had precisely the same three history entries. The [new wait](evidence/new.json) recorded the exact v2 workflow name.
3. With both waiting, the client sent empty dispatch events at [20:53:59.468 UTC](evidence/v1-dispatch.json) and [20:53:59.471 UTC](evidence/v2-dispatch.json). Dashboard timestamps are CET, one hour ahead.
4. The old instance called two activities in order. Each v2 child planned a region, then the parent called the airspace activity with an SDK retry policy. The activity writes the counter through the Dapr state API before throwing on its first attempt. The key includes the parent instance ID. The driver reads that key independently after completion.

The two JPEG files are full-page captures from the local Dapr Dev Dashboard. The history JSON files contain selected fields from the SDK history RPC and the attempt count. The output files contain the complete workflow results. Built with AI assistance.

## Reproduce

Use Python 3.12, Dapr OSS with a scheduler and an actor-capable component named `statestore`, and the [official dashboard setup](https://github.com/diagrid-labs/advent-of-workflow#readme). This run used Dapr 1.19.3, its scheduler with integrated placement, SQLite actor state, Python SDK 1.18.3 and Dev Dashboard 0.0.32. The standard Dapr local Redis setup also supplies an actor state store. Start in this directory, in a fresh virtual environment.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
```

Keep the sidecar running across the worker restart. With a standard initialised Dapr installation, start it in a dedicated terminal.

```sh
dapr run --app-id route-planner --app-port 5109 --dapr-http-port 3500 --dapr-grpc-port 50001 --dapr-listen-addresses 127.0.0.1
```

| Step | Worker terminal | Driver terminal |
|---|---|---|
| 1 | `python worker.py v1` and wait for READY | `python exercise.py before .local/rehearsal` |
| 2 | Press Enter to exit v1 once before.json exists | Keep the evidence folder |
| 3 | `python worker.py v2` and wait for READY | `python exercise.py after .local/rehearsal` |
| 4 | Leave v2 running while inspecting the dashboard | Run `diagrid-dev-dashboard` |

Open Workflows at [localhost:9090](http://localhost:9090), select each parent ID printed by the driver and inspect Event history. Press Enter in the worker terminal afterwards. Use a fresh evidence folder for each rehearsal. The driver generates new UUID-based IDs and refuses to overwrite results. Offline tests verify the committed run and the planner using a second route.
