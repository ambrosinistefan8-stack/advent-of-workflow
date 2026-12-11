from unittest import TestCase
from unittest.mock import Mock, patch, call

import workflow as w


class TestDistrictRelay(TestCase):
    def test_load_boundaries(self):
        self.assertEqual([w.allocate_capacity(None, n) for n in (0, 1, 49, 50, 51, 100, 101)], [0, 1, 1, 1, 2, 2, 3])

    def test_chain(self):
        district = w.INPUT["districts"][0]
        context = Mock()
        flow = w.plan_district(context, district)
        next(flow)
        count = w.load_roster(None, district)
        flow.send(count)
        loads = w.allocate_capacity(None, count)
        flow.send(loads)
        plan = {"district": "north-ridge", "households": 120, "sleighLoads": 3}
        self.assertEqual(context.call_activity.call_args_list, [
            call("load-roster", input=district), call("allocate-capacity", input=120),
            call("seal-manifest", input=plan)
        ])
        with self.assertRaises(StopIteration) as done:
            flow.send(w.seal_manifest(None, plan))
        self.assertEqual(done.exception.value, {**plan, "manifestId": "MAN-north-ridge"})

    @patch("workflow.when_all")
    def test_parent_totals_use_child_results(self, wait):
        context = Mock(instance_id="parent")
        flow = w.district_relay(context, w.INPUT)
        next(flow)
        self.assertEqual(context.call_child_workflow.call_count, 3)
        self.assertEqual(len(wait.call_args.args[0]), 3)
        # A changed roster and reverse completion order identify aggregation bugs.
        plans = [{"district": d["district"], "households": 51, "sleighLoads": 2,
                  "manifestId": "MAN-" + d["district"]} for d in w.INPUT["districts"]]
        with self.assertRaises(StopIteration) as done:
            flow.send(list(reversed(plans)))
        self.assertEqual(done.exception.value, {"planId":"PLAN-24", "districts": plans,
                         "totalHouseholds":153, "totalSleighLoads":6})
