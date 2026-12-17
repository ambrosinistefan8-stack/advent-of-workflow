"""Unit tests and offline cross-checks of the recorded OSS rollout."""
import json
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import routes as r


def evidence(name):
    return json.loads((Path(__file__).parent / "evidence" / (name + ".json")).read_text())


class Planner(unittest.TestCase):
    def test_legs(self):
        self.assertEqual([r.plan_region(None, name) for name in ("east", "south", "west", "north")],
                         [{"region": "east", "legs": 3}, {"region": "south", "legs": 5},
                          {"region": "west", "legs": 2}, {"region": "north", "legs": 4}])
        with self.assertRaises(KeyError):
            r.plan_region(None, "unknown")

    def test_release_registration(self):
        for release in ("v1", "v2"):
            reg = Mock()
            r.register(reg, release)
            names = [call.kwargs["name"] for call in reg.workflow.call_args_list]
            self.assertEqual(names, [r.V1] if release == "v1" else [r.V1, r.CHILD, r.V2])
            self.assertIs(reg.workflow.return_value.call_args_list[0].args[0], r.route_v1)

    def test_both_planners(self):
        for version, workflow in (("v1", r.route_v1), ("v2", r.route_v2)):
            ctx = Mock(instance_id="flight")
            route = {"routeId": "other", "regions": ["west", "south", "west"]}
            run = workflow(ctx, route)
            next(run)
            ctx.wait_for_external_event.assert_called_once_with("dispatch")
            ctx.call_activity.assert_not_called()
            ctx.call_child_workflow.assert_not_called()
            run.send({})
            for index, region in enumerate(route["regions"]):
                if version == "v1":
                    ctx.call_activity.assert_called_with(r.PLAN, input=region)
                else:
                    ctx.call_child_workflow.assert_called_with(r.CHILD, input=region)
                value = r.plan_region(None, region)
                if index + 1 < len(route["regions"]):
                    run.send(value)
            if version == "v2":
                run.send(value)
                policy = ctx.call_activity.call_args.kwargs["retry_policy"]
                ctx.call_activity.assert_called_once_with(r.CHECK, input="flight", retry_policy=policy)
                self.assertEqual(policy.first_retry_interval, timedelta(seconds=2))
                self.assertEqual(policy.max_number_of_attempts, 2)
                value = "clear"
            else:
                ctx.call_child_workflow.assert_not_called()
            with self.assertRaises(StopIteration) as end:
                run.send(value)
            self.assertEqual(end.exception.value["totalLegs"], 9)
            self.assertEqual(end.exception.value["version"], version)

    def test_child(self):
        ctx = Mock()
        child = r.region_flight(ctx, "west")
        next(child)
        ctx.call_activity.assert_called_once_with(r.PLAN, input="west")
        receipt = r.plan_region(None, "west")
        with self.assertRaises(StopIteration) as end:
            child.send(receipt)
        self.assertEqual(end.exception.value, receipt)

    @patch("routes.DaprClient")
    def test_attempts_survive_client_recreation_and_are_isolated(self, client):
        storage = {}
        def open_client():
            db = Mock()
            db.get_state.side_effect = lambda store_name, key: Mock(data=storage.get((store_name, key)))
            db.save_state.side_effect = lambda store_name, key, value: storage.update({(store_name, key): value})
            conn = Mock()
            conn.__enter__ = Mock(return_value=db)
            conn.__exit__ = Mock(return_value=False)
            return conn
        client.side_effect = open_client
        for instance in ["one", "two"]:
            with self.assertRaisesRegex(RuntimeError, "pending"):
                r.check_airspace(None, instance)
        self.assertEqual(r.check_airspace(None, "one"), "clear")
        self.assertEqual(storage, {("statestore", "airspace-one"): b"2",
                                   ("statestore", "airspace-two"): b"1"})


class Rollout(unittest.TestCase):
    def test_inflight(self):
        a, b, c = [evidence(name) for name in ("before", "resumed", "new")]
        self.assertEqual(a["instanceId"], b["instanceId"])
        self.assertNotEqual(b["instanceId"], c["instanceId"])
        self.assertEqual(a["history"], b["history"])
        self.assertLess(a["at"], b["at"])
        self.assertLessEqual(b["at"], c["at"])
        for version, wait in (("v1", b), ("v2", c)):
            dispatch = evidence(version + "-dispatch")
            self.assertEqual(wait["history"][-1]["waitFor"], "dispatch")
            self.assertLessEqual(c["at"], dispatch["at"])
            self.assertEqual(dispatch["data"], {})
            log = evidence(version + "-history")
            self.assertEqual(wait["instanceId"], dispatch["instanceId"])
            self.assertEqual(wait["instanceId"], log["instanceId"])
            self.assertEqual(log["history"][:3], wait["history"])
            self.assertEqual(log["workflow"], "route-" + version)
            self.assertEqual(log["history"][1]["name"], log["workflow"])
            self.assertEqual(log["status"], "COMPLETED")
            self.assertEqual(log["airspaceAttempts"], 0 if version == "v1" else 2)
            out = evidence(version + "-output")
            expected = dict(routeId="R-9", version=version, totalLegs=7,
                            regions=[dict(region="north", legs=4), dict(region="east", legs=3)])
            if version == "v2":
                expected["airspace"] = "clear"
            self.assertEqual(out, expected)

    def test_actual_order(self):
        for version in ("v1", "v2"):
            rows = evidence(version + "-history")["history"]
            events = [e.get("name", e["event"]) for e in rows[3:] if e["event"] != "workflowStarted"]
            expected = ["dispatch"]
            if version == "v1":
                expected += ["plan-region", "taskCompleted"] * 2
            else:
                expected += ["region-flight", "childWorkflowInstanceCompleted"] * 2
                expected += ["check-airspace", "taskFailed", "timerCreated", "timerFired",
                             "check-airspace", "taskCompleted"]
            self.assertEqual(events, expected + ["executionCompleted"])
