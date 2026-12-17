"""Route planning. Each start and child call records a concrete workflow name."""
from datetime import timedelta

from dapr.clients import DaprClient
from dapr.ext.workflow import RetryPolicy

V1, V2 = "route-v1", "route-v2"
CHILD, PLAN, CHECK = "region-flight", "plan-region", "check-airspace"
STORE = "statestore"
LEGS = {"north": 4, "east": 3, "south": 5, "west": 2}


def plan_region(_ctx, region):
    return {"region": region, "legs": LEGS[region]}


def result(route, version, plans):
    return {"routeId": route["routeId"], "version": version, "regions": plans,
            "totalLegs": sum(plan["legs"] for plan in plans)}


def route_v1(ctx, route):
    ctx.set_custom_status("awaiting dispatch")
    yield ctx.wait_for_external_event("dispatch")
    ctx.set_custom_status("planning")
    plans = []
    for region in route["regions"]:
        plan = yield ctx.call_activity(PLAN, input=region)
        plans.append(plan)
    return result(route, "v1", plans)


def region_flight(ctx, region):
    return (yield ctx.call_activity(PLAN, input=region))


def attempt_key(instance_id):
    return "airspace-" + instance_id


def check_airspace(_ctx, instance_id):
    key = attempt_key(instance_id)
    with DaprClient() as db:
        previous = db.get_state(store_name=STORE, key=key).data
        attempt = int(previous or b"0") + 1
        db.save_state(store_name=STORE, key=key, value=str(attempt).encode())
    if attempt == 1:
        raise RuntimeError("Airspace confirmation pending")
    return "clear"


def route_v2(ctx, route):
    ctx.set_custom_status("awaiting dispatch")
    yield ctx.wait_for_external_event("dispatch")
    ctx.set_custom_status("planning")
    plans = []
    for region in route["regions"]:
        plan = yield ctx.call_child_workflow(CHILD, input=region)
        plans.append(plan)
    ctx.set_custom_status("checking airspace")
    clearance = yield ctx.call_activity(
        CHECK, input=ctx.instance_id,
        retry_policy=RetryPolicy(first_retry_interval=timedelta(seconds=2),
                                 max_number_of_attempts=2))
    return {**result(route, "v2", plans), "airspace": clearance}


def register(runtime, release):
    runtime.workflow(name=V1)(route_v1)
    runtime.activity(name=PLAN)(plan_region)
    if release == "v2":
        runtime.workflow(name=CHILD)(region_flight)
        runtime.workflow(name=V2)(route_v2)
        runtime.activity(name=CHECK)(check_airspace)
