# 05 · The District Relay

[Official brief](https://github.com/diagrid-labs/advent-of-workflow/issues/12)

## Prediction before execution

A load serves up to 50 households. Each district must round up independently.

| District | Households | Loads | Manifest |
| --- | ---: | ---: | --- |
| north-ridge | 120 | 3 | MAN-north-ridge |
| glacier-bay | 75 | 2 | MAN-glacier-bay |
| aurora-flats | 210 | 5 | MAN-aurora-flats |
| **Total** | **405** | **10** | |

## Review

The parent schedules three separate Dapr child workflows with deterministic IDs. Each child reads its own roster, allocates capacity, then seals its manifest. The parent waits for all results, restores input order and sums the returned values. The test suite changes the rosters and reverses the simulated completion order to check that logic.

Inspect the parent instance named `district-relay` in the Dapr Dev Dashboard. Its Event History shows each `plan-district` sub-orchestration starting and completing. Each child's history holds its own three activities.

## Run with Dapr OSS

[Challenge 05 specification](https://github.com/diagrid-labs/advent-of-workflow/issues/12). Use Python 3.12, Dapr CLI 1.19 and a Dapr runtime with a state store, placement and a scheduler. On a new local installation, run `dapr init --runtime-version 1.19.3` with Docker available. Start inside this folder in an isolated Python environment.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
dapr run --app-id solo-advent-05 --app-port 5105 --dapr-http-port 3505 --dapr-grpc-port 50105 --dapr-listen-addresses 127.0.0.1 -- python runner.py worker
```

In a second terminal with the same Python environment use the following POSIX shell commands. Each run creates a fresh instance.

```sh
export DAPR_GRPC_PORT=50105 DAPR_HTTP_PORT=3505
python runner.py run
```

Follow the instance ID from standard error in the Dapr Dev Dashboard. The output on standard output is the JSON returned by the workflow. The recorded runs used a loopback Dapr scheduler on port 50016. On a default working Dapr installation the standard scheduler port is sufficient.

## Evidence from 11 December 2026

The parent starts three child workflows, each with three activities. The parent restores district order and totals the child results. Rounding per district gives 3, 2 and 5 loads for 405 households.

- `district-relay-ace9f0ce34` · [Dashboard history](evidence/event-history.png) · [JSON output](evidence/workflow-output.json)

[Unit tests](evidence/tests.txt) · 3 passed. The implementation and tests were prepared with AI assistance. All screenshots show local Dapr OSS runs using the supplied fictional inputs.
