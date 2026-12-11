# Challenge 01 · Letter pipeline

`letter-pipeline` schedules `extract-wishes`, `check-nice-list`, and `assign-gift` in sequence. The extractor scans the letter against the in-code catalogue. The score activity adds a nice-list score to the extracted wishes, and the final activity consumes that result to assign the gift. Each activity uses only its input and local Python data.

## Prediction recorded before the Dapr run

The text of `L-0042` names bicycle, chemistry set, and puppy. The catalogue translates them, in catalogue order, to `BIK`, `CHM`, and `PUP`. Ada's score is **92**, which reaches the 70-point threshold. The first wish is `BIK`, and the numeric part of the letter ID retains its leading zeros.

```json
{
  "letterId": "L-0042",
  "child": "Ada",
  "wishCodes": ["BIK", "CHM", "PUP"],
  "niceScore": 92,
  "giftCode": "GIFT-BIK-0042"
}
```

## Run with Dapr OSS

[Challenge 01 specification](https://github.com/diagrid-labs/advent-of-workflow/issues/8). Use Python 3.12, Dapr CLI 1.19 and a Dapr runtime with a state store, placement and a scheduler. On a new local installation, run `dapr init --runtime-version 1.19.3` with Docker available. Start inside this folder in an isolated Python environment.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
dapr run --app-id solo-advent-01 --app-port 5101 --dapr-http-port 3501 --dapr-grpc-port 50101 --dapr-listen-addresses 127.0.0.1 -- python runner.py worker
```

In a second terminal with the same Python environment use the following POSIX shell commands. Each run creates a fresh instance.

```sh
export DAPR_GRPC_PORT=50101 DAPR_HTTP_PORT=3501
python runner.py run
```

Follow the instance ID from standard error in the Dapr Dev Dashboard. The output on standard output is the JSON returned by the workflow. The recorded runs used a loopback Dapr scheduler on port 50016. On a default working Dapr installation the standard scheduler port is sufficient.

## Evidence from 11 December 2026

Each activity receives the previous result. Catalogue order puts BIK first. Ada scores 92, and the leading zeros in the letter ID survive the assignment.

- `letter-pipeline-e41b272034` · [Dashboard history](evidence/event-history.png) · [JSON output](evidence/workflow-output.json)

[Unit tests](evidence/tests.txt) · 4 passed. The implementation and tests were prepared with AI assistance. All screenshots show local Dapr OSS runs using the supplied fictional inputs.
