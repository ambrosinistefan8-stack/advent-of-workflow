# Challenge 02 · Crate manufacturing

`crate-manufacturing` schedules one `manufacture` activity per toy, collects the task handles, and waits for them together with `when_all`. The activity reads the in-code catalogue and returns a weight and defect flag. The workflow builds the manifest from the returned results, preserving the task input order.

## Prediction recorded before the Dapr run

The fixed crate `CR-7` contains six toys. `YOYO` is defective, so its 80 g is excluded. The five built toys are `TRAIN` (1,200 g), `DOLL` (450 g), `KITE` (300 g), `ROBOT` (2,100 g), and `DRUM` (950 g). Adding those weights gives **5,000 g**.

```json
{
  "crateId": "CR-7",
  "toyCount": 6,
  "builtCount": 5,
  "defectiveToys": ["YOYO"],
  "totalWeightGrams": 5000
}
```

## Run with Dapr OSS

[Challenge 02 specification](https://github.com/diagrid-labs/advent-of-workflow/issues/9). Use Python 3.12, Dapr CLI 1.19 and a Dapr runtime with a state store, placement and a scheduler. On a new local installation, run `dapr init --runtime-version 1.19.3` with Docker available. Start inside this folder in an isolated Python environment.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
dapr run --app-id solo-advent-02 --app-port 5102 --dapr-http-port 3502 --dapr-grpc-port 50102 --dapr-listen-addresses 127.0.0.1 -- python runner.py worker
```

In a second terminal with the same Python environment use the following POSIX shell commands. Each run creates a fresh instance.

```sh
export DAPR_GRPC_PORT=50102 DAPR_HTTP_PORT=3502
python runner.py run
```

Follow the instance ID from standard error in the Dapr Dev Dashboard. The output on standard output is the JSON returned by the workflow. The recorded runs used a loopback Dapr scheduler on port 50016. On a default working Dapr installation the standard scheduler port is sufficient.

## Evidence from 11 December 2026

The history shows six manufacture activities scheduled before the first completion. The defective YOYO is listed in the manifest and contributes no weight. Five toys weigh 5,000 g in total.

- `crate-manufacturing-d501767e6e` · [Dashboard history](evidence/event-history.png) · [JSON output](evidence/workflow-output.json)

[Unit tests](evidence/tests.txt) · 4 passed. The implementation and tests were prepared with AI assistance. All screenshots show local Dapr OSS runs using the supplied fictional inputs.
