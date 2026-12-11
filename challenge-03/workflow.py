"""Nice List Terminal. Resolve grey scores with a durable verdict or timeout."""

from datetime import timedelta

from dapr.ext.workflow import when_any


NAME = "nice-list-terminal"
SCORE_CONDUCT = "score-conduct"
VERDICT_EVENT = "verdict"
VERDICT_TIMEOUT = timedelta(seconds=15)

INPUT = {
    "childId": "C-104",
    "child": "Bo",
    "deeds": [
        {"deed": "shared sledge", "points": 20},
        {"deed": "fed reindeer", "points": 15},
        {"deed": "snowball at elf", "points": -10},
        {"deed": "tidied workshop", "points": 25},
    ],
}


def score_conduct(_context, child):
    return sum(deed["points"] for deed in child["deeds"])


def nice_list_terminal(context, child):
    score = yield context.call_activity(SCORE_CONDUCT, input=child)
    if score < 40:
        band = verdict = "naughty"
        decided_by = "score"
    elif score > 60:
        band = verdict = "nice"
        decided_by = "score"
    else:
        band = "grey"
        verdict_event = context.wait_for_external_event(VERDICT_EVENT)
        timer = context.create_timer(VERDICT_TIMEOUT)
        winner = yield when_any([verdict_event, timer])

        if winner is verdict_event:
            verdict = winner.get_result()["verdict"]
            if verdict not in ("nice", "naughty"):
                raise ValueError("The verdict must be nice or naughty.")
            decided_by = "operator"
        else:
            verdict = "nice"
            decided_by = "timeout"

    return {
        "score": score,
        "band": band,
        "verdict": verdict,
        "decidedBy": decided_by,
        "giftBudget": 100 if verdict == "nice" else 0,
    }


def register(runtime):
    runtime.workflow(name=NAME)(nice_list_terminal)
    runtime.activity(name=SCORE_CONDUCT)(score_conduct)
