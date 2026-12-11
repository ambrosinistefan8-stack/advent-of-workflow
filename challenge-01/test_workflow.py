import unittest
from unittest.mock import Mock, call

from dapr.ext.workflow import WorkflowRuntime

import workflow


class LetterPipelineTest(unittest.TestCase):
    def test_chains_the_result_of_each_activity(self):
        context = Mock()
        execution = workflow.letter_pipeline(context, workflow.INPUT)

        next(execution)
        context.call_activity.assert_called_once_with(workflow.EXTRACT_WISHES, input=workflow.INPUT)

        wishes = workflow.extract_wishes(None, workflow.INPUT)
        execution.send(wishes)
        self.assertEqual(context.call_activity.call_count, 2)
        self.assertEqual(context.call_activity.call_args, call(workflow.CHECK_NICE_LIST, input=wishes))

        scored_letter = workflow.check_nice_list(None, wishes)
        execution.send(scored_letter)
        self.assertEqual(context.call_activity.call_count, 3)
        self.assertEqual(context.call_activity.call_args, call(workflow.ASSIGN_GIFT, input=scored_letter))

        assignment = workflow.assign_gift(None, scored_letter)
        with self.assertRaises(StopIteration) as finished:
            execution.send(assignment)

        self.assertEqual(
            finished.exception.value,
            {
                "letterId": "L-0042",
                "child": "Ada",
                "wishCodes": ["BIK", "CHM", "PUP"],
                "niceScore": 92,
                "giftCode": "GIFT-BIK-0042",
            },
        )

    def test_extracts_unique_keywords_in_catalogue_order(self):
        letter = {**workflow.INPUT, "text": "PUPPY, Kite, Bicycle, chemistry SET, kite again"}
        result = workflow.extract_wishes(None, letter)
        self.assertEqual(result["wishCodes"], ["BIK", "CHM", "KIT", "PUP"])

    def test_gift_threshold_and_letter_digits(self):
        wishes = {"letterId": "L-0019", "child": "Bo", "wishCodes": ["KIT", "BIK"]}
        scored_letter = workflow.check_nice_list(None, wishes)
        self.assertEqual(scored_letter["niceScore"], 50)
        self.assertEqual(workflow.assign_gift(None, scored_letter)["giftCode"], "COAL-0019")
        at_threshold = {**scored_letter, "niceScore": 70}
        self.assertEqual(workflow.assign_gift(None, at_threshold)["giftCode"], "GIFT-KIT-0019")

    def test_registers_workflow_and_separate_activities(self):
        runtime = Mock(spec=WorkflowRuntime)
        workflow.register(runtime)
        runtime.register_workflow.assert_called_once_with(workflow.letter_pipeline, name=workflow.NAME)
        self.assertEqual(
            runtime.register_activity.call_args_list,
            [
                call(workflow.extract_wishes, name=workflow.EXTRACT_WISHES),
                call(workflow.check_nice_list, name=workflow.CHECK_NICE_LIST),
                call(workflow.assign_gift, name=workflow.ASSIGN_GIFT),
            ],
        )


if __name__ == "__main__":
    unittest.main()
