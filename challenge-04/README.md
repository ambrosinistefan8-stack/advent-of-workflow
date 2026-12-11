# Challenge 04 — Reindeer Telemetry Monitor

The read-telemetry activity reads one row from the local telemetry table. The workflow evaluates one reading per generation. It carries the next cycle number and accumulated alerts forward through Dapr's continue-as-new after a durable two-second timer.

## Prediction before execution

| Cycle | Heart rate | Harness tension | Outcome |
| --- | ---: | ---: | --- |
| 1 | 62 | 310 | No alert |
| 2 | 91 | 320 | Heart rate is above 85 |
| 3 | 70 | 455 | Harness tension is above 400 |
| 4 | 66 | 300 | Flight-ready |

Comet stops at **4 cycles** with **2 alerts**. Flight readiness takes priority over the cycle budget, so cycles 5 and 6 do not run.

Expected output

    {
      "cyclesRun": 4,
      "alertCount": 2,
      "alerts": [
        {"cycle": 2, "metric": "heartRate", "value": 91},
        {"cycle": 3, "metric": "harnessTension", "value": 455}
      ],
      "status": "flight-ready"
    }

## Run with Dapr OSS

[Challenge 04 specification](https://github.com/diagrid-labs/advent-of-workflow/issues/11). Use Python 3.12, Dapr CLI 1.19 and a Dapr runtime with a state store, placement and a scheduler. On a new local installation, run `dapr init --runtime-version 1.19.3` with Docker available. Start inside this folder in an isolated Python environment.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
dapr run --app-id solo-advent-04 --app-port 5104 --dapr-http-port 3504 --dapr-grpc-port 50104 --dapr-listen-addresses 127.0.0.1 -- python runner.py worker
```

In a second terminal with the same Python environment use the following POSIX shell commands. Each run creates a fresh instance.

```sh
export DAPR_GRPC_PORT=50104 DAPR_HTTP_PORT=3504
python runner.py run
```

Follow the instance ID from standard error in the Dapr Dev Dashboard. The output on standard output is the JSON returned by the workflow. The recorded runs used a loopback Dapr scheduler on port 50016. On a default working Dapr installation the standard scheduler port is sufficient.

## Evidence from 11 December 2026

The capture shows only the final generation. Comet carries two alerts across continue-as-new boundaries and stops on cycle four. Earlier cycles raised a heart-rate alert and a harness-tension alert.

- `reindeer-telemetry-monitor-8b9cbfaec1` · [Dashboard history](evidence/event-history.png) · [JSON output](evidence/workflow-output.json)

[Unit tests](evidence/tests.txt) · 3 passed. The implementation and tests were prepared with AI assistance. All screenshots show local Dapr OSS runs using the supplied fictional inputs.
