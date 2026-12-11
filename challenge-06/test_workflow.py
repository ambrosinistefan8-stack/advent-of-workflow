import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from dapr.ext.workflow import TaskFailedError
from dapr.ext.workflow._durabletask.internal.orchestration_pb2 import TaskFailureDetails
from dapr.ext.workflow._durabletask.task import NonRetryableError

from workflow import FlickeringTubeError, order_replacement, test_tube as exercise_tube, vacuum_tube_bank


BANK = json.loads(Path(__file__).with_name("bank.json").read_text(encoding="utf-8"))


class WorkflowTests(unittest.TestCase):
    def test_the_sdk_retry_policy_and_fan_out_are_declared_before_waiting(self):
        calls = []

        def call_activity(name, **options):
            calls.append((name, options))
            return len(calls)

        context = SimpleNamespace(instance_id="run-01", call_activity=call_activity)
        with patch("workflow.when_all", return_value="fan-in") as wait_for_all:
            work = vacuum_tube_bank(context, BANK)
            self.assertEqual(next(work), "fan-in")
            wait_for_all.assert_called_once_with([1, 2, 3, 4, 5, 6])
            self.assertEqual([name for name, _ in calls], ["test-tube"] * 6)
            for _name, options in calls:
                self.assertEqual(options["input"]["instanceId"], context.instance_id)
                policy = options["retry_policy"]
                self.assertEqual(policy.max_number_of_attempts, 3)
                self.assertEqual(policy.first_retry_interval, timedelta(seconds=1))
                self.assertEqual(policy.backoff_coefficient, 2)
                self.assertEqual(policy.max_retry_interval, timedelta(seconds=4))
            results = [
                {"tubeId": tube["tubeId"], "attempts": tube["failFirst"] + 1}
                for tube in reversed(BANK["tubes"])
            ]
            self.assertEqual(work.send(results), 7)
            self.assertEqual(calls[-1], ("order-replacement", {
                "input": {"tubes": ["T1", "T3", "T5"], "supplier": "closed"},
            }))
            failure = TaskFailedError("activity failed", TaskFailureDetails(
                errorType="NonRetryableError", errorMessage="supplier closed",
            ))
            with self.assertRaises(StopIteration) as ended:
                work.throw(failure)
        report = ended.exception.value
        self.assertEqual(report["totalAttempts"], 11)
        self.assertEqual(report["wornCount"], 3)
        self.assertEqual(report["wornTubes"], ["T1", "T3", "T5"])
        self.assertEqual(report["replacementOrder"], {
            "status": "failed", "reason": "supplier closed", "tubes": ["T1", "T3", "T5"],
        })

    def test_activity_persists_count_even_when_it_throws(self):
        persisted = {}

        class StateClient:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def get_state(self, *, store_name, key):
                return SimpleNamespace(data=persisted.get((store_name, key), b""))

            def save_state(self, *, store_name, key, value):
                persisted[(store_name, key)] = value

        tube = {"tubeId": "T1", "instanceId": "01", "failFirst": 2}
        with patch("workflow.DaprClient", StateClient):
            with self.assertRaisesRegex(FlickeringTubeError, "attempt 1"):
                exercise_tube(None, tube)
            with self.assertRaisesRegex(FlickeringTubeError, "attempt 2"):
                exercise_tube(None, tube)
            self.assertEqual(exercise_tube(None, tube), {"tubeId": "T1", "attempts": 3})
            with self.assertRaisesRegex(FlickeringTubeError, "attempt 1"):
                exercise_tube(None, {**tube, "instanceId": "02"})
        self.assertEqual(persisted, {
            ("statestore", "challenge-06:01:T1"): b"3",
            ("statestore", "challenge-06:02:T1"): b"1",
        })

    def test_closed_supplier_raises_the_sdk_non_retryable_error(self):
        with self.assertRaisesRegex(NonRetryableError, "supplier closed"):
            order_replacement(None, {"supplier": "closed", "tubes": ["T1"]})


if __name__ == "__main__":
    unittest.main()
