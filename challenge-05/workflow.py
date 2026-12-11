"""Each district owns a complete child workflow and returns a signed-off plan."""

from dapr.ext.workflow import when_all

NAME = "district-relay"
CHILD = "plan-district"
INPUT = {
    "planId": "PLAN-24",
    "districts": [
        {"district": "north-ridge", "households": 120},
        {"district": "glacier-bay", "households": 75},
        {"district": "aurora-flats", "households": 210},
    ],
}


def load_roster(_context, district):
    return district["households"]


def allocate_capacity(_context, households):
    return (households + 49) // 50


def seal_manifest(_context, plan):
    return "MAN-" + plan["district"]


def plan_district(context, district):
    count = yield context.call_activity("load-roster", input=district)
    loads = yield context.call_activity("allocate-capacity", input=count)
    plan = {"district": district["district"], "households": count, "sleighLoads": loads}
    manifest = yield context.call_activity("seal-manifest", input=plan)
    return {**plan, "manifestId": manifest}


def district_relay(context, request):
    pending = [context.call_child_workflow(
        CHILD, instance_id=f"{context.instance_id}-d{index}", input=item
    ) for index, item in enumerate(request["districts"], start=1)]
    results = yield when_all(pending)
    by_name = {plan["district"]: plan for plan in results}
    plans = [by_name[item["district"]] for item in request["districts"]]
    return {
        "planId": request["planId"],
        "districts": plans,
        "totalHouseholds": sum(plan["households"] for plan in plans),
        "totalSleighLoads": sum(plan["sleighLoads"] for plan in plans),
    }


def register(runtime):
    runtime.workflow(name=NAME)(district_relay)
    runtime.workflow(name=CHILD)(plan_district)
    runtime.activity(name="load-roster")(load_roster)
    runtime.activity(name="allocate-capacity")(allocate_capacity)
    runtime.activity(name="seal-manifest")(seal_manifest)
