# Challenge 03 — Nice List Terminal

The workflow calls the pure score-conduct activity, which reads only the input deeds. Only grey scores race Dapr's durable 15-second timer against the external verdict event. Dapr records the race so a worker restart does not change the outcome.

## Prediction before execution

Bo's points are 20 + 15 − 10 + 25 = **50**, inside the inclusive grey band.

- **Run A.** Raise the verdict event with {"verdict":"naughty"} before the timer fires. The operator's verdict is naughty and the gift budget is **0**.
- **Run B.** Raise no event. The timer applies the default nice verdict and the gift budget is **100**.

Expected Run A output

    {"score":50,"band":"grey","verdict":"naughty","decidedBy":"operator","giftBudget":0}

Expected Run B output

    {"score":50,"band":"grey","verdict":"nice","decidedBy":"timeout","giftBudget":100}

Input scores below 40 and above 60 are resolved by the score without waiting.

## Run with Dapr OSS

[Challenge 03 specification](https://github.com/diagrid-labs/advent-of-workflow/issues/10). Use Python 3.12, Dapr CLI 1.19 and a Dapr runtime with a state store, placement and a scheduler. On a new local installation, run `dapr init --runtime-version 1.19.3` with Docker available. Start inside this folder in an isolated Python environment.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
dapr run --app-id solo-advent-03 --app-port 5103 --dapr-http-port 3503 --dapr-grpc-port 50103 --dapr-listen-addresses 127.0.0.1 -- python runner.py worker
```

In a second terminal with the same Python environment use the following POSIX shell commands. Each run creates a fresh instance.

```sh
export DAPR_GRPC_PORT=50103 DAPR_HTTP_PORT=3503
python runner.py run --verdict
python runner.py run
```

Follow the instance ID from standard error in the Dapr Dev Dashboard. The output on standard output is the JSON returned by the workflow. The recorded runs used a loopback Dapr scheduler on port 50016. On a default working Dapr installation the standard scheduler port is sufficient.

## Evidence from 11 December 2026

Both instances start with the same deeds and score 50. In A, the client sends the external verdict event with the value naughty and the budget is 0. In B, the durable 15-second timer wins and the default budget is 100.

- `nice-list-terminal-42739e051c` · [Dashboard history](evidence/event-history-A.png) · [JSON output](evidence/workflow-output-A.json)
- `nice-list-terminal-cdae13bcf0` · [Dashboard history](evidence/event-history-B.png) · [JSON output](evidence/workflow-output-B.json)

[Unit tests](evidence/tests.txt) · 5 passed. The implementation and tests were prepared with AI assistance. All screenshots show local Dapr OSS runs using the supplied fictional inputs.
