"""Dapr Workflow challenge 08. Each stage returns a fictional completion receipt."""

from datetime import timedelta

LAUNCH = "launch-sequence"
CHILD = "mission-stage"
EVENT = "go-no-go"


def stage(_ctx, name):
    return {"stage": name, "status": "complete"}


def launch(ctx, mission):
    completed = []
    stages = mission["stages"]
    for index, name in enumerate(stages):
        if index:
            ctx.set_custom_status("hold before " + name)
            yield ctx.create_timer(timedelta(seconds=mission["holdSeconds"]))
        ctx.set_custom_status("running " + name)
        receipt = yield ctx.call_child_workflow(CHILD, input=name)
        completed.append(receipt)

    ctx.set_custom_status("awaiting go-no-go")
    command = yield ctx.wait_for_external_event(EVENT)
    if command["decision"] == "go":
        ctx.set_custom_status("running ignite")
        ignition = yield ctx.call_child_workflow(CHILD, input="ignite")
        completed.append(ignition)
        status = "launched"
    else:
        status = "scrubbed"
    ctx.set_custom_status(status)
    return {
        "missionId": mission["missionId"],
        "status": status,
        "stagesCompleted": len(completed),
        "stages": completed,
    }


def register(runtime):
    runtime.workflow(name=LAUNCH)(launch)
    runtime.workflow(name=CHILD)(stage)
