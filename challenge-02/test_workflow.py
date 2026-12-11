import unittest
from unittest.mock import Mock, call

from dapr.ext.workflow import WorkflowRuntime
from dapr.ext.workflow._durabletask.task import CompletableTask

import workflow


class CrateManufacturingTest(unittest.TestCase):
    def run_crate(self, crate):
        context = Mock()
        pending = [CompletableTask() for _ in crate["toys"]]
        context.call_activity.side_effect = pending
        execution = workflow.crate_manufacturing(context, crate)
        fan_in = next(execution)

        self.assertEqual(
            context.call_activity.call_args_list,
            [call(workflow.MANUFACTURE, input=toy_code) for toy_code in crate["toys"]],
        )
        self.assertFalse(fan_in.is_complete)
        for task, toy_code in reversed(list(zip(pending[1:], crate["toys"][1:]))):
            task.complete(workflow.manufacture(None, toy_code))
            self.assertFalse(fan_in.is_complete)

        pending[0].complete(workflow.manufacture(None, crate["toys"][0]))
        self.assertTrue(fan_in.is_complete)
        with self.assertRaises(StopIteration) as finished:
            execution.send(fan_in.get_result())
        return finished.exception.value

    def test_fans_out_before_waiting_and_builds_manifest(self):
        self.assertEqual(
            self.run_crate(workflow.INPUT),
            {
                "crateId": "CR-7",
                "toyCount": 6,
                "builtCount": 5,
                "defectiveToys": ["YOYO"],
                "totalWeightGrams": 5000,
            },
        )

    def test_preserves_defective_input_order_when_tasks_complete_in_reverse(self):
        crate = {"crateId": "CR-8", "toys": ["YOYO", "KITE", "UNKNOWN", "YOYO"]}
        result = self.run_crate(crate)
        self.assertEqual(result["defectiveToys"], ["YOYO", "UNKNOWN", "YOYO"])
        self.assertEqual(result["totalWeightGrams"], 300)
        self.assertEqual(result["builtCount"], 1)

    def test_manufacture_reports_defect_as_a_result(self):
        self.assertEqual(workflow.manufacture(None, "YOYO"), {"toy": "YOYO", "weightGrams": 80, "defective": True})
        self.assertEqual(workflow.manufacture(None, "BLOCKS"), {"toy": "BLOCKS", "weightGrams": 600, "defective": False})

    def test_registers_workflow_and_manufacture_activity(self):
        runtime = Mock(spec=WorkflowRuntime)
        workflow.register(runtime)
        runtime.register_workflow.assert_called_once_with(workflow.crate_manufacturing, name=workflow.NAME)
        runtime.register_activity.assert_called_once_with(workflow.manufacture, name=workflow.MANUFACTURE)


if __name__ == "__main__":
    unittest.main()
